""" a temporary Gramps database for tests (HAVE_GRAMPS is False without Gramps) """
import shutil
import tempfile
import unittest

import helpers  # noqa: F401

try:
  from gramps.gen.db import DbTxn
  from gramps.gen.db.utils import make_database
  from gramps.gen.lib import (Attribute, ChildRef, Date, Event, EventRef, EventRoleType,
                              EventType, Family, Name, Person, Surname)
  HAVE_GRAMPS = True
except ImportError:          # pragma: no cover
  HAVE_GRAMPS = False


@unittest.skipUnless(HAVE_GRAMPS, 'Gramps is not installed')
class GrampsDbCase(unittest.TestCase):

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
