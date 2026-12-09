#
# FamilySearch Sync - Copyright © 2026 Antonio Arias
# Based on PersonFS komparo.py, Copyright © 2022 Jean Michault
# License «GPL-3.0-or-later»
#
"""
Compare service: compare the linked persons with FamilySearch and tag them.

  service = CompareService(db, cache)
  items = service.plan(handles, days=0, force=True)        # Gramps thread
  for item in items:
    item.view, item.error = service.fetch(item)            # worker thread
    outcome = service.apply(item, txn)                     # Gramps thread
"""
import time
from dataclasses import dataclass, field
from typing import List, Optional

from ..compare import compare, tags_for
from ..compare.tags import change_tags, TAG_NAMES
from ..fsclient import FsError, PersonNotFound, PersonDeleted, SessionExpired
from ..gramps_adapter import read_person, get_fsid, writer
from ..gramps_adapter.status import StatusStore
from ..model import PersonView

DAY = 24 * 3600


@dataclass
class CompareItem:
  handle: str
  fsid: str
  gramps_id: str = ''
  view: Optional[PersonView] = None     # set by fetch
  error: Optional[str] = None           # set by fetch when FamilySearch failed


@dataclass
class CompareOutcome:
  item: CompareItem
  tags: List[str] = field(default_factory=list)   # tag names the person has now
  changed: bool = False                            # tags or link written
  relinked_to: Optional[str] = None                # new id after a merge in FamilySearch
  error: Optional[str] = None


class CompareService:

  def __init__(self, db, cache, now=None):
    self.db = db
    self.cache = cache
    self.now = now or int(time.time())
    self.store = StatusStore(db)

  # -- Gramps thread ---------------------------------------------------

  def plan(self, handles, days=0, force=True):
    """
    linked persons among handles, least recently compared first. Without
    force, persons compared less than `days` days ago are left out.
    """
    limit = self.now - days * DAY
    items = []
    for handle in handles:
      person = self.db.get_person_from_handle(handle)
      fsid = get_fsid(person) if person else None
      if not fsid:
        continue
      compared = self.store.get(handle).compared or 0
      if not force and days and compared >= limit:
        continue
      items.append((compared, person.get_gramps_id(), CompareItem(handle, fsid,
                                                                  person.get_gramps_id())))
    items.sort(key=lambda entry: (entry[0], entry[1]))
    return [item for _c, _g, item in items]

  def prepare(self, txn=None):
    """ create the status table and tags before the run (one transaction) """
    with writer.transaction(self.db, 'FamilySearch: compare', txn) as t:
      self.store.ensure_table()
      writer.ensure_tags(self.db, t)

  def apply(self, item, txn):
    """ compare one fetched person and write its tags and status """
    outcome = CompareOutcome(item)
    if item.error or item.view is None:
      outcome.error = item.error or 'not downloaded'
      return outcome
    person = self.db.get_person_from_handle(item.handle)
    if person is None:                      # deleted meanwhile
      outcome.error = 'deleted in Gramps'
      return outcome
    view = item.view
    if view.id and view.id != item.fsid:
      # FamilySearch merged the person into another one: follow the merge
      outcome.changed |= writer.link_person(self.db, item.handle, view.id, txn)
      outcome.relinked_to = view.id
      person = self.db.get_person_from_handle(item.handle)
    differences = compare(read_person(self.db, person), view)
    computed = tags_for(differences, view.has_duplicates, view.has_record_hints)
    status = self.store.get(item.handle)
    computed.update(change_tags(status, computed['FS_Identa'], person.get_change_time(),
                                view.last_modified, self.now))
    status.fsid = view.id or item.fsid
    status.essentials_ok = not computed['FS_Esenco']
    self.store.put(status)
    outcome.changed |= writer.set_tags(self.db, item.handle, computed, txn)
    person = self.db.get_person_from_handle(item.handle)
    outcome.tags = sorted(TAG_NAMES[key] for key in writer.current_tags(self.db, person))
    return outcome

  # -- worker thread ---------------------------------------------------

  def fetch(self, item):
    """
    download the FamilySearch person of item -> (view, error). Only
    SessionExpired is raised: it stops the whole run.
    """
    try:
      return self.cache.person_view(item.fsid), None
    except SessionExpired:
      raise
    except PersonDeleted:
      return None, 'deleted in FamilySearch'
    except PersonNotFound:
      return None, 'not found in FamilySearch'
    except FsError as error:
      return None, str(error)

  # -- both, in sequence (tests, dev scripts) ---------------------------

  def run(self, items, batch=50, progress=None, cancelled=lambda: False):
    """ fetch and apply every item in this thread; one transaction per batch """
    self.prepare()
    outcomes = []
    for start in range(0, len(items), batch):
      if cancelled():
        break
      chunk = items[start:start + batch]
      for item in chunk:
        item.view, item.error = self.fetch(item)
      with writer.transaction(self.db, 'FamilySearch: compare') as txn:
        for item in chunk:
          outcomes.append(self.apply(item, txn))
          if progress:
            progress(len(outcomes), len(items))
    return outcomes


def summary(outcomes):
  """ text summary of a run """
  counts = {}
  errors = []
  relinked = []
  for outcome in outcomes:
    if outcome.error:
      errors.append('%s [%s]: %s' % (outcome.item.gramps_id, outcome.item.fsid, outcome.error))
      continue
    if outcome.relinked_to:
      relinked.append('%s: %s -> %s' % (outcome.item.gramps_id, outcome.item.fsid,
                                        outcome.relinked_to))
    for tag in outcome.tags:
      counts[tag] = counts.get(tag, 0) + 1
  lines = ['Persons compared: %d' % sum(1 for o in outcomes if not o.error),
           'Persons with changed tags: %d' % sum(1 for o in outcomes if o.changed), '']
  for key in ('FS_Identa', 'FS_Esenco', 'FS_Nomo', 'FS_Gepatro', 'FS_Familio', 'FS_Fakto',
              'FS_Dup', 'FS_Dok', 'FS_Gramps', 'FS_FS', 'FS_Konf'):
    name = TAG_NAMES[key]
    if counts.get(name):
      lines.append('%s: %d' % (name, counts[name]))
  if relinked:
    lines += ['', 'Merged in FamilySearch, link updated (%d):' % len(relinked)]
    lines += ['  ' + line for line in relinked]
  if errors:
    lines += ['', 'Not compared (%d):' % len(errors)]
    lines += ['  ' + line for line in errors]
  return '\n'.join(lines)
