"""Tests of the Gramps reader on a temporary Gramps database (skipped without Gramps)."""
import unittest

from gramps_helpers import GrampsDbCase, HAVE_GRAMPS

if HAVE_GRAMPS:
  from gramps.gen.db import DbTxn
  from gramps.gen.lib import EventType, Person
  from fssync.gramps_adapter import read_person, get_fsid
  from fssync.gramps_adapter.fact_types import to_gedcomx, to_gramps
  from fssync import model


class TestReader(GrampsDbCase):

  def test_person_with_relatives(self):
    with DbTxn('test', self.db) as txn:
      me = self.add_person(txn, 'Felisa', ['Gómez', 'de Torres'], Person.FEMALE, 'AAAA-001',
                           [(EventType(EventType.BIRTH), 1815, None),
                            (EventType(EventType.RESIDENCE), 1850, 'fact-1')])
      father = self.add_person(txn, 'Vicente', ['Gómez'], Person.MALE, 'AAAA-002',
                               [(EventType(EventType.BIRTH), 1780, None)])
      mother = self.add_person(txn, 'Josefa', ['Torres'], Person.FEMALE)
      husband = self.add_person(txn, 'Juan', ['Pavón'], Person.MALE, 'AAAA-003')
      child = self.add_person(txn, 'Ana', ['Pavón', 'Gómez'], Person.FEMALE, 'AAAA-004')
      self.add_family(txn, father, mother, [me])
      self.add_family(txn, husband, me, [child], marriage=1835)
    me = self.db.get_person_from_handle(me.get_handle())
    view = read_person(self.db, me)
    self.assertEqual(view.id, 'AAAA-001')
    self.assertEqual(view.gender, model.FEMALE)
    self.assertEqual(view.name.given, 'Felisa')
    self.assertEqual(view.name.surnames, ['Gómez', 'de Torres'])
    self.assertEqual(view.name.surname, 'Gómez de Torres')
    birth = view.facts_of(model.BIRTH)[0]
    self.assertEqual((birth.date.year, birth.date.formal), (1815, '+1815-03-02'))
    self.assertEqual(view.facts_of('http://gedcomx.org/Residence')[0].id, 'fact-1')
    parents = view.parent_families[0]
    self.assertEqual((parents.father.fsid, parents.father.birth_year), ('AAAA-002', 1780))
    self.assertIsNone(parents.mother.fsid)
    family = view.spouse_families[0]
    self.assertEqual(family.spouse.fsid, 'AAAA-003')
    self.assertEqual(family.facts[0].type, model.MARRIAGE)
    self.assertEqual(family.facts[0].date.formal, '+1835')
    self.assertEqual([c.fsid for c in family.children], ['AAAA-004'])
    self.assertEqual(get_fsid(husband), 'AAAA-003')

  def test_fact_types(self):
    self.assertEqual(to_gedcomx(EventType(EventType.CHRISTEN)), model.CHRISTENING)
    custom = EventType()
    custom.set('Bautismo')
    self.assertEqual(to_gedcomx(custom), model.BAPTISM)
    custom.set('Municipal Census')
    self.assertEqual(to_gedcomx(custom), 'data:,Municipal Census')
    self.assertEqual(int(to_gramps('http://gedcomx.org/Burial')), EventType.BURIAL)
    self.assertEqual(str(to_gramps('data:,Municipal%20Census')), 'Municipal Census')


if __name__ == '__main__':
  unittest.main()
