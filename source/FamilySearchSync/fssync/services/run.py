#
# FamilySearch Sync - Copyright © 2026 Antonio Arias - GPL-3.0-or-later
#
""" per-run helpers shared by the services """
import threading


class Cancelled(Exception):
  """ the user cancelled the run """
  quiet = True            # expected: no traceback in the log


class Cache:
  """
  FamilySearch persons downloaded during ONE run (thread-safe). A new run
  starts with a new cache, so nothing stale survives between runs.
  """

  def __init__(self, client):
    self.client = client
    self._views = {}
    self._lock = threading.Lock()

  def person_view(self, fsid, hints=True):
    """ the view of fsid, downloaded once per run (with hints if asked) """
    with self._lock:
      view = self._views.get((fsid, True)) or (None if hints else self._views.get((fsid, False)))
    if view is None:
      view = self.client.person_view(fsid, hints=hints)
      with self._lock:
        for key in {fsid, view.id or fsid}:
          self._views[(key, hints)] = view
    return view

  def __len__(self):
    return len(self._views)
