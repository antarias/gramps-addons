#
# FamilySearch Sync - Copyright © 2026 Antonio Arias - GPL-3.0-or-later
#
"""
FamilySearch JSON (application/x-fs-v1+json) -> neutral model.

build_view() reads the responses for ONE person (person, parents, spouses,
children) and keeps only the relationships in which that person takes part.
FamilySearch responses also carry relationships between other persons; they
are ignored here, so the result never depends on what else was downloaded or
in which order.
"""
import re
from urllib.parse import unquote_plus

from .. import model
from ..model import (Date, Fact, Name, Relative, ParentFamily, SpouseFamily,
                     PersonView, MALE, FEMALE)

GENDERS = {'http://gedcomx.org/Male': MALE, 'http://gedcomx.org/Female': FEMALE}
COUPLE = 'http://gedcomx.org/Couple'
PARENT_CHILD = 'http://gedcomx.org/ParentChild'

# custom FamilySearch types ('data:,…') that mean a standard type
CUSTOM_FACT_TYPES = {
  'baptism': model.BAPTISM, 'bautismo': model.BAPTISM,
  'christening': model.CHRISTENING,
  'birth': model.BIRTH, 'death': model.DEATH, 'burial': model.BURIAL,
  'marriage': model.MARRIAGE, 'marr': model.MARRIAGE, 'matrimonio': model.MARRIAGE,
  'profession': 'http://gedcomx.org/Occupation',
  'occupation': 'http://gedcomx.org/Occupation',
  'residence': 'http://gedcomx.org/Residence',
  'census': 'http://gedcomx.org/Census',
}


def fact_type(raw):
  """ canonical type: standard URIs as they are, known custom types mapped """
  raw = raw or ''
  if raw.startswith('data:,'):
    label = unquote_plus(raw[6:]).strip()
    if label.startswith('http://gedcomx.org/'):
      return label
    return CUSTOM_FACT_TYPES.get(label.casefold(), 'data:,' + label)
  return raw


def _ref_id(ref):
  """ id of a resource reference {'resourceId': …, 'resource': …} """
  if not ref:
    return None
  if ref.get('resourceId'):
    return ref['resourceId']
  resource = ref.get('resource') or ''
  match = re.search(r'([A-Z0-9]{4}-[A-Z0-9]{2,4})$', resource)
  return match.group(1) if match else None


def parse_date(data):
  if not data:
    return Date()
  original = data.get('original') or ''
  if not original:
    for normalized in data.get('normalized') or ():
      original = normalized.get('value') or ''
      if original:
        break
  return Date.from_formal(data.get('formal') or '', original)


def parse_fact(data):
  place = data.get('place') or {}
  place_text = place.get('original') or ''
  if not place_text:
    for normalized in place.get('normalized') or ():
      place_text = normalized.get('value') or ''
      if place_text:
        break
  return Fact(type=fact_type(data.get('type')), date=parse_date(data.get('date')),
              place=place_text, value=data.get('value') or '', id=data.get('id'))


def parse_name(data):
  forms = data.get('nameForms') or [{}]
  form = forms[0]
  given, surnames = [], []
  for part in form.get('parts') or ():
    kind = (part.get('type') or '').rsplit('/', 1)[-1]
    if kind == 'Given':
      given.append(part.get('value') or '')
    elif kind == 'Surname':
      surnames.append(part.get('value') or '')
  return Name(given=' '.join(g for g in given if g), surnames=[s for s in surnames if s],
              type=data.get('type') or '', preferred=bool(data.get('preferred')),
              full_text=form.get('fullText') or '', id=data.get('id'))


def parse_person(data):
  """ one entry of 'persons' -> PersonView without relatives """
  names = [parse_name(n) for n in data.get('names') or ()]
  names.sort(key=lambda n: not n.preferred)     # stable: preferred first
  gender = (data.get('gender') or {}).get('type')
  return PersonView(id=data.get('id'), gender=GENDERS.get(gender),
                    living=data.get('living'), names=names,
                    facts=[parse_fact(f) for f in data.get('facts') or ()])


def _bodies(responses):
  return [r.body for r in responses if r is not None and isinstance(r.body, dict)]


def build_view(fsid, person_response, relative_responses=(), duplicates=None,
               record_hints=None):
  """
  PersonView of fsid with its parent and spouse families, from the person
  response and the parents/spouses/children responses of the same person.
  """
  bodies = _bodies([person_response] + list(relative_responses))
  persons, caps, rels = {}, {}, {}
  for body in bodies:
    for data in body.get('persons') or ():
      if data.get('id') and data['id'] not in persons:
        persons[data['id']] = parse_person(data)
    for data in body.get('childAndParentsRelationships') or ():
      caps.setdefault(data.get('id'), data)
    for data in body.get('relationships') or ():
      rels.setdefault(data.get('id'), data)

  view = persons.get(fsid)
  if view is None:
    view = PersonView(id=fsid)
  view.has_duplicates = duplicates
  view.has_record_hints = record_hints

  def relative(pid):
    if not pid:
      return None
    person = persons.get(pid)
    return person.summary() if person else Relative(fsid=pid)

  # parents: child-and-parents relationships where fsid is the child
  for cap_id in sorted(k for k in caps if k):
    cap = caps[cap_id]
    if _ref_id(cap.get('child')) != fsid:
      continue
    father = relative(_ref_id(cap.get('parent1') or cap.get('father')))
    mother = relative(_ref_id(cap.get('parent2') or cap.get('mother')))
    # parent1/parent2 are usually father/mother; trust the gender when known
    if ((father and father.gender == FEMALE) or (mother and mother.gender == MALE)):
      father, mother = mother, father
    view.parent_families.append(ParentFamily(father=father, mother=mother, id=cap_id))
  known_parents = view.parent_ids()
  for rel_id in sorted(k for k in rels if k):
    rel = rels[rel_id]
    if rel.get('type') != PARENT_CHILD or _ref_id(rel.get('person2')) != fsid:
      continue
    parent = relative(_ref_id(rel.get('person1')))
    if parent and parent.fsid not in known_parents:
      known_parents.add(parent.fsid)
      family = (ParentFamily(mother=parent, id=rel_id) if parent.gender == FEMALE
                else ParentFamily(father=parent, id=rel_id))
      view.parent_families.append(family)

  # spouses: couple relationships of fsid
  by_spouse = {}
  for rel_id in sorted(k for k in rels if k):
    rel = rels[rel_id]
    if rel.get('type') != COUPLE:
      continue
    p1, p2 = _ref_id(rel.get('person1')), _ref_id(rel.get('person2'))
    if fsid not in (p1, p2):
      continue
    spouse_id = p2 if p1 == fsid else p1
    family = SpouseFamily(spouse=relative(spouse_id), id=rel_id,
                          facts=[parse_fact(f) for f in rel.get('facts') or ()])
    view.spouse_families.append(family)
    by_spouse.setdefault(spouse_id, family)

  # children: child-and-parents relationships where fsid is a parent,
  # grouped by the other parent
  for cap_id in sorted(k for k in caps if k):
    cap = caps[cap_id]
    p1 = _ref_id(cap.get('parent1') or cap.get('father'))
    p2 = _ref_id(cap.get('parent2') or cap.get('mother'))
    if fsid not in (p1, p2):
      continue
    other = p2 if p1 == fsid else p1
    family = by_spouse.get(other)
    if family is None:
      family = SpouseFamily(spouse=relative(other))
      view.spouse_families.append(family)
      by_spouse[other] = family
    child = relative(_ref_id(cap.get('child')))
    if child and child.fsid not in {c.fsid for c in family.children}:
      family.children.append(child)
  return view


def duplicates_from(response):
  """ matches response -> True / False, None if unknown """
  if response is None:
    return None
  if response.status == 204:
    return False
  if response.status == 200:
    body = response.body if isinstance(response.body, dict) else {}
    return bool(body.get('entries'))
  return None


def record_hints_from(response):
  """ record-matches response -> True / False, None if unknown (403 included) """
  if response is None or response.status not in (200, 204):
    return None
  if response.status == 204 or not isinstance(response.body, dict):
    return False
  data = response.body.get('data') or {}
  return bool(data.get('matches'))
