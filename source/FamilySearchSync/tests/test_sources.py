"""
FamilySearch sources: parsing (pure) and copying them to Gramps as citations.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fssync.fsclient import parse
from fssync.fsclient.session import Response
from gramps_helpers import GrampsDbCase, HAVE_GRAMPS

if HAVE_GRAMPS:
  from gramps.gen.db import DbTxn
  from gramps.gen.lib import EventType, Person
  from fssync.gramps_adapter import read_person
  from fssync.gramps_adapter import sources as gramps_sources
  from fssync.services import sources

RECORD = {
    'id': 'SRC-1', 'resourceType': 'FSREADONLY',
    'about': 'https://familysearch.org/ark:/61903/1:1:TEST-001',
    'titles': [{'value': 'Persona Uno in entry for Persona Dos, "Country, Baptisms, 1500-1900"'}],
    'citations': [{'value': '"País, bautismos, 1500-1900", database, FamilySearch '
                            '(https://familysearch.org/ark:/61903/1:1:TEST-001), Persona Uno.'}],
    'coverage': [{'spatial': {'original': 'Villa Uno, Provincia, País'},
                  'temporal': {'formal': '+1820-03-21', 'original': '+1820-03-21'}}],
    'identifiers': {'http://gedcomx.org/Collection':
                    ['https://www.familysearch.org/platform/records/collections/1500692']},
}
USER = {'id': 'SRC-2', 'resourceType': 'DEFAULT', 'titles': [{'value': 'Parish book'}],
        'notes': [{'text': 'Folio 12'}]}


def sources_response():
  return Response(200, 'test', body={
      'persons': [{'id': 'KA00-001', 'sources': [
          {'descriptionId': 'SRC-2', 'tags': []},
          {'descriptionId': 'SRC-1', 'tags': [{'resource': 'http://gedcomx.org/Birth'},
                                              {'resource': 'http://gedcomx.org/Name'}]}]}],
      'sourceDescriptions': [RECORD, USER, {'id': 'SRC-3', 'titles': [{'value': 'Loose'}]}]})


class TestParseSources(unittest.TestCase):

  def test_parse(self):
    sources = parse.sources_from(sources_response())
    self.assertEqual([s.id for s in sources], ['SRC-2', 'SRC-1', 'SRC-3'])
    record = sources[1]
    self.assertEqual(record.collection, '1500692')
    self.assertEqual(record.collection_title, 'País, bautismos, 1500-1900')
    self.assertEqual(record.date.year, 1820)
    self.assertEqual(record.place, 'Villa Uno, Provincia, País')
    self.assertEqual(record.tags, ['http://gedcomx.org/Birth', 'http://gedcomx.org/Name'])
    self.assertTrue(record.url.startswith('https://familysearch.org/ark:'))
    user = sources[0]
    self.assertEqual((user.collection_title, user.notes), ('', 'Folio 12'))

  def test_record_hints(self):
    response = Response(200, 'test', body={'data': {'matches': [
        {'recordUrl': 'https://familysearch.org/ark:/61903/1:1:TEST-002', 'confidence': 5,
         'collectionTitle': 'Country, Church Records', 'personName': 'Not kept'},
        {'recordUrl': 'https://familysearch.org/ark:/61903/1:1:TEST-002', 'confidence': 5},
        {'confidence': 3}]}})
    hints = parse.record_hint_list(response)
    self.assertEqual([(h.collection_title, h.confidence) for h in hints],
                     [('Country, Church Records', 5)])
    self.assertEqual(parse.record_hint_list(Response(403, 'test')), [])

  def test_nothing(self):
    self.assertEqual(parse.sources_from(Response(204, 'test')), [])
    self.assertEqual(parse.sources_from(None), [])


class TestGrampsSources(GrampsDbCase):

  def setUp(self):
    super().setUp()
    with DbTxn('setup', self.db) as txn:
      self.person = self.add_person(txn, 'Ana', ['Ruiz'], Person.FEMALE, 'KA00-001',
                                    events=[(EventType.BIRTH, 1820, None)])
      self.other = self.add_person(txn, 'Juan', ['Ruiz'], Person.MALE, 'KA00-002')

  def test_add_and_reuse(self):
    fs_sources = parse.sources_from(sources_response())
    person = self.db.get_person_from_handle(self.person.get_handle())
    rows = sources.source_rows(self.db, person, fs_sources)
    self.assertEqual([r.in_gramps for r in rows], [False, False, False])
    view = read_person(self.db, person)
    record = rows[1]
    action = sources.actions_for(record)[0]
    with DbTxn('copy', self.db) as txn:
      self.assertTrue(sources.apply(self.db, view, action, txn))
    person = self.db.get_person_from_handle(self.person.get_handle())
    self.assertEqual(len(person.get_citation_list()), 1)
    citation = self.db.get_citation_from_handle(person.get_citation_list()[0])
    self.assertEqual(citation.get_page(), record.source.title)
    self.assertEqual(citation.get_date_object().get_year(), 1820)
    birth = self.db.get_event_from_handle(person.get_birth_ref().ref)
    self.assertEqual(birth.get_citation_list(), [citation.get_handle()])   # tagged Birth
    source = self.db.get_source_from_handle(citation.get_reference_handle())
    self.assertEqual(source.get_gramps_id(), 'FS_coll_1500692')
    self.assertEqual(source.get_title(), 'País, bautismos, 1500-1900')
    self.assertEqual(self.db.get_number_of_repositories(), 1)
    note = self.db.get_note_from_handle(citation.get_note_list()[0])
    self.assertTrue(note.get().startswith(record.source.title))
    # now cited; again changes nothing
    rows = sources.source_rows(self.db, person, fs_sources)
    self.assertEqual([r.in_gramps for r in rows], [False, True, False])
    self.assertEqual(sources.actions_for(rows[1]), [])
    with DbTxn('again', self.db) as txn:
      self.assertFalse(sources.apply(self.db, view, action, txn))
    # another person with the same FamilySearch source: the citation is reused
    with DbTxn('other', self.db) as txn:
      self.assertTrue(gramps_sources.add_source(self.db, self.other.get_handle(),
                                                record.source, txn=txn))
    self.assertEqual(self.db.get_number_of_citations(), 1)
    # a second source of the same collection uses the same Gramps source
    second = parse.parse_source(dict(RECORD, id='SRC-9'))
    with DbTxn('second', self.db) as txn:
      gramps_sources.add_source(self.db, self.other.get_handle(), second, txn=txn)
    self.assertEqual(self.db.get_number_of_sources(), 1)
    self.assertEqual(self.db.get_number_of_citations(), 2)
    # a user source without a collection: its own Gramps source, by title
    with DbTxn('user', self.db) as txn:
      gramps_sources.add_source(self.db, self.other.get_handle(), fs_sources[0], txn=txn)
    self.assertEqual(self.db.get_number_of_sources(), 2)


if __name__ == '__main__':
  unittest.main()
