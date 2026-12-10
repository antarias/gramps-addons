#
# FamilySearch Sync - Copyright © 2026 Antonio Arias - GPL-3.0-or-later
# Port of the PersonFS tool "FamilySearch: Auto-link Ancestors"
#
"""
Auto-link service: climb the Gramps ancestors of a linked person one
generation at a time and propose links for the parents not linked yet.

For each person of the current generation, the FamilySearch parents come
from that person's own FamilySearch relationships (all parent sets), and
each unlinked Gramps parent is scored against the FamilySearch parents of
the same role with matching.compare. Nothing is written until the user
accepts the proposals; nothing is ever written to FamilySearch.

  service = AutoLinkService(db, cache)
  current = service.start(handle)                   # Gramps thread
  while current:
    views = service.fetch(current)                  # worker thread
    generation = service.build(current, views)      # Gramps thread
    accepted = <the user ticks generation.proposals>
    current = service.accept(generation, accepted)  # Gramps thread (writes)
"""
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from ..compare import matching
from ..fsclient import FsError, SessionExpired
from ..gramps_adapter import get_fsid, writer
from ..gramps_adapter.reader import relative
from ..model import Relative


def summary(rel):
  """ model.Relative -> matching.PersonSummary """
  name = rel.name
  return matching.PersonSummary(given=name.given if name else '',
                                surname=name.surname if name else '',
                                sex=rel.gender, birth_year=rel.birth_year,
                                death_year=rel.death_year)


def describe(rel):
  name = rel.name
  text = ('%s %s' % (name.given, name.surname)).strip() if name else (rel.fsid or '?')
  return '%s (%s-%s)' % (text, rel.birth_year or '?', rel.death_year or '?')


@dataclass
class Proposal:
  role: str                 # 'Father' or 'Mother'
  child: str                # description of the child
  handle: str               # Gramps parent
  fsid: str                 # proposed FamilySearch id
  score: int
  level: str                # 'high', 'medium' or 'low'
  conflicts: List[str] = field(default_factory=list)
  gramps_text: str = ''
  fs_text: str = ''


@dataclass
class Generation:
  number: int
  proposals: List[Proposal] = field(default_factory=list)
  next: List[Tuple[str, str]] = field(default_factory=list)   # (handle, fsid) already linked
  errors: List[str] = field(default_factory=list)


@dataclass
class Report:
  linked: int = 0
  linked_handles: List[str] = field(default_factory=list)   # persons linked in this run
  already_linked: int = 0
  conflicts: List[str] = field(default_factory=list)
  rejected: List[str] = field(default_factory=list)
  missing_in_fs: List[str] = field(default_factory=list)
  missing_in_gramps: List[str] = field(default_factory=list)
  errors: List[str] = field(default_factory=list)

  def text(self):
    lines = ['New links: %d' % self.linked,
             'Parents already linked: %d' % self.already_linked, '']
    for title, items in (('Conflicts (check by hand)', self.conflicts),
                         ('Rejected proposals', self.rejected),
                         ('Parents only in Gramps (missing in FamilySearch)', self.missing_in_fs),
                         ('Parents only in FamilySearch (can be imported)', self.missing_in_gramps),
                         ('Not downloaded', self.errors)):
      lines.append('%s: %d' % (title, len(items)))
      lines += ['  ' + item for item in items]
      lines.append('')
    return '\n'.join(lines)


class AutoLinkService:

  def __init__(self, db, cache):
    self.db = db
    self.cache = cache
    self.report = Report()
    self.generation = 0
    self._visited = set()
    self._used = None

  # -- Gramps thread ---------------------------------------------------

  def start(self, handle):
    """ [(handle, fsid)] of the start person; ValueError if it is not linked """
    person = self.db.get_person_from_handle(handle)
    fsid = get_fsid(person) if person else None
    if not fsid:
      raise ValueError('the start person is not linked to FamilySearch')
    self._used = {}
    for other in self.db.iter_people():
      other_fsid = get_fsid(other)
      if other_fsid:
        self._used[other_fsid] = other.get_handle()
    return [(handle, fsid)]

  def build(self, current, views):
    """ proposals for the parents of the persons in current -> Generation """
    self.generation += 1
    generation = Generation(self.generation)
    current = [(h, f) for h, f in dict.fromkeys(current) if h not in self._visited]
    self._visited.update(h for h, _f in current)
    handled = set()
    for handle, fsid in current:
      view, error = views.get(fsid, (None, 'not downloaded'))
      child = relative(self.db, handle)
      child_text = describe(child)
      if view is None:
        self.report.errors.append('%s [%s]: %s' % (child_text, fsid, error))
        continue
      person = self.db.get_person_from_handle(handle)
      father = mother = None
      family_handle = person.get_main_parents_family_handle()
      if family_handle:
        family = self.db.get_family_from_handle(family_handle)
        father = relative(self.db, family.get_father_handle())
        mother = relative(self.db, family.get_mother_handle())
      candidates = {'Father': [], 'Mother': []}
      for parents in view.parent_families:
        for role, rel in (('Father', parents.father), ('Mother', parents.mother)):
          if rel and rel.fsid and rel.fsid not in {c.fsid for c in candidates[role]}:
            candidates[role].append(rel)
      for role, parent in (('Father', father), ('Mother', mother)):
        if parent is not None:
          if parent.handle in handled:      # siblings share their parents
            continue
          handled.add(parent.handle)
        self._role(generation, role, child_text, parent, candidates[role])
    return generation

  def _role(self, generation, role_name, child_text, parent, candidates):
    role = '%s of %s' % (role_name.lower(), child_text)
    if parent is None and not candidates:
      return
    if parent is not None and not candidates:
      self.report.missing_in_fs.append('%s: %s' % (role, describe(parent)))
      return
    if parent is None:
      for rel in candidates:
        self.report.missing_in_gramps.append('%s: %s [%s]' % (role, describe(rel), rel.fsid))
      return
    ids = [c.fsid for c in candidates]
    if parent.fsid:
      if parent.fsid in ids:
        self.report.already_linked += 1
        generation.next.append((parent.handle, parent.fsid))
      else:
        self.report.conflicts.append('%s: %s is linked to %s, but FamilySearch shows %s'
                                     % (role, describe(parent), parent.fsid, ', '.join(ids)))
      return
    best = None
    for rel in candidates:
      result = matching.compare(summary(parent), summary(rel))
      if len(candidates) > 1:
        result.conflicts.append('%d parents in FS' % len(candidates))
      other = self._used.get(rel.fsid)
      if other and other != parent.handle:
        result.conflicts.append('FSID already used by %s' % describe(relative(self.db, other)))
        result.score = min(result.score, matching.MEDIUM_THRESHOLD - 1)
      if best is None or result.score > best.score:
        best = Proposal(role=role_name, child=child_text, handle=parent.handle,
                        fsid=rel.fsid, score=result.score, level=result.level,
                        conflicts=list(result.conflicts), gramps_text=describe(parent),
                        fs_text=describe(rel))
    if best is not None:
      generation.proposals.append(best)

  def accept(self, generation, accepted, txn=None):
    """ write the accepted links -> (handle, fsid) of the next generation """
    accepted_ids = {id(p) for p in accepted}
    nxt = list(generation.next)
    if accepted:
      with writer.transaction(self.db, 'FamilySearch: Auto-link Ancestors', txn) as t:
        for proposal in accepted:
          writer.link_person(self.db, proposal.handle, proposal.fsid, t)
          self._used[proposal.fsid] = proposal.handle
          nxt.append((proposal.handle, proposal.fsid))
          self.report.linked += 1
          self.report.linked_handles.append(proposal.handle)
    for proposal in generation.proposals:
      if id(proposal) not in accepted_ids:
        self.report.rejected.append('%s of %s: %s <-> %s [%s] (%d)' % (
            proposal.role.lower(), proposal.child, proposal.gramps_text, proposal.fs_text, proposal.fsid,
            proposal.score))
    return nxt

  @staticmethod
  def preselected(proposal, preselect_medium=False):
    return proposal.level == 'high' or (preselect_medium and proposal.level == 'medium')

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
