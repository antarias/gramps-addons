#
# FamilySearch Sync - Copyright © 2026 Antonio Arias - GPL-3.0-or-later
#
"""
HTTP session with FamilySearch: urllib only, passed explicitly (no globals).

The bearer token is kept in the object and only sent to FamilySearch hosts.
It is never logged, printed or included in error messages.
"""
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Optional

from .errors import FsError, SessionExpired, PersonNotFound, PersonDeleted

API = 'https://api.familysearch.org'
FS_JSON = 'application/x-fs-v1+json'
ATOM_JSON = 'application/x-gedcomx-atom+json'
USER_AGENT = 'FamilySearchSync (Gramps addon)'
TRUSTED_HOST_SUFFIX = '.familysearch.org'
REDIRECT_CODES = (301, 302, 303, 307, 308)
MAX_REDIRECTS = 5


@dataclass
class Response:
  status: int
  url: str                       # URL asked
  final_url: str = ''            # URL that answered (after redirects)
  headers: dict = field(default_factory=dict)
  body: Optional[object] = None  # parsed JSON, or None (204, empty, not JSON)
  forwarded_id: Optional[str] = None   # X-Entity-Forwarded-Id: id after a merge


def _trusted(url):
  host = (urllib.parse.urlsplit(url).hostname or '').lower()
  return urllib.parse.urlsplit(url).scheme == 'https' and (
      host == TRUSTED_HOST_SUFFIX[1:] or host.endswith(TRUSTED_HOST_SUFFIX))


def _header(headers, name):
  """ a header whatever its case ('Location', 'location') """
  name = name.lower()
  for key, value in (headers or {}).items():
    if key.lower() == name:
      return value
  return None


def _person_id(url):
  """ the person id in a /persons/<id> URL, or None """
  path = urllib.parse.urlsplit(url).path
  if '/persons/' not in path:
    return None
  return path.split('/persons/', 1)[1].split('/', 1)[0] or None


class _NoRedirect(urllib.request.HTTPRedirectHandler):
  """ redirects are followed by Session itself, to check the host """

  def redirect_request(self, req, fp, code, msg, headers, newurl):
    return None


def _default_opener():
  return urllib.request.build_opener(_NoRedirect()).open


def _decode(raw):
  if not raw:
    return None
  try:
    return json.loads(raw.decode('utf-8'))
  except ValueError:
    return None


class Session:
  """
  A signed-in FamilySearch session.

  opener(request, timeout) -> response object with .status/.getcode(),
  .headers, .read(); it raises urllib.error.HTTPError for error statuses.
  It can be replaced in tests; sleep too.
  """

  def __init__(self, token, timeout=60, retries=3, opener=None, sleep=time.sleep,
               max_wait=120):
    if not token:
      raise ValueError('no FamilySearch token')
    self._token = token
    self.timeout = timeout
    self.retries = retries
    self.max_wait = max_wait
    self._open = opener or _default_opener()
    self._sleep = sleep

  def __repr__(self):
    return '<Session timeout=%s retries=%s>' % (self.timeout, self.retries)

  def url(self, path):
    return path if path.startswith('http') else API + path

  def get(self, path, accept=FS_JSON, allowed=(200, 204)):
    """
    GET path (or absolute URL) -> Response. Retries on 429 (honouring
    Retry-After), on 5xx and on network errors; follows redirects to
    FamilySearch hosts and reports X-Entity-Forwarded-Id. Statuses outside
    `allowed` (None = any) raise: 401 SessionExpired, 404 PersonNotFound, 410
    PersonDeleted, others FsError.
    """
    url = first_url = self.url(path)
    forwarded_id = None
    redirects = 0
    attempt = 0
    while True:
      if not _trusted(url):
        raise FsError('refusing to send the session to %s' %
                      urllib.parse.urlsplit(url).hostname, url=url)
      request = urllib.request.Request(url, headers={
          'Accept': accept,
          'Authorization': 'Bearer ' + self._token,
          'User-Agent': USER_AGENT,
      })
      try:
        response = self._open(request, timeout=self.timeout)
        status = getattr(response, 'status', None) or response.getcode()
        headers = dict(response.headers or {})
        raw = response.read()
      except urllib.error.HTTPError as error:
        status = error.code
        headers = dict(error.headers or {})
        raw = error.read() if hasattr(error, 'read') else b''
      except (urllib.error.URLError, OSError) as error:
        attempt += 1
        if attempt > self.retries:
          raise FsError('FamilySearch cannot be reached: %s' %
                        getattr(error, 'reason', error), url=first_url)
        self._sleep(min(2 ** attempt, self.max_wait))
        continue

      forwarded_id = _header(headers, 'X-Entity-Forwarded-Id') or forwarded_id
      location = _header(headers, 'Location')
      if status in REDIRECT_CODES and not location and forwarded_id:
        # a merged person without Location: ask for the person it was merged into
        old = _person_id(url)
        if old and old != forwarded_id:
          location = url.replace('/persons/%s' % old, '/persons/%s' % forwarded_id, 1)
      if status in REDIRECT_CODES and location:
        redirects += 1
        if redirects > MAX_REDIRECTS:
          raise FsError('too many redirects', status=status, url=first_url)
        url = urllib.parse.urljoin(url, location)
        continue
      if status == 429 or status >= 500:
        attempt += 1
        if attempt > self.retries:
          raise FsError('FamilySearch is busy (HTTP %d)' % status,
                        status=status, url=first_url)
        wait = _header(headers, 'Retry-After')
        try:
          wait = float(wait)
        except (TypeError, ValueError):
          wait = 2 ** attempt
        self._sleep(min(max(wait, 0), self.max_wait))
        continue
      if status == 401:
        raise SessionExpired('the FamilySearch session expired; sign in again',
                             status=status, url=first_url)
      result = Response(status=status, url=first_url, final_url=url,
                        headers=headers, body=_decode(raw),
                        forwarded_id=forwarded_id)
      if allowed is None or status in allowed:
        return result
      if status == 404:
        raise PersonNotFound('not found in FamilySearch', status=status, url=first_url)
      if status == 410:
        raise PersonDeleted('deleted in FamilySearch', status=status, url=first_url)
      if status in REDIRECT_CODES:
        # names only: values may hold cookies
        raise FsError('FamilySearch answered HTTP %d without saying where (headers: %s)'
                      % (status, ', '.join(sorted(headers)) or '-'), status=status,
                      url=first_url)
      raise FsError('FamilySearch answered HTTP %d' % status, status=status,
                    url=first_url)
