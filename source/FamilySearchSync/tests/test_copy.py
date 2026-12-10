"""Tests of the copy from FamilySearch to Gramps (planner: no Gramps; writes: Gramps)."""
import unittest

import helpers  # noqa: F401
from gramps_helpers import GrampsDbCase, HAVE_GRAMPS
from fssync import model
from fssync.compare import compare
from fssync.compare.copy import (ADD_EVENT, ADD_NAME, EVENT_DATE, EVENT_PLACE, PRIMARY_NAME,
                                 SEX, actions_for, default_actions, split_surnames)
from fssync.model import Date, Fact, Name, PersonView, FEMALE

if HAVE_GRAMPS:
  from gramps.gen.db import DbTxn
  from gramps.gen.lib import EventType, Person
  from fssync.gramps_adapter import read_person, get_fsid
  from fssync.services.copy import apply_actions


def fs_person():
  return PersonView(
      id='KA00-001', gender=FEMALE,
      names=[Name(given='Isidora', surnames=['Fabre Soler'], preferred=True),
             Name(given='Isidra', surnames=['Fabre'])],
      facts=[Fact(type=model.BIRTH, date=Date.from_formal('+1850-03-02', '2 March 1850'),
                  place='Villa Ejemplo', id='F1'),
             Fact(type=model.DEATH, date=Date.from_formal('+1920', '1920'), id='F2'),
             Fact(type=model.BURIAL, date=Date.from_formal('+1920', '1920'), place='Otro Lugar',
                  id='F3')])


def actions_by_field(gramps_view, fs_view):
  return {d.field: actions_for(d, gramps_view) for d in compare(gramps_view, fs_view)
          if d.section != 'names'}


class TestPlanner(unittest.TestCase):

  def test_split_surnames(self):
    self.assertEqual(split_surnames('Pérez Gómez'), ['Pérez', 'Gómez'])
    self.assertEqual(split_surnames('de la Fuente y García'), ['de la Fuente y', 'García'])
    self.assertEqual(split_surnames('San Martín'), ['San Martín'])
    self.assertEqual(split_surnames('Pérez de'), ['Pérez de'])
    self.assertEqual(split_surnames('Ponce De León Ruiz', ['Ponce de León', 'Ruiz']),
                     ['Ponce De León', 'Ruiz'])
    self.assertEqual(split_surnames(''), [])

  def test_actions(self):
    gramps = PersonView(
        handle='h', gender=None,
        names=[Name(given='Isidora', surnames=['Fabre'], preferred=True)],
        facts=[Fact(type=model.BIRTH, date=Date.from_formal('+1851'), place='Villa',
                    handle='e1'),
               Fact(type=model.DEATH, date=Date.from_formal('+1920', '1920'), handle='e2')])
    actions = actions_by_field(gramps, fs_person())
    self.assertEqual([a.kind for a in actions['Sex']], [SEX])
    self.assertEqual(actions['Sex'][0].value, FEMALE)
    name = actions['Name']
    self.assertEqual([a.kind for a in name], [PRIMARY_NAME, ADD_NAME])
    self.assertEqual(name[0].value.surnames, ['Fabre', 'Soler'])
    self.assertEqual([a.kind for a in default_actions(name)], [PRIMARY_NAME])
    birth = actions['Birth']
    self.assertEqual([a.kind for a in birth], [EVENT_DATE, EVENT_PLACE])
    self.assertEqual((birth[0].target, birth[0].fact_id), ('e1', 'F1'))
    self.assertEqual(actions['Death'], [])               # same date, no place in FamilySearch
    self.assertEqual([a.kind for a in actions['Burial']], [ADD_EVENT])

  def test_nothing_for_relatives_or_same_name(self):
    same = PersonView(names=[Name(given='Isidora', surnames=['Fabre', 'Soler'])],
                      gender=FEMALE)
    for d in compare(same, fs_person()):
      if d.field == 'Name' and d.section == 'essentials':
        self.assertEqual(actions_for(d, same), [])
      if d.section in ('parents', 'family'):
        self.assertEqual(actions_for(d, same), [])


class TestApply(GrampsDbCase):

  def setUp(self):
    super().setUp()
    with DbTxn('setup', self.db) as txn:
      self.me = self.add_person(txn, 'Isidora', ['Fabre'], Person.UNKNOWN, 'KA00-001',
                                [(EventType(EventType.BIRTH), 1851, None),
                                 (EventType(EventType.DEATH), 1920, None)])
    self.handle = self.me.get_handle()

  def person(self):
    return self.db.get_person_from_handle(self.handle)

  def test_copy_everything_keeps_the_old_data(self):
    gramps = read_person(self.db, self.person())
    actions = [a for d in compare(gramps, fs_person())
               for a in default_actions(actions_for(d, gramps))]
    with DbTxn('copy', self.db) as txn:
      done = apply_actions(self.db, self.handle, actions, txn)
    self.assertEqual(len(done), len(actions))
    person = self.person()
    self.assertEqual(person.get_gender(), Person.FEMALE)
    primary = person.get_primary_name()
    self.assertEqual([s.get_surname() for s in primary.get_surname_list()], ['Fabre', 'Soler'])
    alternates = [(n.get_first_name(), [s.get_surname() for s in n.get_surname_list()])
                  for n in person.get_alternate_names()]
    self.assertIn(('Isidora', ['Fabre']), alternates)       # the old primary name
    self.assertIn(('Isidra', ['Fabre']), alternates)
    after = read_person(self.db, person)
    birth = after.facts_of(model.BIRTH)[0]
    self.assertEqual(birth.date.year, 1850)
    self.assertEqual(birth.place, 'Villa Ejemplo')
    self.assertEqual(birth.id, 'F1')
    event = self.db.get_event_from_handle(birth.handle)
    notes = [self.db.get_note_from_handle(h).get() for h in event.get_note_list()]
    self.assertTrue(any('1851' in text for text in notes))
    self.assertEqual(len(after.facts_of(model.BURIAL)), 1)
    # copying again changes nothing
    again = [a for d in compare(after, fs_person())
             for a in default_actions(actions_for(d, after))]
    with DbTxn('again', self.db) as txn:
      self.assertEqual(apply_actions(self.db, self.handle, again, txn), [])

  def test_primary_name_promotes_an_existing_alternate(self):
    gramps = read_person(self.db, self.person())
    isidra = [a for d in compare(gramps, fs_person()) if d.section == 'names'
              for a in actions_for(d, gramps)]
    with DbTxn('alt', self.db) as txn:
      apply_actions(self.db, self.handle, isidra, txn)
    from fssync.compare.copy import CopyAction
    name = Name(given='Isidra', surnames=['Fabre'])
    with DbTxn('primary', self.db) as txn:
      apply_actions(self.db, self.handle, [CopyAction(PRIMARY_NAME, '', name)], txn)
    person = self.person()
    self.assertEqual(person.get_primary_name().get_first_name(), 'Isidra')
    self.assertEqual([n.get_first_name() for n in person.get_alternate_names()], ['Isidora'])
    self.assertEqual(get_fsid(person), 'KA00-001')


if __name__ == '__main__':
  unittest.main()
