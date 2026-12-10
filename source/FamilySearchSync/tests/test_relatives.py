"""Tests of the import of relatives (Gramps needed)."""
import unittest

import helpers  # noqa: F401
from gramps_helpers import GrampsDbCase, HAVE_GRAMPS
from fssync import model
from fssync.model import (Date, Fact, Name, ParentFamily, PersonView, Relative, SpouseFamily,
                          FEMALE, MALE)

if HAVE_GRAMPS:
  from gramps.gen.db import DbTxn
  from gramps.gen.lib import EventType, Family, Person
  from fssync.compare import compare
  from fssync.gramps_adapter import get_fsid, read_person
  from fssync.services import relatives as rel


def r(fsid, given, surname, gender, birth=None):
  return Relative(fsid=fsid, name=Name(given=given, surnames=[surname]), gender=gender,
                  birth_year=birth)


FATHER = r('KA00-010', 'Pedro', 'Pérez', MALE, 1820)
MOTHER = r('KA00-011', 'María', 'Gómez', FEMALE, 1825)
WIFE = r('KA00-020', 'Ana', 'Ruiz', FEMALE, 1852)
CHILD = r('KA00-030', 'Luis', 'Pérez Ruiz', MALE, 1880)


def fs_view():
  return PersonView(
      id='KA00-001', gender=MALE, names=[Name(given='Juan', surnames=['Pérez Gómez'])],
      parent_families=[ParentFamily(father=FATHER, mother=MOTHER, id='CAP1')],
      spouse_families=[SpouseFamily(spouse=WIFE, children=[CHILD], id='COUPLE1')])


def created(fsid, given, surname, gender, year):
  return PersonView(id=fsid, gender=gender, names=[Name(given=given, surnames=[surname])],
                    facts=[Fact(type=model.BIRTH, date=Date.from_formal('+%d' % year),
                                place='Villa Ejemplo', id='F-' + fsid)])


class TestRelatives(GrampsDbCase):

  def setUp(self):
    super().setUp()
    with DbTxn('setup', self.db) as txn:
      self.me = self.add_person(txn, 'Juan', ['Pérez', 'Gómez'], Person.MALE, 'KA00-001',
                                [(EventType(EventType.BIRTH), 1850, None)])
      # the mother is in Gramps, not linked and not connected
      self.mother = self.add_person(txn, 'María', ['Gómez'], Person.FEMALE, None,
                                    [(EventType(EventType.BIRTH), 1825, None)])
    self.handle = self.me.get_handle()

  def rows(self):
    view = read_person(self.db, self.db.get_person_from_handle(self.handle))
    return view, [d for d in compare(view, fs_view()) if rel.is_relative_row(d)]

  def run_actions(self, actions):
    with DbTxn('import', self.db) as txn:
      return [rel.apply(self.db, self.handle, a, txn) for a in actions]

  def plan(self, field):
    view, rows = self.rows()
    row = [d for d in rows if d.field == field][0]
    return rel.plan(self.db, view, fs_view(), row)

  def test_rows_and_choices(self):
    _view, rows = self.rows()
    self.assertEqual(sorted(d.field for d in rows), ['Child', 'Father', 'Mother', 'Spouse'])
    father = self.plan('Father')
    self.assertEqual([a.kind for a in father], [rel.CREATE])
    mother = self.plan('Mother')
    self.assertEqual([a.kind for a in mother], [rel.LINK, rel.CREATE])
    self.assertEqual(mother[0].handle, self.mother.get_handle())
    self.assertTrue(mother[1].alternative)
    self.assertEqual(father[0].other_parent, 'KA00-011')

  def test_namesakes_are_not_the_default(self):
    with DbTxn('namesakes', self.db) as txn:
      # same name as the FamilySearch father, no dates: only an alternative
      undated = self.add_person(txn, 'Pedro', ['Pérez'], Person.MALE)
      # same name, born after the child: never offered
      self.add_person(txn, 'Pedro', ['Pérez'], Person.MALE, None,
                      [(EventType(EventType.BIRTH), 1870, None)])
    father = self.plan('Father')
    self.assertEqual([a.kind for a in father], [rel.CREATE, rel.LINK])
    self.assertTrue(father[1].alternative)
    self.assertEqual(father[1].handle, undated.get_handle())
    self.assertIn('no dates to compare', father[1].text)
    # the mother (same name and year) is still the default
    self.assertEqual(self.plan('Mother')[0].kind, rel.LINK)

  def test_family_evidence(self):
    with DbTxn('family', self.db) as txn:
      father = self.add_person(txn, 'Pedro', ['Pérez'], Person.MALE)
      mother = self.add_person(txn, 'María', ['Gómez'], Person.FEMALE, 'KA00-011')
      family = Family()
      family.set_father_handle(father.get_handle())
      family.set_mother_handle(mother.get_handle())
      self.db.add_family(family, txn)
      for person in (father, mother):
        person = self.db.get_person_from_handle(person.get_handle())
        person.add_family_handle(family.get_handle())
        self.db.commit_person(person, txn)
    self.assertEqual(rel.family_evidence(self.db, father.get_handle(), 'father', self.handle,
                                         'KA00-011')[0], 1)

  def test_parents_created_and_linked_in_one_family(self):
    father, mother = self.plan('Father')[0], self.plan('Mother')[0]
    father.view = created('KA00-010', 'Pedro', 'Pérez', MALE, 1820)
    self.assertEqual(self.run_actions([father]), [True])
    mother = self.plan('Mother')[0]                 # plan again: the family exists now
    self.assertEqual(self.run_actions([mother]), [True])
    me = self.db.get_person_from_handle(self.handle)
    self.assertEqual(len(me.get_parent_family_handle_list()), 1)
    family = self.db.get_family_from_handle(me.get_parent_family_handle_list()[0])
    dad = self.db.get_person_from_handle(family.get_father_handle())
    mum = self.db.get_person_from_handle(family.get_mother_handle())
    self.assertEqual((get_fsid(dad), get_fsid(mum)), ('KA00-010', 'KA00-011'))
    self.assertEqual(mum.get_handle(), self.mother.get_handle())   # not duplicated
    self.assertEqual(dad.get_gender(), Person.MALE)
    self.assertEqual(read_person(self.db, dad).facts[0].place, 'Villa Ejemplo')
    _view, rows = self.rows()
    self.assertEqual(sorted(d.field for d in rows), ['Child', 'Spouse'])

  def test_spouse_then_child_and_connect(self):
    child = self.plan('Child')[0]
    with self.assertRaises(rel.CannotJoin):
      rel.check(self.db, self.handle, child)
    spouse = self.plan('Spouse')[0]
    spouse.view = created('KA00-020', 'Ana', 'Ruiz', FEMALE, 1852)
    self.run_actions([spouse])
    child = self.plan('Child')[0]
    rel.check(self.db, self.handle, child)
    child.view = created('KA00-030', 'Luis', 'Pérez Ruiz', MALE, 1880)
    self.run_actions([child])
    me = self.db.get_person_from_handle(self.handle)
    family = self.db.get_family_from_handle(me.get_family_handle_list()[0])
    self.assertEqual(family.get_father_handle(), self.handle)
    kids = [self.db.get_person_from_handle(ref.ref) for ref in family.get_child_ref_list()]
    self.assertEqual([get_fsid(k) for k in kids], ['KA00-030'])
    names = kids[0].get_primary_name().get_surname_list()
    self.assertEqual([s.get_surname() for s in names], ['Pérez', 'Ruiz'])
    # the child, linked now, is connected (not created again) from another view
    linked = rel.linked_handles(self.db)
    self.assertIn('KA00-030', linked)
    _view, rows = self.rows()
    self.assertEqual(sorted(d.field for d in rows), ['Father', 'Mother'])

  def test_spouse_and_child_in_one_transaction(self):
    spouse, child = self.plan('Spouse')[0], self.plan('Child')[0]
    spouse.view = created('KA00-020', 'Ana', 'Ruiz', FEMALE, 1852)
    child.view = created('KA00-030', 'Luis', 'Pérez Ruiz', MALE, 1880)
    self.assertEqual(self.run_actions([spouse, child]), [True, True])
    # the persons to compare and tag afterwards
    self.assertTrue(spouse.result and child.result)
    from fssync.services import CompareService

    class Client:
      def person_view(self, fsid):
        view = created(fsid, 'X', 'Y', FEMALE if fsid == 'KA00-020' else MALE, 1852)
        return view

    service = CompareService(self.db, Client())
    items = service.plan([spouse.result, child.result], 0, True)
    self.assertEqual(sorted(i.fsid for i in items), ['KA00-020', 'KA00-030'])
    for item in items:
      item.view, item.error = service.fetch(item)
    service.prepare()
    with DbTxn('tags', self.db) as txn:
      outcomes = [service.apply(item, txn) for item in items]
    self.assertTrue(all(o.tags and not o.error for o in outcomes))
    me = self.db.get_person_from_handle(self.handle)
    self.assertEqual(len(me.get_family_handle_list()), 1)
    family = self.db.get_family_from_handle(me.get_family_handle_list()[0])
    self.assertEqual(len(family.get_child_ref_list()), 1)


if __name__ == '__main__':
  unittest.main()
