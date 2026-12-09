#
# FamilySearch Sync - Copyright © 2026 Antonio Arias
# Sign-in flow from PersonFS, Copyright © 2022 Jean Michault
# License «GPL-3.0-or-later»
#
"""
Sign-in with the system browser (no GTK here).

The user signs in on familysearch.org (two-step verification included); the
redirect page "FamilySearch Authenticator" exchanges the authorization code
itself and shows a "User Info (JWT)" block whose "sessionId" is the bearer
token. The user pastes that block. If the page did not run and the user
pasted the redirect URL instead, its ?code= is exchanged here.

The token lives only in memory, in the Session; it is never saved or logged.
The signed-in session is shared by the tools and the gramplet through
SignIn.current, the only piece of state kept between runs.
"""
import json
import re
import threading
import urllib.error
import urllib.parse
import urllib.request

from .fsclient import Session, SessionExpired, FsError
from .fsclient.session import USER_AGENT

APP_KEY = 'a02j000000KTRjpAAH'
REDIRECT = 'https://misbach.github.io/fs-auth/index_raw.html'
IDENT = 'https://ident.familysearch.org/cis-web/oauth2/v3'


def authorization_url(username=None):
  url = (IDENT + '/authorization?response_type=code'
         '&scope=openid%20profile%20email%20qualifies_for_affiliate_account%20country'
         '&client_id=' + APP_KEY + '&redirect_uri=' + REDIRECT)
  if username:
    url += '&username=' + urllib.parse.quote(username)
  return url


def parse_pasted(text):
  """
  what the user pasted -> (token, code): one of them set, or (None, None).
  Accepts the JWT block (JSON with sessionId), text containing
  "sessionId": "…", the redirect URL with ?code=…, or a bare token.
  """
  text = (text or '').strip()
  if not text:
    return None, None
  try:
    data = json.loads(text)
    if isinstance(data, dict) and data.get('sessionId'):
      return data['sessionId'], None
  except ValueError:
    pass
  match = re.search(r'"sessionId"\s*:\s*"([^"]+)"', text)
  if match:
    return match.group(1), None
  match = re.search(r'[?&]code=([^&\s]+)', text)
  if match:
    return None, urllib.parse.unquote(match.group(1))
  if re.fullmatch(r'[A-Za-z0-9._\-]{20,}', text):
    return text, None
  return None, None


def exchange_code(code, opener=None, timeout=60):
  """ authorization code -> access token (FsError if refused) """
  data = urllib.parse.urlencode({'grant_type': 'authorization_code', 'client_id': APP_KEY,
                                 'code': code, 'redirect_uri': REDIRECT}).encode()
  request = urllib.request.Request(IDENT + '/token', data=data, headers={
      'Accept': 'application/json', 'User-Agent': USER_AGENT,
      'Content-Type': 'application/x-www-form-urlencoded'})
  try:
    response = (opener or urllib.request.urlopen)(request, timeout=timeout)
    body = json.loads(response.read().decode('utf-8') or '{}')
  except urllib.error.HTTPError as error:
    raise FsError('FamilySearch refused the sign-in code', status=error.code)
  except (urllib.error.URLError, OSError, ValueError) as error:
    raise FsError('FamilySearch cannot be reached: %s' % getattr(error, 'reason', error))
  token = body.get('access_token') if isinstance(body, dict) else None
  if not token:
    raise FsError('FamilySearch did not return a session')
  return token


def current_user(session):
  """ display name of the signed-in user; SessionExpired if the token is not valid """
  response = session.get('/platform/users/current')
  body = response.body if isinstance(response.body, dict) else {}
  users = body.get('users') or [{}]
  return users[0].get('displayName') or users[0].get('contactName') or ''


def sign_in(pasted, session_factory=Session, opener=None):
  """
  pasted text -> (Session, user name). Raises ValueError if nothing usable
  was pasted, SessionExpired if FamilySearch refuses the token, FsError if
  it cannot be reached. Blocking: run it in a worker thread.
  """
  token, code = parse_pasted(pasted)
  if code and not token:
    token = exchange_code(code, opener=opener)
  if not token:
    raise ValueError('nothing usable was pasted')
  session = session_factory(token)
  return session, current_user(session)


class SignIn:
  """ the signed-in session shared by the tools and the gramplet """
  _lock = threading.Lock()
  _session = None
  _user = ''

  @classmethod
  def current(cls):
    with cls._lock:
      return cls._session

  @classmethod
  def user(cls):
    with cls._lock:
      return cls._user

  @classmethod
  def set(cls, session, user=''):
    with cls._lock:
      cls._session, cls._user = session, user

  @classmethod
  def forget(cls):
    """ after SessionExpired, or when the user signs out """
    cls.set(None, '')


__all__ = ['APP_KEY', 'REDIRECT', 'authorization_url', 'parse_pasted', 'exchange_code',
           'current_user', 'sign_in', 'SignIn', 'SessionExpired']
