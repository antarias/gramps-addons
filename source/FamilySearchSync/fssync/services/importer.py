#
# FamilySearch Sync - a Gramps addon for the FamilySearch Family Tree
#
# Copyright © 2026 Antonio Arias
# License «GPL-3.0-or-later»
#
"""
Import Ancestors and Import Descendants: walk the FamilySearch tree from a
linked person one generation at a time and bring the relatives into Gramps
without duplicating anybody. For each FamilySearch relative (parents going
up; spouses and the children of each couple going down):

- the Gramps relative is already linked to it: nothing to do, walk on;
- a Gramps relative in that place is not linked: propose to link it;
- the Gramps parent is linked to someone else: a conflict, the line stops;
- there is none: join the Gramps person already linked to it (CONNECT),
  link a Gramps person not linked that is certainly it (LINK,
  compare.linking), or create it from FamilySearch (CREATE; only when
  `create`, otherwise the line stops there and the summary lists it).

Going up, only one FamilySearch parent set is followed: the only one, or
the one that agrees with the Gramps parents. Going down, the spouses are
not followed, only the children. `stop`: Gramps persons not to walk down
from (the direct line, when the descendants of each ancestor are imported).
The user ticks the proposals of each generation before anything is
written; each generation is one transaction. Nothing is written to
FamilySearch.

  service = ImportService(db, cache, create=True)
  current = service.start(handle)                   # Gramps thread
  while current:
    views = service.fetch(current)                  # worker thread
    generation = service.build(current, views)      # Gramps thread (build_down: descendants)
    service.download(generation)                    # worker thread (persons to create)
    current = service.accept(generation, ticked)    # Gramps thread (writes)
"""
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

from ..compare import linking
from ..compare.candidates import summary
from ..fsclient import FsError, SessionExpired
from ..gramps_adapter import get_fsid, read_person, writer
from ..gramps_adapter import sources as gramps_sources
from ..gramps_adapter.reader import relative
from . import relatives
from .relatives import CONNECT, CREATE, LINK, LINK_ONLY, RelativeAction


def describe(rel):
  name = rel.name
  text = ('%s %s' % (name.given, name.surname)).strip() if name else (rel.fsid or '?')
  return '%s (%s-%s)' % (text, rel.birth_year or '?', rel.death_year or '?')


@dataclass
class ImportProposal:
  action: RelativeAction
  anchor_handle: str             # the Gramps person it is a relative of
  anchor_text: str
  fs_text: str
  gramps_text: str = ''          # the Gramps person linked or joined ('' when created)
  why: str = ''
  ticked: bool = True
  notes: str = ''                # other possible Gramps persons, living…
  follow: bool = True            # walk on from this person

  @property
  def what(self):
    if getattr(self.action, 'same_as', None) is not None:
      return 'Add (imported above)'
    return {CONNECT: 'Add (already linked)', LINK: 'Link and add', LINK_ONLY: 'Link',
            CREATE: 'Create'}[self.action.kind]


@dataclass
class ImportGeneration:
  number: int
  proposals: List[ImportProposal] = field(default_factory=list)
  next: List[Tuple[str, str]] = field(default_factory=list)   # (handle, fsid) to walk on from
  errors: List[str] = field(default_factory=list)


@dataclass
class ImportReport:
  created: List[str] = field(default_factory=list)
  linked: List[str] = field(default_factory=list)
  connected: List[str] = field(default_factory=list)
  already: int = 0
  conflicts: List[str] = field(default_factory=list)
  not_created: List[str] = field(default_factory=list)
  living: List[str] = field(default_factory=list)
  rejected: List[str] = field(default_factory=list)
  several_sets: List[str] = field(default_factory=list)
  errors: List[str] = field(default_factory=list)
  sources: int = 0
  handles: List[str] = field(default_factory=list)     # persons created, linked or joined
  limit_reached: bool = False

  def text(self):
    lines = ['Created: %d' % len(self.created), 'Linked: %d' % len(self.linked),
             'Joined (already linked): %d' % len(self.connected),
             'Already in Gramps and linked: %d' % self.already]
    if self.sources:
      lines.append('Sources added: %d' % self.sources)
    if self.limit_reached:
      lines.append('Stopped: the limit of persons per run was reached.')
    lines.append('')
    for title, items in (('Created', self.created), ('Linked', self.linked),
                         ('Conflicts (check by hand)', self.conflicts),
                         ('Several parent sets in FamilySearch (choose by hand)',
                          self.several_sets),
                         ('Not in Gramps (not created)', self.not_created),
                         ('Living, skipped', self.living),
                         ('Not imported (unticked)', self.rejected),
                         ('Not downloaded', self.errors)):
      if items:
        lines.append('%s: %d' % (title, len(items)))
        lines += ['  ' + item for item in items]
        lines.append('')
    return '\n'.join(lines)


class ImportService:

  def __init__(self, db, cache, create=True, skip_living=True):
    self.db = db
    self.cache = cache
    self.create = create
    self.skip_living = skip_living
    self.report = ImportReport()
    self.generation = 0
    self.stop = set()               # Gramps handles not to walk down from
    self._visited = {'up': set(), 'down': set()}
    self._linked = None

  # -- Gramps thread ---------------------------------------------------

  def start(self, handle):
    """ [(handle, fsid)] of the start person; ValueError if it is not linked """
    person = self.db.get_person_from_handle(handle)
    fsid = get_fsid(person) if person else None
    if not fsid:
      raise ValueError('the start person is not linked to FamilySearch')
    self._linked = relatives.linked_handles(self.db)
    return [(handle, fsid)]

  def restart(self):
    """ a new walk (the collateral lines) in the same run and report """
    self.generation = 0

  def _new_generation(self, current, direction):
    self.generation += 1
    visited = self._visited[direction]
    current = [(h, f) for h, f in dict.fromkeys(current) if h not in visited]
    visited.update(h for h, _f in current)
    return ImportGeneration(self.generation), current

  def _view(self, generation, views, handle, fsid):
    view, error = views.get(fsid, (None, 'not downloaded'))
    if view is None:
      self.report.errors.append('%s [%s]: %s' % (describe(relative(self.db, handle)), fsid,
                                                  error))
    return view

  @staticmethod
  def _add(generation, proposed, proposal):
    """ the same relative twice in one generation: join the one imported first """
    if proposal is None:
      return
    first = proposed.get(proposal.action.fs.fsid)
    if first is not None and proposal.action.kind in (CREATE, LINK):
      proposal.action.kind = CONNECT
      proposal.action.same_as = first
      proposal.gramps_text = '(the one above)'
      proposal.why = 'also %s of %s' % (first.action.role, first.anchor_text)
      proposal.notes = ''
    proposed.setdefault(proposal.action.fs.fsid, proposal)
    generation.proposals.append(proposal)

  # ancestors

  def _parent_set(self, view, gramps_ids, child_text):
    """ the FamilySearch parent set to follow, or None """
    sets = [f for f in view.parent_families if (f.father and f.father.fsid)
            or (f.mother and f.mother.fsid)]
    if len(sets) <= 1:
      return sets[0] if sets else None
    agreeing = [f for f in sets
                if {r.fsid for r in (f.father, f.mother) if r} & gramps_ids]
    if len(agreeing) == 1:
      return agreeing[0]
    self.report.several_sets.append('%s: %s' % (child_text, '; '.join(
        ' + '.join('%s [%s]' % (describe(r), r.fsid) for r in (f.father, f.mother) if r)
        for f in sets)))
    return None

  def build(self, current, views):
    """ proposals for the parents of the persons in current -> ImportGeneration """
    generation, current = self._new_generation(current, 'up')
    proposed = {}                      # fsid -> first proposal (pedigree collapse)
    for handle, fsid in current:
      view = self._view(generation, views, handle, fsid)
      if view is None:
        continue
      child = relative(self.db, handle)
      child_text = describe(child)
      person = self.db.get_person_from_handle(handle)
      gramps_parents = {'father': None, 'mother': None}
      family_handle = person.get_main_parents_family_handle()
      if family_handle:
        family = self.db.get_family_from_handle(family_handle)
        gramps_parents['father'] = relative(self.db, family.get_father_handle())
        gramps_parents['mother'] = relative(self.db, family.get_mother_handle())
      gramps_ids = {r.fsid for r in gramps_parents.values() if r and r.fsid}
      parents = self._parent_set(view, gramps_ids, child_text)
      if parents is None:
        continue
      for role, fs, other in (('father', parents.father, parents.mother),
                              ('mother', parents.mother, parents.father)):
        if fs is None or not fs.fsid:
          continue
        other_fsid = other.fsid if other else None
        self._add(generation, proposed, self._parent(
            generation, role, fs, other_fsid, handle, child, child_text, gramps_parents[role]))
    return generation

  def _parent(self, generation, role, fs, other_fsid, handle, child, child_text, parent):
    if parent is None:
      return self._new_relative(role, fs, other_fsid, handle, child_text)
    role_text = '%s of %s' % (role, child_text)
    fs_text = '%s [%s]' % (describe(fs), fs.fsid)
    if parent.fsid == fs.fsid:
      self.report.already += 1
      generation.next.append((parent.handle, parent.fsid))
      return None
    if parent.fsid:
      self.report.conflicts.append('%s: %s is linked to %s, but FamilySearch shows %s'
                                   % (role_text, describe(parent), parent.fsid, fs_text))
      return None
    evidence = linking.judge(summary(parent), summary(fs), role, child.birth_year,
                             family=1, family_text='parent in Gramps')
    if not evidence.proposable:
      self.report.conflicts.append('%s: %s in Gramps, %s in FamilySearch (%s)'
                                   % (role_text, describe(parent), fs_text,
                                      evidence.explain()))
      return None
    action = RelativeAction(LINK_ONLY, role, fs, 'Link', handle=parent.handle,
                            other_parent=other_fsid)
    return ImportProposal(action, handle, child_text, fs_text, describe(parent),
                          evidence.explain(), evidence.certain)

  # descendants

  def _gramps_family(self, handle):
    """ (spouses, children) of a Gramps person: lists of Relative """
    person = self.db.get_person_from_handle(handle)
    spouses, children = [], []
    for family_handle in person.get_family_handle_list():
      family = self.db.get_family_from_handle(family_handle)
      other = (family.get_mother_handle() if family.get_father_handle() == handle
               else family.get_father_handle())
      if other:
        spouses.append(relative(self.db, other))
      children += [relative(self.db, ref.ref) for ref in family.get_child_ref_list()]
    return spouses, children

  def build_down(self, current, views):
    """ proposals for the spouses and children of the persons in current """
    generation, current = self._new_generation(current, 'down')
    proposed = {}
    couples = set()           # a couple's children once, from whichever parent comes first
    for handle, fsid in current:
      view = self._view(generation, views, handle, fsid)
      if view is None:
        continue
      person = relative(self.db, handle)
      person_text = describe(person)
      spouses, children = self._gramps_family(handle)
      for couple in view.spouse_families:
        spouse = couple.spouse if couple.spouse and couple.spouse.fsid else None
        spouse_fsid = spouse.fsid if spouse else None
        couple_key = frozenset((fsid, spouse_fsid))
        if spouse_fsid and couple_key in couples:
          continue                      # done from the other parent
        couples.add(couple_key)
        if spouse:
          self._add(generation, proposed, self._in_gramps(
              generation, 'spouse', spouse, None, handle, person, person_text, spouses,
              'spouse in Gramps'))
        for child in couple.children:
          if child.fsid:
            self._add(generation, proposed, self._in_gramps(
                generation, 'child', child, spouse_fsid, handle, person, person_text,
                children, 'child in Gramps'))
    return generation

  def _in_gramps(self, generation, role, fs, other_fsid, handle, anchor, anchor_text, pool,
                 family_text):
    """ a spouse or child: the one in Gramps (pool), or a new relative """
    for rel in pool:
      if rel and rel.fsid == fs.fsid:
        self.report.already += 1
        if role == 'child' and rel.handle not in self.stop:
          generation.next.append((rel.handle, rel.fsid))
        return None
    best = None
    for rel in pool:
      if rel is None or rel.fsid:
        continue
      evidence = linking.judge(summary(rel), summary(fs), role, anchor.birth_year,
                               family=1, family_text=family_text)
      if evidence.proposable and (best is None or evidence.score > best[0].score):
        best = (evidence, rel)
    if best:
      evidence, rel = best
      pool.remove(rel)
      action = RelativeAction(LINK_ONLY, role, fs, 'Link', handle=rel.handle,
                              other_parent=other_fsid)
      return ImportProposal(action, handle, anchor_text, '%s [%s]' % (describe(fs), fs.fsid),
                            describe(rel), evidence.explain(), evidence.certain,
                            follow=role == 'child')
    return self._new_relative(role, fs, other_fsid, handle, anchor_text)

  # both

  def _new_relative(self, role, fs, other_fsid, handle, anchor_text):
    """ no Gramps relative in that place: CONNECT, a certain LINK or CREATE """
    fs_text = '%s [%s]' % (describe(fs), fs.fsid)
    follow = role != 'spouse'
    common = dict(other_parent=other_fsid)
    owner = self._linked.get(fs.fsid)
    if owner:
      action = RelativeAction(CONNECT, role, fs, 'Add', handle=owner, **common)
      return ImportProposal(action, handle, anchor_text, fs_text,
                            describe(relative(self.db, owner)), 'already linked',
                            follow=follow and owner not in self.stop)
    candidates = relatives.similar_unlinked(self.db, fs, exclude={handle}, role=role,
                                            anchor_handle=handle, other_fsid=other_fsid)
    if candidates and candidates[0][0].certain:
      evidence, rel = candidates[0]
      action = RelativeAction(LINK, role, fs, 'Link and add', handle=rel.handle, **common)
      notes = ', '.join('%s (%s)' % (describe(r), e.explain()) for e, r in candidates[1:])
      return ImportProposal(action, handle, anchor_text, fs_text, describe(rel),
                            evidence.explain(), True,
                            'other possible: ' + notes if notes else '', follow=follow)
    others = ', '.join('%s (%s)' % (describe(rel), ev.explain()) for ev, rel in candidates)
    if not self.create:
      self.report.not_created.append('%s of %s: %s%s' % (
          role, anchor_text, fs_text, ' (possible in Gramps: %s)' % others if others else ''))
      return None
    action = RelativeAction(CREATE, role, fs, 'Create', **common)
    return ImportProposal(action, handle, anchor_text, fs_text, '', 'not in Gramps', True,
                          'possible in Gramps (not certain): ' + others if others else '',
                          follow=follow)

  def accept(self, generation, ticked, txn=None):
    """ write the ticked proposals in one transaction -> (handle, fsid) to walk on from """
    ticked_ids = {id(p) for p in ticked}
    nxt = list(generation.next)
    # the spouses first (a child needs the couple), the repeated relatives last
    ordered = sorted(ticked, key=lambda p: (getattr(p.action, 'same_as', None) is not None,
                                            p.action.role == 'child'))
    if ordered:
      with writer.transaction(self.db, 'FamilySearch: Import relatives', txn) as t:
        for proposal in ordered:
          self._write(proposal, t, nxt)
    for proposal in generation.proposals:
      if id(proposal) not in ticked_ids:
        self.report.rejected.append('%s of %s: %s %s' % (
            proposal.action.role, proposal.anchor_text, proposal.what.lower(),
            proposal.fs_text))
    return nxt

  def _write(self, proposal, txn, nxt):
    action = proposal.action
    first = getattr(action, 'same_as', None)
    if first is not None:
      if first.action.result is None:
        return                          # the first one was not imported
      action.handle = first.action.result
    try:
      relatives.check(self.db, proposal.anchor_handle, action)
      relatives.apply(self.db, proposal.anchor_handle, action, txn)
    except relatives.CannotJoin as error:
      self.report.conflicts.append('%s of %s: %s' % (action.role, proposal.anchor_text,
                                                     error))
      return
    if action.result is None:
      return
    line = '%s of %s: %s' % (action.role, proposal.anchor_text, proposal.fs_text)
    if action.kind == CREATE:
      self.report.created.append(line)
    elif action.kind in (LINK, LINK_ONLY):
      self.report.linked.append(line)
    else:
      self.report.connected.append(line)
    self._linked[action.fs.fsid] = action.result
    self.report.handles.append(action.result)
    if first is None and proposal.follow and action.result not in self.stop:
      nxt.append((action.result, action.fs.fsid))

  def add_sources(self, handles, fs_sources):
    """ the FamilySearch sources of the persons imported (Gramps thread) """
    index = gramps_sources.citation_index(self.db)
    with writer.transaction(self.db, 'FamilySearch: Import relatives (sources)') as t:
      for handle in handles:
        person = self.db.get_person_from_handle(handle)
        found = fs_sources.get(handle) or ()
        if person is None or not found:
          continue
        view = read_person(self.db, person)
        for source in found:
          events = [f.handle for f in view.facts if f.handle and f.type in set(source.tags)]
          if gramps_sources.add_source(self.db, handle, source, events, index, t):
            self.report.sources += 1

  # -- worker thread ---------------------------------------------------

  def fetch(self, current, cancelled=lambda: False):
    """ {fsid: (view, error)} for the persons of a generation """
    views = {}
    for _handle, fsid in current:
      if cancelled():
        break
      if fsid in views:
        continue
      try:
        views[fsid] = (self.cache.person_view(fsid, hints=False), None)
      except SessionExpired:
        raise
      except FsError as error:
        views[fsid] = (None, str(error))
    return views

  def download(self, generation, cancelled=lambda: False):
    """
    the persons to create of a generation (with their facts); the living
    ones are left out (skip_living) or marked
    """
    for proposal in list(generation.proposals):
      if cancelled():
        break
      action = proposal.action
      if action.kind == CREATE and action.view is None:
        try:
          action.view = self.cache.person_view(action.fs.fsid, hints=False)
        except SessionExpired:
          raise
        except FsError as error:
          proposal.ticked = False
          proposal.notes = 'not downloaded: %s' % error
          continue
        if action.view.living:
          if self.skip_living:
            generation.proposals.remove(proposal)
            self.report.living.append('%s of %s: %s' % (action.role, proposal.anchor_text,
                                                       proposal.fs_text))
          else:
            proposal.notes = ('living; ' + proposal.notes).rstrip('; ')

  def sources_of(self, handles, cancelled=lambda: False):
    """ {handle: [FsSource]} of the persons imported (worker thread) """
    result = {}
    for handle, fsid in handles:
      if cancelled():
        break
      try:
        view = self.cache.client.person_view(fsid, relatives=False, hints=False, sources=True)
      except SessionExpired:
        raise
      except FsError:
        continue
      result[handle] = view.sources or []
    return result


__all__ = ['ImportService', 'ImportProposal', 'ImportGeneration', 'ImportReport', 'describe']
