"""Tests of the Gramps reader on a temporary Gramps database (skipped without Gramps)."""
import shutil
import tempfile
import unittest

import helpers  # noqa: F401

try:
  from gramps.gen.db import DbTxn
  from gramps.gen.db.utils import make_database
  from gramps.gen.lib import (Attribute, ChildRef, Date, Event, EventRef, EventRoleType,
                              EventType, Family, Name, Person, Surname)
  from fssync.gramps_adapter import read_person, get_fsid
  from fssync.gramps_adapter.fact_types import to_gedcomx, to_gramps
  from fssync import model
  HAVE_GRAMPS = True
except ImportError:          # pragma: no cover
  HAVE_GRAMPS = False


@unittest.skipUnless(HAVE_GRAMPS, 'Gramps is not installed')
class TestReader(unittest.TestCase):

  def setUp(self):
    self.folder = tempfile.mkdtemp(prefix='fssync-test-')
    self.db = make_database('sqlite')
    self.db.load(self.folder, None)

  def tearDown(self):
    self.db.close()
    shutil.rmtree(self.folder, ignore_errors=True)

  def add_person(self, txn, given, surnames, gender, fsid=None, events=()):
    person = Person()
    name = Name()
    name.set_first_name(given)
    for index, text in enumerate(surnames):
      surname = Surname()
      prefix, _, rest = text.rpartition(' ')
      surname.set_prefix(prefix)
      surname.set_surname(rest)
      surname.set_primary(index == 0)
      name.add_surname(surname)
    person.set_primary_name(name)
    person.set_gender(gender)
    if fsid:
      attribute = Attribute()
      attribute.set_type('_FSFTID')
      attribute.set_value(fsid)
      person.add_attribute(attribute)
    for kind, year, fact_id in events:
      event = Event()
      event.set_type(kind)
      date = Date()
      date.set_yr_mon_day(year, 3, 2)
      event.set_date_object(date)
      if fact_id:
        attribute = Attribute()
        attribute.set_type('_FSFTID')
        attribute.set_value(fact_id)
        event.add_attribute(attribute)
      self.db.add_event(event, txn)
      ref = EventRef()
      ref.set_reference_handle(event.get_handle())
      ref.set_role(EventRoleType.PRIMARY)
      person.add_event_ref(ref)
      if int(kind) == EventType.BIRTH:
        person.set_birth_ref(ref)
    self.db.add_person(person, txn)
    return person

  def add_family(self, txn, father, mother, children=(), marriage=None):
    family = Family()
    family.set_father_handle(father.get_handle() if father else None)
    family.set_mother_handle(mother.get_handle() if mother else None)
    if marriage:
      event = Event()
      event.set_type(EventType.MARRIAGE)
      date = Date()
      date.set_yr_mon_day(marriage, 0, 0)
      event.set_date_object(date)
      self.db.add_event(event, txn)
      ref = EventRef()
      ref.set_reference_handle(event.get_handle())
      ref.set_role(EventRoleType.FAMILY)
      family.add_event_ref(ref)
    for child in children:
      ref = ChildRef()
      ref.set_reference_handle(child.get_handle())
      family.add_child_ref(ref)
    self.db.add_family(family, txn)
    for parent in (father, mother):
      if parent:
        parent.add_family_handle(family.get_handle())
        self.db.commit_person(parent, txn)
    for child in children:
      child.add_parent_family_handle(family.get_handle())
      self.db.commit_person(child, txn)
    return family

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
