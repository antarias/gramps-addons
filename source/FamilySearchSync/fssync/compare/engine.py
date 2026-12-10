#
# FamilySearch Sync - Copyright © 2026 Antonio Arias
# Rules from PersonFS komparo.py, Copyright © 2022 Jean Michault
# License «GPL-3.0-or-later»
#
"""
Comparison engine: compare(gramps_view, fs_view) -> list of Difference.

Pure functions over the neutral model: no Gramps, no network, no state.
Rows come in a stable order (sections, then Gramps order, then FamilySearch
order) so the same input always gives the same output.

Colours (as in PersonFS):
  GREEN        same on both sides
  YELLOW       written differently, only in Gramps, or relative not linked yet
  DARK_YELLOW  only in FamilySearch
  ORANGE       on both sides but different (relative linked to someone
               FamilySearch does not show in that role; other event years apart)
  RED          contradiction in essential data
"""
from dataclasses import dataclass
from typing import Optional

from .. import model
from . import matching
from .equivalence import same_date

GREEN, YELLOW, DARK_YELLOW, ORANGE, RED = 'green', 'yellow', 'yellow3', 'orange', 'red'

# sections
ESSENTIALS, NAMES, PARENTS, FAMILY, FACTS = 'essentials', 'names', 'parents', 'family', 'facts'

# kinds
SAME = 'same'                    # green
VARIANT = 'variant'              # yellow: written differently / close dates
GRAMPS_ONLY = 'gramps_only'      # yellow
FS_ONLY = 'fs_only'              # dark yellow
NOT_LINKED = 'not_linked'        # yellow: Gramps relative without _FSFTID
DIFFERENT = 'different'          # orange
CONTRADICTION = 'contradiction'  # red

CLOSE_YEARS = matching.CLOSE_YEARS
BAPTISM_LIKE = (model.BAPTISM, model.CHRISTENING)


@dataclass
class Difference:
  section: str
  field: str                      # 'Sex', 'Name', a fact label, 'Father', 'Spouse', 'Child'…
  gramps: str
  fs: str
  colour: str
  kind: str
  gramps_ref: object = None       # Fact / Name / Relative of the Gramps side
  fs_ref: object = None           # Fact / Name / Relative of the FamilySearch side
  family: Optional[str] = None    # Gramps family handle or FamilySearch relationship id

  @property
  def tags_person(self):
    return self.colour in (RED, ORANGE)


def _one_sided(gramps_present):
  return (YELLOW, GRAMPS_ONLY) if gramps_present else (DARK_YELLOW, FS_ONLY)


def _fact_text(fact):
  if fact is None:
    return ''
  parts = [p for p in (str(fact.date), fact.value, fact.place) if p]
  return ' · '.join(parts)


def _closest(candidates, year):
  """ the candidate fact whose year is closest to year (first one if unknown) """
  if not candidates:
    return None
  if year is None:
    return candidates[0]
  dated = [f for f in candidates if f.date.year is not None]
  if not dated:
    return candidates[0]
  return min(dated, key=lambda f: abs(f.date.year - year))


def date_colour(g_date, f_date, far=RED):
  """ colour and kind of two dates; far is the colour when years are > 2 apart """
  if not g_date and not f_date:
    return GREEN, SAME
  if not g_date or not f_date:
    return _one_sided(bool(g_date))
  if same_date(g_date, f_date):           # also the same date written differently
    return GREEN, SAME
  if g_date.year is None or f_date.year is None:
    return YELLOW, VARIANT
  gap = abs(g_date.year - f_date.year)
  if gap == 0:
    # same year, but written differently or with more detail on one side
    return YELLOW, VARIANT
  if gap <= CLOSE_YEARS or far == YELLOW:
    return YELLOW, VARIANT
  return far, (CONTRADICTION if far == RED else DIFFERENT)


# ----------------------------------------------------------------------
# essentials: sex, name, birth, baptism/christening, death, burial
# ----------------------------------------------------------------------

def _sex(g, f):
  labels = {model.MALE: 'male', model.FEMALE: 'female', None: 'unknown'}
  if g.gender == f.gender:
    colour, kind = GREEN, SAME
  elif g.gender is None or f.gender is None:
    colour, kind = _one_sided(g.gender is not None)
  else:
    colour, kind = RED, CONTRADICTION
  return Difference(ESSENTIALS, 'Sex', labels[g.gender], labels[f.gender], colour, kind)


def _primary_name(g, f):
  gn, fn = g.name, f.name
  if gn is None and fn is None:
    return None
  if gn is None or fn is None:
    colour, kind = _one_sided(gn is not None)
  else:
    colour = matching.name_colour(gn.given, gn.surname, fn.given, fn.surname)
    kind = {matching.GREEN: SAME, matching.YELLOW: VARIANT, matching.RED: CONTRADICTION}[colour]
  return Difference(ESSENTIALS, 'Name', str(gn or ''), str(fn or ''), colour, kind, gn, fn)


def _vital_facts(g, f):
  """ birth, baptism, christening, death and burial, one row per type present """
  rows = []
  pairs = {}
  for fact_type in model.VITAL_TYPES:
    g_facts, f_facts = g.facts_of(fact_type), f.facts_of(fact_type)
    g_fact = g_facts[0] if g_facts else None
    f_fact = _closest(f_facts, g_fact.date.year if g_fact else None)
    pairs[fact_type] = [g_fact, f_fact]
  # a baptism on one side and a christening on the other are the same event
  bap, chr_ = pairs[model.BAPTISM], pairs[model.CHRISTENING]
  for one, other in ((bap, chr_), (chr_, bap)):
    if one[0] and not one[1] and other[1] and not other[0]:
      one[1], other[1] = other[1], None
  for fact_type in model.VITAL_TYPES:
    g_fact, f_fact = pairs[fact_type]
    if g_fact is None and f_fact is None:
      continue
    colour, kind = date_colour(g_fact.date if g_fact else None,
                               f_fact.date if f_fact else None)
    if g_fact is None or f_fact is None:
      colour, kind = _one_sided(g_fact is not None)
    label = model.Fact(fact_type).label
    if g_fact and f_fact and f_fact.type != fact_type:
      label += ' / ' + f_fact.label
    rows.append(Difference(ESSENTIALS, label, _fact_text(g_fact), _fact_text(f_fact),
                           colour, kind, g_fact, f_fact))
  return rows


# ----------------------------------------------------------------------
# other names
# ----------------------------------------------------------------------

def _other_names(g, f):
  rows = []
  f_left = list(f.names[1:])
  for gn in g.names[1:]:
    best, best_colour = None, None
    for fn in f_left:
      colour = matching.name_colour(gn.given, gn.surname, fn.given, fn.surname)
      if colour == matching.GREEN:
        best, best_colour = fn, colour
        break
      if colour == matching.YELLOW and best is None:
        best, best_colour = fn, colour
    if best is None:
      rows.append(Difference(NAMES, 'Name', str(gn), '', YELLOW, GRAMPS_ONLY, gn, None))
      continue
    f_left.remove(best)
    rows.append(Difference(NAMES, 'Name', str(gn), str(best),
                           GREEN if best_colour == matching.GREEN else YELLOW,
                           SAME if best_colour == matching.GREEN else VARIANT, gn, best))
  for fn in f_left:
    rows.append(Difference(NAMES, 'Name', '', str(fn), DARK_YELLOW, FS_ONLY, None, fn))
  return rows


# ----------------------------------------------------------------------
# parents: a Gramps parent is right if it is ANY FamilySearch parent
# ----------------------------------------------------------------------

def _parents(g, f):
  rows = []
  fs_parents = f.parent_ids()
  shown = set()
  by_role = {
    'Father': [p.father for p in f.parent_families if p.father and p.father.fsid],
    'Mother': [p.mother for p in f.parent_families if p.mother and p.mother.fsid],
  }
  fs_by_id = {r.fsid: r for rs in by_role.values() for r in rs}

  def fs_in_role(role):
    """ first FamilySearch parent in this role not shown yet """
    for r in by_role[role]:
      if r.fsid not in shown:
        return r
    return None

  for family in g.parent_families:
    for role, gr in (('Father', family.father), ('Mother', family.mother)):
      if gr is None:
        continue
      if gr.fsid and gr.fsid in fs_parents:
        shown.add(gr.fsid)
        rows.append(Difference(PARENTS, role, str(gr), str(fs_by_id.get(gr.fsid, gr)),
                               GREEN, SAME, gr, fs_by_id.get(gr.fsid), family.id))
        continue
      other = fs_in_role(role)
      if other is not None:
        shown.add(other.fsid)
      if not gr.fsid:
        colour, kind = YELLOW, NOT_LINKED
      elif other is not None:
        # FamilySearch shows somebody else in that role
        colour, kind = ORANGE, DIFFERENT
      else:
        colour, kind = YELLOW, GRAMPS_ONLY
      rows.append(Difference(PARENTS, role, str(gr), str(other or ''), colour, kind,
                             gr, other, family.id))
  for family in f.parent_families:
    for role, fr in (('Father', family.father), ('Mother', family.mother)):
      if fr and fr.fsid and fr.fsid not in shown:
        shown.add(fr.fsid)
        rows.append(Difference(PARENTS, role, '', str(fr), DARK_YELLOW, FS_ONLY,
                               None, fr, family.id))
  return rows


# ----------------------------------------------------------------------
# spouses, family events and children: against ALL FamilySearch relationships
# ----------------------------------------------------------------------

def _pair_facts(g_facts, f_facts, section, family=None, far_by_type=YELLOW):
  """
  rows for two lists of events of the same owner. Pairs by FamilySearch id
  (the _FSFTID of the Gramps event), then by type with the same date, then
  by type alone when each side has only one event of that type.
  Years more than 2 apart are ORANGE for events paired by id, and
  far_by_type for events paired by type alone (a residence in 1900 and
  another in 1930 are not a contradiction; two marriage dates are).
  """
  rows = []
  f_left = list(f_facts)
  paired = []
  g_left = []
  for gf in g_facts:
    match = next((ff for ff in f_left if gf.id and ff.id == gf.id), None)
    if match is None:
      match = next((ff for ff in f_left if ff.type == gf.type
                    and same_date(gf.date, ff.date)), None)
    if match is None:
      g_left.append(gf)
      continue
    f_left.remove(match)
    paired.append((gf, match, ORANGE))
  for gf in list(g_left):
    same_type_g = [x for x in g_left if x.type == gf.type]
    same_type_f = [x for x in f_left if x.type == gf.type]
    if len(same_type_g) == 1 and len(same_type_f) == 1:
      f_left.remove(same_type_f[0])
      g_left.remove(gf)
      paired.append((gf, same_type_f[0], far_by_type))
  for gf, ff, far in paired:
    colour, kind = date_colour(gf.date, ff.date, far=far)
    rows.append(Difference(section, gf.label, _fact_text(gf), _fact_text(ff),
                           colour, kind, gf, ff, family))
  for gf in g_left:
    rows.append(Difference(section, gf.label, _fact_text(gf), '', YELLOW, GRAMPS_ONLY,
                           gf, None, family))
  for ff in f_left:
    rows.append(Difference(section, ff.label, '', _fact_text(ff), DARK_YELLOW, FS_ONLY,
                           None, ff, family))
  # Gramps order first, then FamilySearch-only rows
  order = {id(gf): i for i, gf in enumerate(g_facts)}
  rows.sort(key=lambda d: (d.gramps_ref is None, order.get(id(d.gramps_ref), 0)))
  return rows


def _families(g, f):
  rows = []
  fs_spouses = f.spouse_ids()
  fs_children = {c.fsid: c for fam in f.spouse_families for c in fam.children if c.fsid}
  gramps_children = {c.fsid for fam in g.spouse_families for c in fam.children if c.fsid}
  fs_by_spouse = {}
  for fam in f.spouse_families:
    fs_by_spouse.setdefault(fam.spouse.fsid if fam.spouse else None, fam)
  used = set()          # ids of FamilySearch families already shown
  # FamilySearch children and spouses already on a row (FamilySearch often has
  # the same child under several couples when the spouse has duplicates)
  shown = set(gramps_children)
  shown_spouses = {s.spouse.fsid for s in g.spouse_families if s.spouse and s.spouse.fsid}

  for fam in g.spouse_families:
    spouse = fam.spouse
    fs_fam = None
    if spouse is None:
      fs_fam = fs_by_spouse.get(None)
    elif spouse.fsid:
      fs_fam = fs_by_spouse.get(spouse.fsid)
    if fs_fam is not None and id(fs_fam) in used:
      fs_fam = None
    if fs_fam is not None:
      used.add(id(fs_fam))
    if spouse is not None:
      if spouse.fsid and spouse.fsid in fs_spouses:
        colour, kind = GREEN, SAME
      elif spouse.fsid:
        colour, kind = ORANGE, DIFFERENT
      else:
        colour, kind = YELLOW, NOT_LINKED
      fs_spouse = fs_fam.spouse if fs_fam else None
      rows.append(Difference(FAMILY, 'Spouse', str(spouse), str(fs_spouse or ''),
                             colour, kind, spouse, fs_spouse, fam.id))
    rows += _pair_facts(fam.facts, fs_fam.facts if fs_fam else [], FAMILY, fam.id,
                        far_by_type=ORANGE)
    fs_kids = {c.fsid: c for c in (fs_fam.children if fs_fam else [])}
    for child in fam.children:
      if child.fsid and child.fsid in fs_children:
        colour, kind = GREEN, SAME
      elif child.fsid:
        colour, kind = ORANGE, DIFFERENT
      else:
        colour, kind = YELLOW, NOT_LINKED
      fs_child = fs_children.get(child.fsid) if child.fsid else None
      rows.append(Difference(FAMILY, 'Child', str(child), str(fs_child or ''),
                             colour, kind, child, fs_child, fam.id))
    for fsid, child in fs_kids.items():
      if fsid not in shown:
        shown.add(fsid)
        rows.append(Difference(FAMILY, 'Child', '', str(child), DARK_YELLOW, FS_ONLY,
                               None, child, fam.id))

  for fam in f.spouse_families:
    if id(fam) in used:
      continue
    if fam.spouse is not None and fam.spouse.fsid not in shown_spouses:
      shown_spouses.add(fam.spouse.fsid)
      rows.append(Difference(FAMILY, 'Spouse', '', str(fam.spouse), DARK_YELLOW, FS_ONLY,
                             None, fam.spouse, fam.id))
    for fact in fam.facts:
      rows.append(Difference(FAMILY, fact.label, '', _fact_text(fact), DARK_YELLOW,
                             FS_ONLY, None, fact, fam.id))
    for child in fam.children:
      if child.fsid not in shown:
        shown.add(child.fsid)
        rows.append(Difference(FAMILY, 'Child', '', str(child), DARK_YELLOW, FS_ONLY,
                               None, child, fam.id))
  return rows


# ----------------------------------------------------------------------
# other events
# ----------------------------------------------------------------------

def _other_facts(g, f):
  g_facts = [x for x in g.facts if x.type not in model.VITAL_TYPES]
  f_facts = [x for x in f.facts if x.type not in model.VITAL_TYPES]
  return _pair_facts(g_facts, f_facts, FACTS)


def compare(gramps_view, fs_view):
  """ all the differences between a Gramps person and a FamilySearch person """
  rows = [_sex(gramps_view, fs_view)]
  name = _primary_name(gramps_view, fs_view)
  if name is not None:
    rows.append(name)
  rows += _vital_facts(gramps_view, fs_view)
  rows += _other_names(gramps_view, fs_view)
  rows += _parents(gramps_view, fs_view)
  rows += _families(gramps_view, fs_view)
  rows += _other_facts(gramps_view, fs_view)
  return rows
