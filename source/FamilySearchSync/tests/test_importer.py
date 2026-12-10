"""Tests of the Import Ancestors service (Gramps needed; FamilySearch from the fixtures)."""
import unittest

from gramps_helpers import GrampsDbCase, HAVE_GRAMPS
from helpers import FIXTURES
from fssync import model
from fssync.model import Date, Fact, Name, PersonView, FEMALE, MALE

if HAVE_GRAMPS:
  from gramps.gen.db import DbTxn
  from gramps.gen.lib import EventType, Person
  from fssync.fsclient import CaptureSource, FsClient
  from fssync.gramps_adapter import get_fsid
  from fssync.services import Cache
  from fssync.services.importer import ImportService
  from fssync.services.relatives import CONNECT, CREATE, LINK_ONLY


def made(fsid, given, surname, gender, year):
  return PersonView(id=fsid, gender=gender, names=[Name(given=given, surnames=[surname])],
                    facts=[Fact(type=model.BIRTH, date=Date.from_formal('+%d' % year),
                                place='Villa Ejemplo', id='F-' + fsid)])


class FakeCache:
  """ the fixtures, plus the persons that were not captured """

  def __init__(self, extra):
    self.inner = Cache(FsClient(CaptureSource(FIXTURES)))
    self.extra = extra

  def person_view(self, fsid, hints=True):
    if fsid in self.extra:
      return self.extra[fsid]
    return self.inner.person_view(fsid, hints)


class TestImport(GrampsDbCase):

  def service(self, extra=None):
    return ImportService(self.db, FakeCache(extra or {}))

  def generation(self, service, handle):
    current = service.start(handle)
    generation = service.build(current, service.fetch(current))
    service.download(generation)
    return generation

  def test_gramps_parents_linked_only_when_certain(self):
    # KA00-001: FamilySearch father KA00-024 (d. 1837), mother KA00-025 (b. 1768)
    with DbTxn('setup', self.db) as txn:
      me = self.add_person(txn, 'Loba', ['Bate', 'Lodi'], Person.FEMALE, 'KA00-001',
                           [(EventType(EventType.BAPTISM), 1815, None)])
      father = self.add_person(txn, 'Bale', ['Bate', 'Loga'], Person.MALE)
      mother = self.add_person(txn, 'Bami Loca', ['Lodi', 'Lofo'], Person.FEMALE, None,
                               [(EventType(EventType.BIRTH), 1768, None)])
      self.add_family(txn, father, mother, [me])
    service = self.service()
    generation = self.generation(service, me.get_handle())
    by_role = {p.action.role: p for p in generation.proposals}
    self.assertEqual(by_role['father'].action.kind, LINK_ONLY)
    self.assertFalse(by_role['father'].ticked)          # no dates to compare
    self.assertIn('no dates to compare', by_role['father'].why)
    self.assertTrue(by_role['mother'].ticked)           # name, year and family agree
    following = service.accept(generation, [p for p in generation.proposals if p.ticked])
    self.assertEqual(dict(following).get(mother.get_handle()), 'KA00-025')
    self.assertIsNone(get_fsid(self.db.get_person_from_handle(father.get_handle())))
    self.assertEqual(len(service.report.rejected), 1)

  def test_create_and_connect(self):
    # KA00-071 (b. 1742): FamilySearch parents KA00-097 Tesu Raba (1715), KA00-098 Tete Telo
    with DbTxn('setup', self.db) as txn:
      me = self.add_person(txn, 'Teba', ['Rale', 'Telo'], Person.FEMALE, 'KA00-071',
                           [(EventType(EventType.BIRTH), 1742, None)])
      # a namesake of the father, without dates: must not be linked
      namesake = self.add_person(txn, 'Tesu', ['Raba'], Person.MALE)
      # the mother is already in Gramps and linked
      mother = self.add_person(txn, 'Tete', ['Telo'], Person.FEMALE, 'KA00-098')
    service = self.service({'KA00-097': made('KA00-097', 'Tesu', 'Raba', MALE, 1715)})
    generation = self.generation(service, me.get_handle())
    by_role = {p.action.role: p for p in generation.proposals}
    self.assertEqual(by_role['father'].action.kind, CREATE)
    self.assertIn('possible in Gramps', by_role['father'].notes)
    self.assertEqual(by_role['mother'].action.kind, CONNECT)
    people = self.db.get_number_of_people()
    service.accept(generation, generation.proposals)
    self.assertEqual(self.db.get_number_of_people(), people + 1)
    self.assertIsNone(get_fsid(self.db.get_person_from_handle(namesake.get_handle())))
    person = self.db.get_person_from_handle(me.get_handle())
    family = self.db.get_family_from_handle(person.get_main_parents_family_handle())
    self.assertEqual(family.get_mother_handle(), mother.get_handle())
    self.assertEqual(get_fsid(self.db.get_person_from_handle(family.get_father_handle())),
                     'KA00-097')
    self.assertEqual(len(service.report.created), 1)
    self.assertEqual(len(service.report.connected), 1)

  def test_several_parent_sets(self):
    # KA00-038 has three parent sets in FamilySearch and no parents in Gramps
    with DbTxn('setup', self.db) as txn:
      me = self.add_person(txn, 'Mive Rara', ['Miba', 'Midi'], Person.FEMALE, 'KA00-038')
    service = self.service()
    generation = self.generation(service, me.get_handle())
    self.assertEqual(generation.proposals, [])
    self.assertEqual(len(service.report.several_sets), 1)


if __name__ == '__main__':
  unittest.main()
