#
# FamilySearch Sync - Copyright © 2026 Antonio Arias - GPL-3.0-or-later
#
"""
Persistent cache of FamilySearch responses, so a second run does not
download everything again.

  store = ResponseStore(path)                    # one SQLite file per tree
  source = CachedSource(NetworkSource(session), store, fresh_after=t)
  client = FsClient(source)

The store keeps the raw responses (status, headers, JSON body) with the
time they were downloaded, the same shape as the files of dev/fs_capture.py,
so the parsing and the comparison do not change. It lives outside the Gramps
tree and can be deleted at any time. It never holds the session token.
"""
import json
import os
import sqlite3
import threading
import time

from .errors import NotCached
from .session import Response
from .sources import Source

SCHEMA = '''CREATE TABLE IF NOT EXISTS responses (
  name TEXT NOT NULL,
  fsid TEXT NOT NULL,
  status INTEGER NOT NULL,
  url TEXT,
  final_url TEXT,
  headers TEXT,
  body TEXT,
  fetched INTEGER NOT NULL,
  PRIMARY KEY (name, fsid))'''


class ResponseStore:
  """ (endpoint name, FamilySearch id) -> (Response, download time), thread-safe """

  def __init__(self, path):
    self.path = path
    folder = os.path.dirname(path)
    if folder:
      os.makedirs(folder, exist_ok=True)
    self._lock = threading.Lock()
    self._db = sqlite3.connect(path, check_same_thread=False)
    with self._lock:
      self._db.execute(SCHEMA)
      self._db.commit()

  def get(self, name, fsid):
    """ (Response, fetched) or None """
    with self._lock:
      row = self._db.execute(
          'SELECT status, url, final_url, headers, body, fetched FROM responses '
          'WHERE name=? AND fsid=?', (name, fsid)).fetchone()
    if row is None:
      return None
    status, url, final_url, headers, body, fetched = row
    headers = json.loads(headers) if headers else {}
    response = Response(status=status, url=url or '', final_url=final_url or '',
                        headers=headers, body=json.loads(body) if body else None,
                        forwarded_id=_forwarded(headers))
    return response, fetched

  def put(self, name, fsid, response, fetched=None):
    fetched = int(time.time()) if fetched is None else int(fetched)
    body = response.body
    body = json.dumps(body, ensure_ascii=False) if body is not None else None
    with self._lock:
      self._db.execute(
          'INSERT OR REPLACE INTO responses VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
          (name, fsid, response.status, response.url, response.final_url,
           json.dumps(dict(response.headers or {})), body, fetched))
      self._db.commit()

  def forget(self, fsid=None):
    """ drop the responses of one person, or all of them """
    with self._lock:
      if fsid is None:
        self._db.execute('DELETE FROM responses')
      else:
        self._db.execute('DELETE FROM responses WHERE fsid=?', (fsid,))
      self._db.commit()

  def count(self):
    """ number of persons with a stored response """
    with self._lock:
      return self._db.execute('SELECT COUNT(DISTINCT fsid) FROM responses').fetchone()[0]

  def close(self):
    with self._lock:
      self._db.close()


def _forwarded(headers):
  for key, value in (headers or {}).items():
    if key.lower() == 'x-entity-forwarded-id':
      return value
  return None


class StoredSource(Source):
  """
  Answers only from the store, whatever the age of the data: used when
  there is no FamilySearch session (nothing can be downloaded).
  """

  def __init__(self, store):
    self.store = store

  def get(self, name, fsid):
    stored = self.store.get(name, fsid)
    if stored is None:
      raise NotCached('%s of %s is not in the cache' % (name, fsid))
    return stored[0]


def _header(response, name):
  for key, value in (response.headers or {}).items():
    if key.lower() == name:
      return value
  return None


def _pending_duplicates(response):
  """ a stored matches response that lists possible duplicates """
  body = response.body if isinstance(response.body, dict) else {}
  return response.status == 200 and bool(body.get('entries'))


class CachedSource(Source):
  """
  A Source that answers from the store when the stored response was
  downloaded at or after `fresh_after` (Unix seconds), and otherwise asks
  `inner` and stores the answer. Errors raised by `inner` (not found,
  deleted, session expired…) are not stored.

  Merges in FamilySearch must not hide behind the cache: the person of
  someone with possible duplicates is always asked again (one request:
  a merged person answers with the id it was merged into), and when it
  changed, the rest of its data is asked again too.
  """

  def __init__(self, inner, store, fresh_after, now=time.time):
    self.inner = inner
    self.store = store
    self.fresh_after = fresh_after
    self.now = now
    self.hits = 0
    self.downloads = 0
    self.changed = set()        # persons whose person response changed in this run
    self.started = now()        # what was downloaded in this run is never asked again
    self._lock = threading.Lock()

  def _stale(self, name, fsid, fetched):
    if fetched >= self.started:
      return False
    if fsid in self.changed:
      return True
    if name == 'person':
      matches = self.store.get('matches', fsid)
      return matches is not None and _pending_duplicates(matches[0])
    return False

  def get(self, name, fsid):
    stored = self.store.get(name, fsid)
    if (stored is not None and stored[1] >= self.fresh_after
        and not self._stale(name, fsid, stored[1])):
      with self._lock:
        self.hits += 1
      return stored[0]
    response = self.inner.get(name, fsid)
    if (name == 'person' and stored is not None
        and ((response.forwarded_id or _forwarded(response.headers)) != stored[0].forwarded_id
             or _header(response, 'last-modified') != _header(stored[0], 'last-modified'))):
      with self._lock:
        self.changed.add(fsid)
    self.store.put(name, fsid, response, self.now())
    with self._lock:
      self.downloads += 1
    return response


DAY = 24 * 3600


def source_for(store, inner=None, days=7, refresh=False, now=None):
  """
  The source to read one person with: only the store when there is no
  network source (not signed in); otherwise the store for data younger than
  `days` days, or nothing from before now when refresh is asked.
  """
  if inner is None:
    return StoredSource(store)
  now = int(time.time()) if now is None else now
  fresh_after = now if refresh else now - days * DAY
  return CachedSource(inner, store, fresh_after)
