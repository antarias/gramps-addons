"""Tests of the Compare and Auto-link services on a temporary database and the fixtures."""
import unittest

from gramps_helpers import GrampsDbCase, HAVE_GRAMPS
from helpers import FIXTURES

if HAVE_GRAMPS:
  from gramps.gen.db import DbTxn
  from gramps.gen.lib import EventType, Person
  from fssync.fsclient import FsClient, CaptureSource
  from fssync.gramps_adapter import get_fsid, writer
  from fssync.gramps_adapter.status import StatusStore
  from fssync.services import AutoLinkService, Cache, CompareService
  from fssync.services.compare import summary


class ServiceCase(GrampsDbCase):

  def setUp(self):
    super().setUp()
    self.client = FsClient(CaptureSource(FIXTURES))
    # KA00-001 in the fixtures: Loba "Bate Lodi", christened 1815, parents
    # Bale "Bate Loga" (d. 1837) and Bami Loca "Lodi Lofo" (1768-1837),
    # husband KA00-004 with 10 children (KA00-002 among them)
    with DbTxn('setup', self.db) as txn:
      self.me = self.add_person(txn, 'Loba', ['Bate', 'Lodi'], Person.FEMALE, 'KA00-001',
                                [(EventType(EventType.BAPTISM), 1815, None)])
      self.father = self.add_person(txn, 'Bale', ['Bate', 'Loga'], Person.MALE)
      self.mother = self.add_person(txn, 'Bami Loca', ['Lodi', 'Lofo'], Person.FEMALE, None,
                                    [(EventType(EventType.BIRTH), 1768, None)])
      self.husband = self.add_person(txn, 'Lomi', ['Lono'], Person.MALE, 'KA00-004')
      self.child = self.add_person(txn, 'Child', ['Lono'], Person.MALE, 'KA00-002')
      self.stranger = self.add_person(txn, 'Nobody', ['Else'], Person.MALE, 'ZZZZ-999')
      self.add_family(txn, self.father, self.mother, [self.me])
      self.add_family(txn, self.husband, self.me, [self.child])


class TestCompareService(ServiceCase):

  def test_run(self):
    service = CompareService(self.db, Cache(self.client), now=2000000000)
    items = service.plan(list(self.db.iter_person_handles()))
    self.assertEqual({i.fsid for i in items}, {'KA00-001', 'KA00-004', 'KA00-002', 'ZZZZ-999'})
    outcomes = {o.item.fsid: o for o in service.run(items)}
    me = outcomes['KA00-001']
    self.assertIsNone(me.error)
    self.assertIn('FS_Same', me.tags)
    self.assertTrue(me.changed)
    self.assertIsNotNone(outcomes['ZZZZ-999'].error)
    status = StatusStore(self.db).get(self.me.get_handle())
    self.assertEqual((status.fsid, status.compared, status.matched), ('KA00-001', 2000000000,
                                                                      2000000000))
    self.assertIn('Not compared (', summary(outcomes.values()))
    # a second run changes nothing
    again = CompareService(self.db, Cache(self.client), now=2000000100)
    self.assertFalse(any(o.changed for o in again.run(again.plan([self.me.get_handle()]))))

  def test_plan_skips_recent(self):
    service = CompareService(self.db, Cache(self.client), now=2000000000)
    service.run(service.plan([self.me.get_handle()]))
    later = CompareService(self.db, Cache(self.client), now=2000000000 + 3600)
    self.assertEqual(later.plan([self.me.get_handle()], days=2, force=False), [])
    self.assertEqual(len(later.plan([self.me.get_handle()], days=2, force=True)), 1)

  def test_wrong_link_tagged(self):
    writer.link_person(self.db, self.husband.get_handle(), 'KA00-999')
    service = CompareService(self.db, Cache(self.client))
    outcome = service.run(service.plan([self.me.get_handle()]))[0]
    self.assertIn('FS_Family', outcome.tags)
    self.assertNotIn('FS_Same', outcome.tags)


class TestAutoLinkService(ServiceCase):

  def test_proposals_and_accept(self):
    service = AutoLinkService(self.db, Cache(self.client))
    current = service.start(self.me.get_handle())
    generation = service.build(current, service.fetch(current))
    proposals = {p.role: p for p in generation.proposals}
    self.assertEqual(proposals['Father'].fsid, 'KA00-024')
    self.assertEqual(proposals['Mother'].fsid, 'KA00-025')
    self.assertEqual(proposals['Mother'].level, 'high')
    accepted = [p for p in generation.proposals if service.preselected(p)]
    following = service.accept(generation, accepted)
    linked = {h: f for h, f in following}
    self.assertEqual(linked.get(self.mother.get_handle()), 'KA00-025')
    self.assertEqual(get_fsid(self.db.get_person_from_handle(self.mother.get_handle())),
                     'KA00-025')
    self.assertEqual(service.report.linked, len(accepted))
    # the parents were not captured: the next generation reports it, no crash
    generation = service.build(following, service.fetch(following))
    self.assertEqual(generation.proposals, [])
    self.assertTrue(service.report.errors)

  def test_start_not_linked(self):
    with self.assertRaises(ValueError):
      AutoLinkService(self.db, Cache(self.client)).start(self.father.get_handle())


if __name__ == '__main__':
  unittest.main()
