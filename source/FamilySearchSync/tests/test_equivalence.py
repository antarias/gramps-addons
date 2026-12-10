"""Tests of dates and places that are the same written differently."""
import unittest

import helpers  # noqa: F401
from fssync import model
from fssync.compare import compare, GREEN
from fssync.compare.copy import actions_for
from fssync.compare.equivalence import date_parts, less_precise, same_date, same_place
from fssync.model import Date, Fact, PersonView


def d(formal='', original=''):
  return Date.from_formal(formal, original)


class TestEquivalence(unittest.TestCase):

  def test_dates(self):
    self.assertTrue(same_date(d('+1739-12-19'), d('', '19 de diciembre de 1739')))
    self.assertTrue(same_date(d('+1736-06-14'), d('', '14 Jun 1736')))
    self.assertTrue(same_date(d('+1736-06-14'), d('', '14/06/1736')))
    self.assertTrue(same_date(d('A+1800'), d('', 'abt 1800')))
    self.assertFalse(same_date(d('+1800'), d('', 'abt 1800')))
    self.assertFalse(same_date(d('+1736-06-14'), d('', '15 Jun 1736')))
    self.assertFalse(same_date(d('+1736'), d('', 'before 1736')))
    self.assertIsNone(date_parts(d('', 'el día de San Juan de 1736')))
    self.assertTrue(less_precise(d('', '1739'), d('+1739-12-19')))
    self.assertFalse(less_precise(d('+1739-12-19'), d('', '1739')))
    self.assertFalse(less_precise(d('', '1738'), d('+1739-12-19')))

  def test_places(self):
    self.assertTrue(same_place('Robladillo, Valladolid, España',
                               'Robladillo, Valladolid, Castilla y León, España'))
    self.assertTrue(same_place('Santa María de La Anunciación, Robladillo, Valladolid, España',
                               'Santa Maria De La Anunciacion, Robladillo, Valladolid, Spain'))
    self.assertFalse(same_place('Robladillo, Valladolid, España', 'Valladolid, España'))
    self.assertFalse(same_place('Robladillo, Valladolid, España',
                                'Robladillo, Segovia, España'))
    self.assertTrue(same_place('Santa María de La Anunciación, Robladillo, Valladolid, España',
                               'Santa Maria De La Anunciacion,Robladillo,Valladolid,Spain'))
    self.assertTrue(same_date(d('+1760-11-12'), d('', '12 NOV 1760')))
    self.assertTrue(same_place('', ''))
    self.assertFalse(same_place('Robladillo', ''))

  def test_user_examples_are_green_with_nothing_to_copy(self):
    gramps = PersonView(facts=[
        Fact(type=model.BIRTH, date=d('+1739-12-19'), place='Robladillo, Valladolid, España',
             handle='e1'),
        Fact(type=model.BAPTISM, date=d('+1736-06-14'), handle='e2',
             place='Santa María de La Anunciación, Robladillo, Valladolid, España')])
    fs = PersonView(facts=[
        Fact(type=model.BIRTH, date=d('', '19 de diciembre de 1739'),
             place='Robladillo, Valladolid, Castilla y León, España'),
        Fact(type=model.CHRISTENING, date=d('', '14 Jun 1736'),
             place='Santa Maria De La Anunciacion, Robladillo, Valladolid, Spain')])
    rows = [r for r in compare(gramps, fs) if r.gramps_ref is not None]
    self.assertEqual(len(rows), 2)
    for row in rows:
      self.assertEqual(row.colour, GREEN, row)
      self.assertEqual(actions_for(row, gramps), [], row)

  def test_less_precise_date_is_not_offered(self):
    gramps = PersonView(facts=[Fact(type=model.BIRTH, date=d('+1739-12-19'), handle='e1')])
    fs = PersonView(facts=[Fact(type=model.BIRTH, date=d('+1739'))])
    row = [r for r in compare(gramps, fs) if r.field == 'Birth'][0]
    self.assertEqual(actions_for(row, gramps), [])


if __name__ == '__main__':
  unittest.main()
