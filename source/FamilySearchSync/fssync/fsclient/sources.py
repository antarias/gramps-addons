#
# FamilySearch Sync - Copyright © 2026 Antonio Arias - GPL-3.0-or-later
#
"""
Where FamilySearch responses come from: the network, or files captured by
dev/fs_capture.py (tests and offline work).
"""
import json
import os

from .errors import NotCaptured
from .session import FS_JSON, ATOM_JSON, Response

# name -> (path template, Accept, statuses returned instead of raised)
# (None: every status is returned; hints that fail are only "unknown")
ENDPOINTS = {
    'person': ('/platform/tree/persons/{id}', FS_JSON, (200, 204)),
    'parents': ('/platform/tree/persons/{id}/parents', FS_JSON, (200, 204)),
    'spouses': ('/platform/tree/persons/{id}/spouses', FS_JSON, (200, 204)),
    'children': ('/platform/tree/persons/{id}/children', FS_JSON, (200, 204)),
    'sources': ('/platform/tree/persons/{id}/sources', FS_JSON, (200, 204)),
    'notes': ('/platform/tree/persons/{id}/notes', FS_JSON, (200, 204)),
    'matches': ('/platform/tree/persons/{id}/matches', ATOM_JSON, None),
    'record-matches': ('https://www.familysearch.org/service/tree/tree-data/'
                       'record-matches/{id}', 'application/json', None),
}


class Source:
  """ get(name, fsid) -> Response, name being a key of ENDPOINTS """

  def get(self, name, fsid):
    raise NotImplementedError


class NetworkSource(Source):

  def __init__(self, session):
    self.session = session

  def get(self, name, fsid):
    path, accept, allowed = ENDPOINTS[name]
    return self.session.get(path.format(id=fsid), accept=accept, allowed=allowed)


class CaptureSource(Source):
  """
  Reads <folder>/persons/<FSID>/<name>.json as saved by dev/fs_capture.py
  (keys url, final_url, status, headers, body).
  """

  def __init__(self, folder):
    self.folder = folder

  def path(self, name, fsid):
    return os.path.join(self.folder, 'persons', fsid, name + '.json')

  def has(self, name, fsid):
    return os.path.exists(self.path(name, fsid))

  def get(self, name, fsid):
    path = self.path(name, fsid)
    if not os.path.exists(path):
      raise NotCaptured('%s of %s was not captured' % (name, fsid))
    with open(path, encoding='utf-8') as f:
      data = json.load(f)
    headers = data.get('headers') or {}
    body = data.get('body')
    if isinstance(body, str):          # a non-JSON body saved as text
      body = None
    return Response(status=data.get('status', 200), url=data.get('url', ''),
                    final_url=data.get('final_url', ''), headers=headers,
                    body=body, forwarded_id=headers.get('X-Entity-Forwarded-Id'))
