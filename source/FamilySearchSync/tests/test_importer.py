"""Tests of the Import Ancestors service (Gramps needed; FamilySearch from the fixtures)."""
import unittest

from gramps_helpers import GrampsDbCase, HAVE_GRAMPS
from helpers import FIXTURES
from fssync import model
from fssync.model import Date, Fact, Name, PersonView, Relative, SpouseFamily, FEMALE, MALE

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

  def service(self, extra=None, create=True):
    return ImportService(self.db, FakeCache(extra or {}), create=create)

  def generation(self, service, handle, down=False):
    current = service.start(handle)
    build = service.build_down if down else service.build
    generation = build(current, service.fetch(current))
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

  def test_only_link(self):
    # create unticked: the father (not in Gramps) is only reported
    with DbTxn('setup', self.db) as txn:
      me = self.add_person(txn, 'Teba', ['Rale', 'Telo'], Person.FEMALE, 'KA00-071',
                           [(EventType(EventType.BIRTH), 1742, None)])
      self.add_person(txn, 'Tete', ['Telo'], Person.FEMALE, 'KA00-098')
    service = self.service(create=False)
    generation = self.generation(service, me.get_handle())
    self.assertEqual([p.action.kind for p in generation.proposals], [CONNECT])
    self.assertEqual(len(service.report.not_created), 1)
    self.assertIn('KA00-097', service.report.not_created[0])

  def descendants_setup(self):
    # KA00-001 in FamilySearch: husband KA00-004 and ten children (KA00-002 the first);
    # born 1805 here (the fixture's christening, 1815, is too late for a mother of 1825)
    with DbTxn('setup', self.db) as txn:
      me = self.add_person(txn, 'Loba', ['Bate', 'Lodi'], Person.FEMALE, 'KA00-001',
                           [(EventType(EventType.BIRTH), 1805, None)])
      husband = self.add_person(txn, 'Lomi', ['Lono'], Person.MALE, 'KA00-004')
      linked = self.add_person(txn, 'Bami', ['Bara', 'Bate'], Person.FEMALE, 'KA00-002')
      # KA00-007 Badi Bafo, b. 1827, in Gramps without a link
      badi = self.add_person(txn, 'Badi Bafo', ['Bara', 'Bate'], Person.MALE, None,
                             [(EventType(EventType.BIRTH), 1827, None)])
      self.add_family(txn, husband, me, [linked, badi])
    return me, husband, linked, badi

  def test_descendants(self):
    me, _husband, linked, badi = self.descendants_setup()
    service = self.service(create=False)
    generation = self.generation(service, me.get_handle(), down=True)
    self.assertEqual(generation.next, [(linked.get_handle(), 'KA00-002')])
    self.assertEqual([(p.action.kind, p.action.fs.fsid) for p in generation.proposals],
                     [(LINK_ONLY, 'KA00-007')])
    self.assertTrue(generation.proposals[0].ticked)
    self.assertEqual(len(service.report.not_created), 8)
    following = service.accept(generation, generation.proposals)
    self.assertIn((badi.get_handle(), 'KA00-007'), following)
    self.assertEqual(get_fsid(self.db.get_person_from_handle(badi.get_handle())), 'KA00-007')

  def test_descendants_created_in_the_couple(self):
    me, husband, _linked, _badi = self.descendants_setup()
    service = self.service({'KA00-005': made('KA00-005', 'Bano Bave', 'Bara Bate', FEMALE,
                                             1826)})
    service.stop = {me.get_handle()}
    generation = self.generation(service, me.get_handle(), down=True)
    new = [p for p in generation.proposals if p.action.fs.fsid == 'KA00-005'][0]
    self.assertEqual(new.action.kind, CREATE)
    service.accept(generation, [new])
    child = self.db.get_person_from_handle(new.action.result)
    family = self.db.get_family_from_handle(child.get_main_parents_family_handle())
    self.assertEqual(family.get_father_handle(), husband.get_handle())
    self.assertEqual(len(service.report.created), 1)

  def test_couple_children_once(self):
    # both parents walked down in the same generation: each child is proposed once
    me, husband, _linked, _badi = self.descendants_setup()
    wife = FsClient(CaptureSource(FIXTURES)).person_view('KA00-001', hints=False)
    couple = wife.spouse_families[0]
    husband_view = PersonView(id='KA00-004', gender=MALE, names=[Name(given='Lomi',
                                                                        surnames=['Lono'])],
                              spouse_families=[SpouseFamily(
                                  spouse=Relative(fsid='KA00-001', name=wife.names[0],
                                                  gender=FEMALE),
                                  children=couple.children, id=couple.id)])
    service = self.service({'KA00-004': husband_view})
    service.start(me.get_handle())
    current = [(me.get_handle(), 'KA00-001'), (husband.get_handle(), 'KA00-004')]
    generation = service.build_down(current, service.fetch(current))
    fsids = [p.action.fs.fsid for p in generation.proposals]
    self.assertEqual(len(fsids), len(set(fsids)))
    self.assertFalse([p for p in generation.proposals if p.what == 'Add (already linked)'])

  def test_living(self):
    me, _husband, _linked, _badi = self.descendants_setup()
    alive = made('KA00-005', 'Bano Bave', 'Bara Bate', FEMALE, 1826)
    alive.living = True
    service = self.service({'KA00-005': alive})
    generation = self.generation(service, me.get_handle(), down=True)
    self.assertNotIn('KA00-005', [p.action.fs.fsid for p in generation.proposals])
    self.assertEqual(len(service.report.living), 1)
    service = ImportService(self.db, FakeCache({'KA00-005': alive}), skip_living=False)
    generation = self.generation(service, me.get_handle(), down=True)
    kept = [p for p in generation.proposals if p.action.fs.fsid == 'KA00-005'][0]
    self.assertTrue(kept.ticked)
    self.assertIn('living', kept.notes)

  def test_stop(self):
    me, _husband, linked, _badi = self.descendants_setup()
    service = self.service(create=False)
    service.stop = {linked.get_handle()}
    generation = self.generation(service, me.get_handle(), down=True)
    self.assertEqual(generation.next, [])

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
