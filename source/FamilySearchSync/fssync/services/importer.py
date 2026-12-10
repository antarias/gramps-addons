#
# FamilySearch Sync - a Gramps addon for the FamilySearch Family Tree
#
# Copyright © 2026 Antonio Arias
# License «GPL-3.0-or-later»
#
"""
Import Ancestors: climb the FamilySearch ancestors of a linked person one
generation at a time and bring the parents into Gramps without duplicating
anybody. For each FamilySearch parent of a person of the generation:

- the Gramps parent is linked to it: nothing to do, climb on;
- the Gramps parent is not linked: propose to link it (as Auto-link does);
- the Gramps parent is linked to someone else: a conflict, the line stops;
- there is no Gramps parent: join the Gramps person already linked to it
  (CONNECT), link a Gramps person not linked that is certainly it (LINK,
  compare.linking), or create it from FamilySearch (CREATE).

Only one FamilySearch parent set is followed: the only one, or the one that
agrees with the Gramps parents; with several and nothing to choose by, it
is reported and that line stops. The user ticks the proposals of each
generation before anything is written; each generation is one transaction.
Nothing is ever written to FamilySearch.

  service = ImportService(db, cache)
  current = service.start(handle)                   # Gramps thread
  while current:
    views = service.fetch(current)                  # worker thread
    generation = service.build(current, views)      # Gramps thread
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
from .autolink import describe
from .relatives import CONNECT, CREATE, LINK, LINK_ONLY, RelativeAction


@dataclass
class ImportProposal:
  action: RelativeAction
  child_handle: str
  child_text: str
  fs_text: str
  gramps_text: str = ''          # the Gramps person linked or joined ('' when created)
  why: str = ''
  ticked: bool = True
  notes: str = ''                # other possible Gramps persons, living…

  @property
  def what(self):
    return {CONNECT: 'Add (already linked)', LINK: 'Link and add', LINK_ONLY: 'Link',
            CREATE: 'Create'}[self.action.kind]


@dataclass
class ImportGeneration:
  number: int
  proposals: List[ImportProposal] = field(default_factory=list)
  next: List[Tuple[str, str]] = field(default_factory=list)   # (handle, fsid) to climb from
  errors: List[str] = field(default_factory=list)


@dataclass
class ImportReport:
  created: List[str] = field(default_factory=list)
  linked: List[str] = field(default_factory=list)
  connected: List[str] = field(default_factory=list)
  already: int = 0
  conflicts: List[str] = field(default_factory=list)
  rejected: List[str] = field(default_factory=list)
  several_sets: List[str] = field(default_factory=list)
  errors: List[str] = field(default_factory=list)
  sources: int = 0
  handles: List[str] = field(default_factory=list)     # persons created, linked or joined

  def text(self):
    lines = ['Created: %d' % len(self.created), 'Linked: %d' % len(self.linked),
             'Joined (already linked): %d' % len(self.connected),
             'Parents already in Gramps and linked: %d' % self.already]
    if self.sources:
      lines.append('Sources added: %d' % self.sources)
    lines.append('')
    for title, items in (('Created', self.created), ('Linked', self.linked),
                         ('Conflicts (check by hand)', self.conflicts),
                         ('Several parent sets in FamilySearch (choose by hand)',
                          self.several_sets),
                         ('Not imported (unticked)', self.rejected),
                         ('Not downloaded', self.errors)):
      if items:
        lines.append('%s: %d' % (title, len(items)))
        lines += ['  ' + item for item in items]
        lines.append('')
    return '\n'.join(lines)


class ImportService:

  def __init__(self, db, cache):
    self.db = db
    self.cache = cache
    self.report = ImportReport()
    self.generation = 0
    self._visited = set()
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
    self.generation += 1
    generation = ImportGeneration(self.generation)
    current = [(h, f) for h, f in dict.fromkeys(current) if h not in self._visited]
    self._visited.update(h for h, _f in current)
    proposed = {}                      # fsid -> first proposal (pedigree collapse)
    for handle, fsid in current:
      view, error = views.get(fsid, (None, 'not downloaded'))
      child = relative(self.db, handle)
      child_text = describe(child)
      if view is None:
        self.report.errors.append('%s [%s]: %s' % (child_text, fsid, error))
        continue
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
        proposal = self._proposal(generation, role, fs, other_fsid, handle, child,
                                  child_text, gramps_parents[role])
        if proposal is None:
          continue
        first = proposed.get(fs.fsid)
        if first is not None and proposal.action.kind in (CREATE, LINK):
          # the same ancestor twice in this generation: join the one imported first
          proposal.action.kind = CONNECT
          proposal.action.same_as = first
          proposal.notes = 'also parent of %s' % first.child_text
        proposed.setdefault(fs.fsid, proposal)
        generation.proposals.append(proposal)
    return generation

  def _proposal(self, generation, role, fs, other_fsid, handle, child, child_text, parent):
    role_text = '%s of %s' % (role, child_text)
    fs_text = '%s [%s]' % (describe(fs), fs.fsid)
    common = dict(other_parent=other_fsid)
    if parent is not None:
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
      action = RelativeAction(LINK_ONLY, role, fs, 'Link', handle=parent.handle, **common)
      return ImportProposal(action, handle, child_text, fs_text, describe(parent),
                            evidence.explain(), evidence.certain)
    owner = self._linked.get(fs.fsid)
    if owner:
      action = RelativeAction(CONNECT, role, fs, 'Add', handle=owner, **common)
      return ImportProposal(action, handle, child_text, fs_text,
                            describe(relative(self.db, owner)), 'already linked')
    candidates = relatives.similar_unlinked(self.db, fs, exclude={handle}, role=role,
                                            anchor_handle=handle, other_fsid=other_fsid)
    others = ', '.join('%s (%s)' % (describe(rel), ev.explain()) for ev, rel in candidates)
    if candidates and candidates[0][0].certain:
      evidence, rel = candidates[0]
      action = RelativeAction(LINK, role, fs, 'Link and add', handle=rel.handle, **common)
      notes = ', '.join('%s (%s)' % (describe(r), e.explain()) for e, r in candidates[1:])
      return ImportProposal(action, handle, child_text, fs_text, describe(rel),
                            evidence.explain(), True,
                            'other possible: ' + notes if notes else '')
    action = RelativeAction(CREATE, role, fs, 'Create', **common)
    return ImportProposal(action, handle, child_text, fs_text, '', 'not in Gramps', True,
                          'possible in Gramps (not certain): ' + others if others else '')

  def accept(self, generation, ticked, txn=None):
    """ write the ticked proposals in one transaction -> (handle, fsid) to climb from """
    ticked_ids = {id(p) for p in ticked}
    nxt = list(generation.next)
    ordered = sorted(ticked, key=lambda p: getattr(p.action, 'same_as', None) is not None)
    if ordered:
      with writer.transaction(self.db, 'FamilySearch: Import Ancestors', txn) as t:
        for proposal in ordered:
          action = proposal.action
          first = getattr(action, 'same_as', None)
          if first is not None:
            if first.action.result is None:
              continue                  # the first one was not imported
            action.handle = first.action.result
          try:
            relatives.check(self.db, proposal.child_handle, action)
            relatives.apply(self.db, proposal.child_handle, action, t)
          except relatives.CannotJoin as error:
            self.report.conflicts.append('%s of %s: %s' % (action.role, proposal.child_text,
                                                           error))
            continue
          if action.result is None:
            continue
          line = '%s of %s: %s' % (action.role, proposal.child_text, proposal.fs_text)
          if action.kind == CREATE:
            self.report.created.append(line)
          elif action.kind in (LINK, LINK_ONLY):
            self.report.linked.append(line)
          else:
            self.report.connected.append(line)
          self._linked[action.fs.fsid] = action.result
          self.report.handles.append(action.result)
          if first is None:
            nxt.append((action.result, action.fs.fsid))
    for proposal in generation.proposals:
      if id(proposal) not in ticked_ids:
        self.report.rejected.append('%s of %s: %s %s' % (
            proposal.action.role, proposal.child_text, proposal.what.lower(),
            proposal.fs_text))
    return nxt

  def add_sources(self, handles, fs_sources):
    """ the FamilySearch sources of the persons imported (Gramps thread) """
    index = gramps_sources.citation_index(self.db)
    with writer.transaction(self.db, 'FamilySearch: Import Ancestors (sources)') as t:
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
    """ the persons to create of a generation (with their facts) """
    for proposal in generation.proposals:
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


__all__ = ['ImportService', 'ImportProposal', 'ImportGeneration', 'ImportReport']
