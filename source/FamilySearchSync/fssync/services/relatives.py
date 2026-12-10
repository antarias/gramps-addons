#
# FamilySearch Sync - Copyright © 2026 Antonio Arias - GPL-3.0-or-later
#
"""
Import the relatives that FamilySearch shows and Gramps does not (the dark
yellow rows of Parents and of Spouses and children), and link the Gramps
relatives not linked yet.

For each relative, without duplicating persons:
- CONNECT  a Gramps person is already linked to it: only join the family;
- LINK     a Gramps person not linked yet looks the same: link it, then join;
- CREATE   nobody in Gramps: download it, create it (names, sex, events,
           link) and join.
Joining: a parent goes to the Gramps parent family with that place empty
(with the same other parent when FamilySearch has one), or to a new
family; a spouse to a new family; a child to the family with the spouse
of the FamilySearch family.

plan() reads the database (GTK thread), fetch() only downloads (worker),
apply() writes inside the caller's transaction.
"""
from dataclasses import dataclass, field
from typing import List, Optional

from ..compare import linking, matching
from ..compare.candidates import summary
from ..compare.engine import FAMILY, FS_ONLY, NOT_LINKED, PARENTS
from ..gramps_adapter import get_fsid, writer
from ..gramps_adapter.reader import relative as gramps_relative
from ..model import FEMALE, MALE, Relative

CONNECT, LINK, CREATE, LINK_ONLY = 'connect', 'link', 'create', 'link_only'
ROLES = {'Father': 'father', 'Mother': 'mother', 'Spouse': 'spouse', 'Child': 'child'}
MAX_CANDIDATES = 3


class CannotJoin(Exception):
  """ the relative cannot be joined to a family (shown to the user) """


@dataclass
class RelativeAction:
  kind: str
  role: str                          # father, mother, spouse, child
  fs: Relative                       # the FamilySearch relative
  text: str                          # what it does, in English
  handle: Optional[str] = None       # Gramps person (CONNECT, LINK, LINK_ONLY)
  other_parent: Optional[str] = None # FamilySearch id of the other parent / the spouse
  family: Optional[str] = None       # Gramps family to join, when known
  alternative: bool = False          # only in the row menu
  view: object = None                # PersonView downloaded for CREATE
  result: Optional[str] = None       # Gramps person connected, linked or created (apply)
  evidence: object = None            # compare.linking.Evidence of a LINK


def _label(rel):
  return str(rel.name) if rel and rel.name else (rel.fsid if rel else '?')


def _years(rel):
  if rel.birth_year or rel.death_year:
    return ' (%s-%s)' % (rel.birth_year or '', rel.death_year or '')
  return ''


def is_relative_row(difference):
  return (difference.section in (PARENTS, FAMILY) and difference.field in ROLES
          and isinstance(difference.fs_ref, Relative) and bool(difference.fs_ref.fsid)
          and difference.kind in (FS_ONLY, NOT_LINKED))


def _other_parent(fs_view, difference, role):
  """ FamilySearch id of the other parent (parents) or of the spouse (children) """
  if role in ('father', 'mother'):
    for family in fs_view.parent_families:
      if family.id == difference.family:
        other = family.mother if role == 'father' else family.father
        return other.fsid if other else None
    return None
  if role == 'child':
    for family in fs_view.spouse_families:
      if family.id == difference.family or any(
          c.fsid == difference.fs_ref.fsid for c in family.children):
        return family.spouse.fsid if family.spouse else None
  return None


def linked_handles(db):
  """ FSID -> handle of the linked persons """
  index = {}
  for person in db.iter_people():
    fsid = get_fsid(person)
    if fsid:
      index.setdefault(fsid, person.get_handle())
  return index


def family_evidence(db, handle, role, anchor_handle=None, other_fsid=None, fs_children=()):
  """
  (evidence, text) of the Gramps family of a candidate for role of the anchor
  person: > 0 it is already where FamilySearch puts it, < 0 its relatives are
  linked to other FamilySearch persons, 0 nothing known
  """
  person = db.get_person_from_handle(handle)
  anchor = db.get_person_from_handle(anchor_handle) if anchor_handle else None
  anchor_fsid = get_fsid(anchor) if anchor else None
  spouses, children, parents = set(), set(), set()
  for family_handle in person.get_family_handle_list():
    family = db.get_family_from_handle(family_handle)
    other = (family.get_mother_handle() if family.get_father_handle() == handle
             else family.get_father_handle())
    if other:
      spouses.add(get_fsid(db.get_person_from_handle(other)))
    for ref in family.get_child_ref_list():
      children.add(get_fsid(db.get_person_from_handle(ref.ref)))
  for family_handle in person.get_parent_family_handle_list():
    family = db.get_family_from_handle(family_handle)
    for parent in (family.get_father_handle(), family.get_mother_handle()):
      if parent:
        parents.add(get_fsid(db.get_person_from_handle(parent)))
  spouses.discard(None)
  children.discard(None)
  parents.discard(None)
  if role in ('father', 'mother', 'parent'):
    if other_fsid and other_fsid in spouses:
      return 1, 'married to the other parent'
    if anchor_fsid and anchor_fsid in children:
      return 1, 'parent of this person'
  elif role == 'spouse':
    if anchor_fsid and anchor_fsid in spouses:
      return 1, 'married to this person'
    if children & set(fs_children):
      return 1, 'same children'
  elif role == 'child':
    if parents & {anchor_fsid, other_fsid} - {None}:
      return 1, 'same parents'
    if parents:
      return -1, 'parents linked to other persons'
  return 0, ''


def _birth_year(db, handle):
  if not handle:
    return None
  return gramps_relative(db, handle).birth_year


def similar_unlinked(db, fs, exclude=(), limit=MAX_CANDIDATES, role=None, anchor_handle=None,
                     other_fsid=None, fs_children=()):
  """
  [(Evidence, Relative)] of the Gramps persons not linked that may be fs,
  the most certain first. Only proposable ones (compare.linking): a
  similar name is not enough when nothing else agrees.
  """
  wanted = summary(fs)
  surname = wanted.surname
  anchor_birth = _birth_year(db, anchor_handle)
  found = []
  for person in db.iter_people():
    if person.get_handle() in exclude or get_fsid(person):
      continue
    name = person.get_primary_name()
    own = ' '.join(s.get_surname() for s in name.get_surname_list() if s.get_surname())
    quick = matching.name_similarity(own, surname)
    if surname and own and (quick is None or quick < 0.5):
      continue
    rel = gramps_relative(db, person.get_handle())
    family, family_text = (family_evidence(db, person.get_handle(), role, anchor_handle,
                                           other_fsid, fs_children) if role else (0, ''))
    evidence = linking.judge(summary(rel), wanted, role, anchor_birth, family, family_text)
    if evidence.proposable:
      found.append((evidence, rel))
  found.sort(key=lambda pair: (not pair[0].certain, -pair[0].score))
  return found[:limit]


def plan(db, gramps_view, fs_view, difference, linked=None):
  """ actions for one relative row, the default first """
  if not is_relative_row(difference):
    return []
  role = ROLES[difference.field]
  fs = difference.fs_ref
  name = _label(fs) + _years(fs)
  if difference.kind == NOT_LINKED:
    gr = difference.gramps_ref
    if gr is None or not gr.handle:
      return []
    return [RelativeAction(LINK_ONLY, role, fs, 'Link %s to %s %s' % (
        _label(gr), fs.fsid, name), handle=gr.handle)]
  linked = linked_handles(db) if linked is None else linked
  other = _other_parent(fs_view, difference, role)
  family = None
  if role == 'child' and difference.family in {f.id for f in gramps_view.spouse_families}:
    family = difference.family            # a Gramps family on the same row
  common = dict(other_parent=other, family=family)
  owner = linked.get(fs.fsid)
  if owner:
    person = db.get_person_from_handle(owner)
    return [RelativeAction(CONNECT, role, fs, 'Add %s (%s, already linked) as %s' % (
        name, person.get_gramps_id(), role), handle=owner, **common)]
  fs_children = ()
  if role == 'spouse':
    fs_children = [c.fsid for f in fs_view.spouse_families
                   if f.spouse and f.spouse.fsid == fs.fsid for c in f.children]
  links, create = [], RelativeAction(CREATE, role, fs, 'Create %s from FamilySearch and add as %s'
                                     % (name, role), **common)
  for evidence, rel in similar_unlinked(db, fs, exclude={gramps_view.handle}, role=role,
                                        anchor_handle=gramps_view.handle, other_fsid=other,
                                        fs_children=fs_children):
    person = db.get_person_from_handle(rel.handle)
    links.append(RelativeAction(LINK, role, fs, 'Link %s %s%s to %s and add as %s (%s)' % (
        person.get_gramps_id(), _label(rel), _years(rel), fs.fsid, role, evidence.explain()),
        handle=rel.handle, **common))
    links[-1].evidence = evidence
  # only a certain match is the default; otherwise Create is, and the
  # possible matches are in the row menu
  if links and links[0].evidence.certain:
    for action in links[1:] + [create]:
      action.alternative = True
    return links + [create]
  for action in links:
    action.alternative = True
  return [create] + links


def needs_download(action):
  return action.kind == CREATE and action.view is None


def fetch(client, actions):
  """ worker thread: download the persons to create """
  for action in actions:
    if needs_download(action):
      action.view = client.person_view(action.fs.fsid, relatives=False, hints=False)
  return actions


def _family_with(db, handle, partner_fsid):
  """ a family where handle is a parent and the other parent is linked to partner_fsid
      (None: a family without the other parent) """
  person = db.get_person_from_handle(handle)
  for family_handle in person.get_family_handle_list():
    family = db.get_family_from_handle(family_handle)
    other = (family.get_mother_handle() if family.get_father_handle() == handle
             else family.get_father_handle())
    other_fsid = get_fsid(db.get_person_from_handle(other)) if other else None
    if other_fsid == partner_fsid or (partner_fsid is None and not other):
      return family_handle
  return None


def _join_parent(db, person_handle, parent_handle, action, txn):
  person = db.get_person_from_handle(person_handle)
  role = action.role
  for family_handle in person.get_parent_family_handle_list():
    family = db.get_family_from_handle(family_handle)
    current = family.get_father_handle() if role == 'father' else family.get_mother_handle()
    if current == parent_handle:
      return False
    other = family.get_mother_handle() if role == 'father' else family.get_father_handle()
    other_fsid = get_fsid(db.get_person_from_handle(other)) if other else None
    if not current and (not other or not action.other_parent
                        or other_fsid == action.other_parent):
      return writer.set_parent(db, family_handle, parent_handle, role, txn)
  father, mother = (parent_handle, None) if role == 'father' else (None, parent_handle)
  family_handle = writer.new_family(db, father, mother, txn)
  writer.add_child(db, family_handle, person_handle, txn)
  return True


def _join_spouse(db, person_handle, spouse_handle, txn):
  if _family_with(db, person_handle, get_fsid(db.get_person_from_handle(spouse_handle))):
    return False
  person = db.get_person_from_handle(person_handle)
  spouse = db.get_person_from_handle(spouse_handle)
  if person.get_gender() == person.FEMALE or spouse.get_gender() == spouse.MALE:
    father, mother = spouse_handle, person_handle
  else:
    father, mother = person_handle, spouse_handle
  writer.new_family(db, father, mother, txn)
  return True


def _join_child(db, person_handle, child_handle, action, txn):
  family_handle = action.family or _family_with(db, person_handle, action.other_parent)
  if family_handle is None:
    if action.other_parent:
      raise CannotJoin('add first the other parent (%s) as spouse' % action.other_parent)
    person = db.get_person_from_handle(person_handle)
    if person.get_gender() == person.FEMALE:
      family_handle = writer.new_family(db, None, person_handle, txn)
    else:
      family_handle = writer.new_family(db, person_handle, None, txn)
  return writer.add_child(db, family_handle, child_handle, txn)


def check(db, person_handle, action):
  """ raise CannotJoin before anything is downloaded or written """
  if (action.kind != LINK_ONLY and action.role == 'child' and not action.family
      and action.other_parent and _family_with(db, person_handle, action.other_parent) is None):
    raise CannotJoin('add first the other parent (%s) as spouse' % action.other_parent)


def apply(db, person_handle, action, txn):
  """ write one action (one transaction for all, given by the caller) -> True if changed """
  if action.kind == LINK_ONLY:
    action.result = action.handle
    return writer.link_person(db, action.handle, action.fs.fsid, txn)
  check(db, person_handle, action)
  changed = False
  if action.kind == CONNECT:
    handle = action.handle
  elif action.kind == LINK:
    handle = action.handle
    changed |= writer.link_person(db, handle, action.fs.fsid, txn)
  elif action.kind == CREATE:
    if action.view is None:
      raise CannotJoin('%s was not downloaded' % action.fs.fsid)
    handle = writer.create_person(db, action.view, txn)
    changed = True
  else:
    raise ValueError('unknown relative action %r' % action.kind)
  action.result = handle
  if action.role in ('father', 'mother'):
    changed |= _join_parent(db, person_handle, handle, action, txn)
  elif action.role == 'spouse':
    changed |= _join_spouse(db, person_handle, handle, txn)
  else:
    changed |= _join_child(db, person_handle, handle, action, txn)
  return changed


__all__ = ['RelativeAction', 'CannotJoin', 'is_relative_row', 'plan', 'fetch', 'check', 'apply',
           'needs_download', 'linked_handles', 'similar_unlinked', 'family_evidence',
           'CONNECT', 'LINK', 'CREATE', 'LINK_ONLY']
