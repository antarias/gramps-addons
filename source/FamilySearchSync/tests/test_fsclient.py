"""Tests of the FamilySearch client (no network): python -m unittest discover tests"""
import io
import json
import random
import unittest
import urllib.error

from helpers import FIXTURES
from fssync.fsclient import (FsClient, CaptureSource, Session, Response,
                             SessionExpired, PersonNotFound, FsError, parse)
from fssync.model import FEMALE, MALE, CHRISTENING


class FakeResponse:

  def __init__(self, status, body=b'', headers=None):
    self.status = status
    self.headers = headers or {}
    self._body = body

  def read(self):
    return self._body

  def getcode(self):
    return self.status


class FakeOpener:
  """ answers in order; HTTP errors are raised like urllib does """

  def __init__(self, *answers):
    self.answers = list(answers)
    self.requests = []

  def __call__(self, request, timeout=None):
    self.requests.append(request)
    status, body, headers = self.answers.pop(0)
    if isinstance(status, Exception):
      raise status
    if status >= 300:
      raise urllib.error.HTTPError(request.full_url, status, 'x', headers or {},
                                   io.BytesIO(body))
    return FakeResponse(status, body, headers)


def session(*answers):
  opener = FakeOpener(*answers)
  waits = []
  return Session('secret-token', opener=opener, sleep=waits.append), opener, waits


class TestSession(unittest.TestCase):

  def test_ok_json(self):
    s, opener, _ = session((200, b'{"a": 1}', {}))
    r = s.get('/platform/tree/persons/AAAA-BBB')
    self.assertEqual(r.body, {'a': 1})
    self.assertEqual(opener.requests[0].get_header('Authorization'), 'Bearer secret-token')
    self.assertNotIn('secret-token', repr(s))

  def test_204_no_body(self):
    s, _, _ = session((204, b'', {}))
    self.assertIsNone(s.get('/x').body)

  def test_429_waits_retry_after(self):
    s, _, waits = session((429, b'', {'Retry-After': '7'}), (200, b'{}', {}))
    self.assertEqual(s.get('/x').status, 200)
    self.assertEqual(waits, [7.0])

  def test_5xx_retries_then_fails(self):
    s, _, waits = session(*[(503, b'', {})] * 4)
    with self.assertRaises(FsError):
      s.get('/x')
    self.assertEqual(len(waits), 3)

  def test_network_error_retried(self):
    s, _, _ = session((urllib.error.URLError('down'), None, None), (200, b'{}', {}))
    self.assertEqual(s.get('/x').status, 200)

  def test_401_session_expired(self):
    s, _, _ = session((401, b'', {}))
    with self.assertRaises(SessionExpired) as ctx:
      s.get('/x')
    self.assertNotIn('secret-token', str(ctx.exception))

  def test_404(self):
    s, _, _ = session((404, b'', {}))
    with self.assertRaises(PersonNotFound):
      s.get('/x')

  def test_merged_person_redirect(self):
    s, opener, _ = session(
        (301, b'', {'Location': '/platform/tree/persons/NEW1-ABC',
                    'X-Entity-Forwarded-Id': 'NEW1-ABC'}),
        (200, b'{"persons": []}', {}))
    r = s.get('/platform/tree/persons/OLD1-ABC')
    self.assertEqual(r.forwarded_id, 'NEW1-ABC')
    self.assertTrue(r.final_url.endswith('NEW1-ABC'))
    self.assertEqual(len(opener.requests), 2)

  def test_merged_person_lowercase_headers(self):
    s, opener, _ = session(
        (301, b'', {'location': 'https://api.familysearch.org/platform/tree/persons/NEW1-ABC',
                    'x-entity-forwarded-id': 'NEW1-ABC'}),
        (200, b'{"persons": []}', {}))
    r = s.get('/platform/tree/persons/OLD1-ABC')
    self.assertEqual((r.status, r.forwarded_id), (200, 'NEW1-ABC'))
    self.assertTrue(opener.requests[1].full_url.endswith('/persons/NEW1-ABC'))

  def test_merged_person_without_location(self):
    s, opener, _ = session(
        (301, b'', {'X-Entity-Forwarded-Id': 'NEW1-ABC'}),
        (200, b'{"persons": []}', {}))
    r = s.get('/platform/tree/persons/OLD1-ABC/parents')
    self.assertEqual((r.status, r.forwarded_id), (200, 'NEW1-ABC'))
    self.assertTrue(opener.requests[1].full_url.endswith('/persons/NEW1-ABC/parents'))

  def test_redirect_to_other_host_refused(self):
    s, opener, _ = session((302, b'', {'Location': 'https://evil.example.com/x'}))
    with self.assertRaises(FsError):
      s.get('/x')
    self.assertEqual(len(opener.requests), 1)

  def test_any_status_allowed_for_hints(self):
    s, _, _ = session((403, b'{"description": "blocked"}', {}))
    self.assertEqual(s.get('/x', allowed=None).status, 403)


class TestParseFixtures(unittest.TestCase):

  def setUp(self):
    self.client = FsClient(CaptureSource(FIXTURES))

  def test_person(self):
    v = self.client.person_view('KA00-001')
    self.assertEqual(v.gender, FEMALE)
    self.assertFalse(v.living)
    self.assertTrue(v.name.preferred)
    self.assertTrue(v.name.given and v.name.surname)
    self.assertEqual(v.year(CHRISTENING), 1815)

  def test_relatives_explicit(self):
    v = self.client.person_view('KA00-001')
    self.assertEqual(len(v.parent_families), 1)
    family = v.parent_families[0]
    self.assertEqual(family.father.gender, MALE)
    self.assertEqual(family.mother.gender, FEMALE)
    self.assertEqual(len(v.spouse_families), 1)
    self.assertEqual(len(v.spouse_families[0].children), 10)
    # relationships between other persons in the responses are ignored
    for f in v.parent_families:
      self.assertNotIn('KA00-001', (f.father.fsid, f.mother.fsid))

  def test_several_families_and_hints(self):
    v = self.client.person_view('KA00-038')
    self.assertEqual(len(v.parent_families), 3)
    self.assertEqual(len(v.spouse_families), 2)
    self.assertTrue(v.has_duplicates)
    self.assertEqual([d.fsid for d in v.duplicates], ['KA00-047'])
    self.assertIsNotNone(v.duplicates[0].name)
    self.assertIsNone(v.has_record_hints)     # 403 in the capture: unknown
    v = self.client.person_view('KA00-117')
    self.assertEqual(v.parent_families, [])
    self.assertFalse(v.has_duplicates)
    self.assertEqual(v.duplicates, [])

  def test_order_independent(self):
    """ the view does not depend on the order of the responses """
    source = CaptureSource(FIXTURES)
    for fsid in ('KA00-001', 'KA00-038', 'KA00-071', 'KA00-117'):
      person = source.get('person', fsid)
      relatives = [source.get(n, fsid) for n in ('parents', 'spouses', 'children')]
      expected = parse.build_view(fsid, person, relatives)
      rnd = random.Random(fsid)
      for _ in range(5):
        shuffled = []
        for r in relatives:
          body = json.loads(json.dumps(r.body)) if r.body else None
          if body:
            for key in ('persons', 'relationships', 'childAndParentsRelationships'):
              rnd.shuffle(body.get(key) or [])
          shuffled.append(Response(r.status, r.url, body=body))
        rnd.shuffle(shuffled)
        self.assertEqual(parse.build_view(fsid, person, shuffled), expected)

  def test_parents_from_person_response_alone(self):
    """ the parents endpoint only adds names; the links come from any response """
    source = CaptureSource(FIXTURES)
    view = parse.build_view('KA00-001', source.get('person', 'KA00-001'))
    self.assertEqual(view.parent_ids(),
                     self.client.person_view('KA00-001').parent_ids())


class TestParseUnits(unittest.TestCase):

  def test_fact_types(self):
    self.assertEqual(parse.fact_type('data:,Baptism'), 'http://gedcomx.org/Baptism')
    self.assertEqual(parse.fact_type('data:,MATRIMONIO'), 'http://gedcomx.org/Marriage')
    self.assertEqual(parse.fact_type('data:,Municipal%20Census'), 'data:,Municipal Census')

  def test_dates(self):
    d = parse.parse_date({'original': 'abt 1815', 'formal': 'A+1815'})
    self.assertEqual((d.year, d.approximate), (1815, True))
    self.assertEqual(parse.parse_date({'formal': '/+1820-05'}).year, 1820)
    self.assertEqual(parse.parse_date({'original': '3 de mayo de 1790'}).year, 1790)
    self.assertIsNone(parse.parse_date(None).year)

  def test_gender_swapped_parents(self):
    persons = [{'id': 'AAAA-001', 'gender': {'type': 'http://gedcomx.org/Female'}},
               {'id': 'AAAA-002', 'gender': {'type': 'http://gedcomx.org/Male'}},
               {'id': 'AAAA-003'}]
    caps = [{'id': 'CAP1', 'child': {'resourceId': 'AAAA-003'},
             'parent1': {'resourceId': 'AAAA-001'}, 'parent2': {'resourceId': 'AAAA-002'}}]
    view = parse.build_view('AAAA-003', Response(200, '', body={
        'persons': persons, 'childAndParentsRelationships': caps}))
    self.assertEqual(view.parent_families[0].father.fsid, 'AAAA-002')

  def test_forwarded_person(self):
    class Source:
      def get(self, name, fsid):
        if name == 'person':
          return Response(200, '', body={'persons': [{'id': 'NEW1-AAA'}]},
                          forwarded_id='NEW1-AAA')
        self.asked = fsid
        return Response(204, '')
    source = Source()
    view = FsClient(source).person_view('OLD1-AAA')
    self.assertEqual((view.id, view.forwarded_from), ('NEW1-AAA', 'OLD1-AAA'))
    self.assertEqual(source.asked, 'NEW1-AAA')


if __name__ == '__main__':
  unittest.main()
