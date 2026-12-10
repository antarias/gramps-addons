"""Tests of the FamilySearch search and of the candidates (no Gramps, no network)."""
import unittest
import urllib.parse

import helpers  # noqa: F401
from fssync import model
from fssync.compare.candidates import query_for, rank
from fssync.fsclient import Response, SearchQuery, parse_search, search
from fssync.model import (Date, Fact, Name, ParentFamily, PersonView, Relative, SpouseFamily,
                          FEMALE, MALE)

MALE_URI = 'http://gedcomx.org/Male'
FEMALE_URI = 'http://gedcomx.org/Female'


def person(fsid, given, surname, gender, birth=None, death=None, facts=True):
  data = {'id': fsid, 'gender': {'type': gender},
          'names': [{'preferred': True, 'nameForms': [{
              'fullText': '%s %s' % (given, surname),
              'parts': [{'type': 'http://gedcomx.org/Given', 'value': given},
                        {'type': 'http://gedcomx.org/Surname', 'value': surname}]}]}],
          'display': {'name': '%s %s' % (given, surname), 'birthDate': birth or '',
                      'birthPlace': 'Villa Ejemplo' if birth else '', 'deathDate': death or ''}}
  if facts and birth:
    data['facts'] = [{'type': 'http://gedcomx.org/Birth', 'date': {'original': birth}}]
  return data


def body():
  return {'results': 2, 'entries': [
      {'id': 'KA00-002', 'score': 3.1, 'content': {'gedcomx': {
          'persons': [person('KA00-002', 'Juana', 'Pérez', FEMALE_URI, '1900', facts=False)],
          'relationships': []}}},
      {'id': 'KA00-001', 'score': 2.5, 'content': {'gedcomx': {
          'persons': [person('KA00-001', 'Juan', 'Pérez Gómez', MALE_URI, '3 May 1850', '1910'),
                      person('KA00-010', 'Pedro', 'Pérez', MALE_URI, '1820'),
                      person('KA00-011', 'María', 'Gómez', FEMALE_URI),
                      person('KA00-020', 'Ana', 'Ruiz', FEMALE_URI)],
          'relationships': [
              {'id': 'R1', 'type': 'http://gedcomx.org/ParentChild',
               'person1': {'resourceId': 'KA00-010'}, 'person2': {'resourceId': 'KA00-001'}},
              {'id': 'R2', 'type': 'http://gedcomx.org/ParentChild',
               'person1': {'resourceId': 'KA00-011'}, 'person2': {'resourceId': 'KA00-001'}},
              {'id': 'R3', 'type': 'http://gedcomx.org/Couple',
               'person1': {'resourceId': 'KA00-001'}, 'person2': {'resourceId': 'KA00-020'}}]}}},
  ]}


def gramps_view():
  return PersonView(
      handle='h1', gramps_id='I0001', gender=MALE,
      names=[Name(given='Juan', surnames=['Pérez', 'Gómez'], preferred=True)],
      facts=[Fact(type=model.BIRTH, date=Date.from_formal('+1850-05-03'), place='Villa Ejemplo'),
             Fact(type=model.DEATH, date=Date.from_formal('+1910'))],
      parent_families=[ParentFamily(
          father=Relative(name=Name(given='Pedro', surnames=['Pérez'])),
          mother=Relative(name=Name(given='María', surnames=['Gómez'])))],
      spouse_families=[SpouseFamily(spouse=Relative(name=Name(given='Ana', surnames=['Ruiz'])))])


class FakeSession:

  def __init__(self, response):
    self.response = response
    self.calls = []

  def get(self, path, accept=None, allowed=None):
    self.calls.append((path, accept, allowed))
    return self.response


class TestSearch(unittest.TestCase):

  def test_path_has_the_query_parameters(self):
    path = SearchQuery(given='Juan José', surname='Pérez', sex=MALE, birth_year=1850,
                       father_given='Pedro').path(count=5)
    base, _sep, query = path.partition('?')
    self.assertEqual(base, '/platform/tree/search')
    params = dict(urllib.parse.parse_qsl(query))
    self.assertEqual(params['q.givenName'], 'Juan José')
    self.assertEqual(params['q.birthLikeDate'], '1850')
    self.assertEqual(params['q.fatherGivenName'], 'Pedro')
    self.assertEqual(params['q.sex'], 'Male')
    self.assertEqual(params['count'], '5')
    self.assertNotIn('q.deathLikeDate', params)
    self.assertNotIn('+', query)
    self.assertTrue(SearchQuery().is_empty())
    self.assertFalse(SearchQuery(surname='X').is_empty())

  def test_parse_hits_with_relatives_and_display_only_persons(self):
    hits = parse_search(body())
    self.assertEqual([h.fsid for h in hits], ['KA00-002', 'KA00-001'])
    juana, juan = hits
    self.assertEqual(juana.person.summary().birth_year, 1900)   # from 'display'
    self.assertEqual(juan.birth, '3 May 1850, Villa Ejemplo')
    self.assertEqual(juan.score, 2.5)
    self.assertEqual([p.fsid for p in juan.parents], ['KA00-010', 'KA00-011'])
    self.assertEqual([s.fsid for s in juan.spouses], ['KA00-020'])
    self.assertEqual(juan.parents[0].birth_year, 1820)
    self.assertEqual(parse_search(None), [])
    self.assertEqual(parse_search({'entries': [{'score': 1}]}), [])

  def test_search_204_is_no_results(self):
    session = FakeSession(Response(204, 'u'))
    self.assertEqual(search(session, SearchQuery(surname='X')), [])
    self.assertIn('q.surname=X', session.calls[0][0])
    self.assertEqual(session.calls[0][2], (200, 204))
    self.assertEqual(len(search(FakeSession(Response(200, 'u', body=body())),
                                SearchQuery(surname='X'))), 2)


class TestCandidates(unittest.TestCase):

  def test_query_for_a_gramps_person(self):
    query = query_for(gramps_view())
    self.assertEqual((query.given, query.surname, query.sex), ('Juan', 'Pérez Gómez', MALE))
    self.assertEqual((query.birth_year, query.birth_place, query.death_year), (1850, 'Villa Ejemplo', 1910))
    self.assertEqual((query.father_given, query.mother_surname), ('Pedro', 'Gómez'))
    self.assertEqual((query.spouse_given, query.spouse_surname), ('Ana', 'Ruiz'))
    self.assertEqual(query_for(PersonView()).given, '')

  def test_rank_puts_the_best_match_first_and_flags_linked(self):
    linked = {'KA00-001': ('h2', 'I0002'), 'KA00-002': ('h1', 'I0001')}
    candidates = rank(gramps_view(), parse_search(body()), linked, own_handle='h1')
    self.assertEqual([c.fsid for c in candidates], ['KA00-001', 'KA00-002'])
    self.assertGreaterEqual(candidates[0].match.score, 80)
    self.assertIn('sex', candidates[1].match.conflicts)
    self.assertEqual(candidates[0].linked_to, 'I0002')
    self.assertIsNone(candidates[1].linked_to)          # linked to this same person


if __name__ == '__main__':
  unittest.main()
