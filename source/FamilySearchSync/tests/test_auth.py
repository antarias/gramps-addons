"""Tests of the sign-in helpers (no network)."""
import io
import json
import unittest
import urllib.error

import helpers  # noqa: F401
from fssync import auth
from fssync.fsclient import FsError, Response, SessionExpired


class TestParsePasted(unittest.TestCase):

  def test_jwt_block(self):
    block = json.dumps({'sessionId': 'abc.DEF-123_xyz', 'name': 'x'}, indent=2)
    self.assertEqual(auth.parse_pasted(block), ('abc.DEF-123_xyz', None))

  def test_partial_block(self):
    self.assertEqual(auth.parse_pasted('... "sessionId": "tok-1234" ...'), ('tok-1234', None))

  def test_redirect_url(self):
    url = 'https://misbach.github.io/fs-auth/index_raw.html?code=a%2Fb&state=1'
    self.assertEqual(auth.parse_pasted(url), (None, 'a/b'))

  def test_bare_token_and_rubbish(self):
    self.assertEqual(auth.parse_pasted('  ' + 'x' * 30 + '\n'), ('x' * 30, None))
    self.assertEqual(auth.parse_pasted('hello'), (None, None))
    self.assertEqual(auth.parse_pasted(''), (None, None))

  def test_url(self):
    url = auth.authorization_url('ana maría')
    self.assertIn('client_id=' + auth.APP_KEY, url)
    self.assertTrue(url.endswith('username=ana%20mar%C3%ADa'))


class FakeHttp:
  def __init__(self, body=None, error=None):
    self.body, self.error, self.requests = body, error, []

  def __call__(self, request, timeout=None):
    self.requests.append(request)
    if self.error:
      raise self.error
    return io.BytesIO(json.dumps(self.body).encode())


class TestExchange(unittest.TestCase):

  def test_ok(self):
    http = FakeHttp({'access_token': 'TOKEN-1'})
    self.assertEqual(auth.exchange_code('c0de', opener=http), 'TOKEN-1')
    self.assertIn(b'code=c0de', http.requests[0].data)

  def test_refused(self):
    error = urllib.error.HTTPError('u', 400, 'bad', {}, io.BytesIO(b''))
    with self.assertRaises(FsError):
      auth.exchange_code('c0de', opener=FakeHttp(error=error))


class FakeSession:
  def __init__(self, token, status=200):
    self.token = token

  def get(self, path):
    if self.token == 'bad-token-xxxxxxxxxxxxxxx':
      raise SessionExpired('expired')
    return Response(200, path, body={'users': [{'displayName': 'Ana'}]})


class TestSignIn(unittest.TestCase):

  def tearDown(self):
    auth.SignIn.forget()

  def test_sign_in(self):
    session, user = auth.sign_in('{"sessionId": "good-token"}', session_factory=FakeSession)
    self.assertEqual((session.token, user), ('good-token', 'Ana'))

  def test_refused_token(self):
    with self.assertRaises(SessionExpired):
      auth.sign_in('bad-token-xxxxxxxxxxxxxxx', session_factory=FakeSession)

  def test_nothing_pasted(self):
    with self.assertRaises(ValueError):
      auth.sign_in('hello', session_factory=FakeSession)

  def test_shared_session(self):
    self.assertIsNone(auth.SignIn.current())
    auth.SignIn.set('S', 'Ana')
    self.assertEqual((auth.SignIn.current(), auth.SignIn.user()), ('S', 'Ana'))
    auth.SignIn.forget()
    self.assertIsNone(auth.SignIn.current())


if __name__ == '__main__':
  unittest.main()
