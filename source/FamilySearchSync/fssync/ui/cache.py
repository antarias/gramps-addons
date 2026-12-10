#
# FamilySearch Sync - Copyright © 2026 Antonio Arias - GPL-3.0-or-later
#
"""
Where the persistent FamilySearch cache of a tree lives, and how a tool
puts it in front of its client.
"""
import hashlib
import os
import time

from ..fsclient import CachedSource, CaptureSource, FsClient, ResponseStore

DAY = 24 * 3600
FOLDER = 'familysearch-sync'
CACHE_DAYS = 7    # default age of the FamilySearch data reused from the cache


def cache_folder():
  from gramps.gen.const import USER_DATA_VERSION
  return os.path.join(USER_DATA_VERSION, FOLDER)


def cache_path(db):
  """ <Gramps user folder>/gramps60/familysearch-sync/<tree id>.sqlite """
  dbid = None
  try:
    dbid = db.get_dbid()
  except Exception:
    pass
  if not dbid:
    path = db.get_save_path() or 'tree'
    dbid = hashlib.sha1(path.encode('utf-8')).hexdigest()[:12]
  return os.path.join(cache_folder(), '%s.sqlite' % dbid)


def cached_client(client, db, days, started=None):
  """
  (client, cached source) where the client reads FamilySearch responses
  downloaded in the last `days` days from the tree's cache. With days=0
  only what this run downloads is reused. A capture (development) is not
  cached: (client, None).
  """
  if isinstance(client.source, (CaptureSource, CachedSource)):
    return client, None
  started = int(time.time()) if started is None else started
  fresh_after = started - days * DAY if days > 0 else started
  source = CachedSource(client.source, ResponseStore(cache_path(db)), fresh_after)
  return FsClient(source), source


def cache_text(source):
  """ one line for the results: how much came from the cache """
  if source is None:
    return ''
  return ('FamilySearch responses read from the cache: %d, downloaded: %d'
          % (source.hits, source.downloads))
