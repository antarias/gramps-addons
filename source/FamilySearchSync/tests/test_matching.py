"""Unit tests for fssync/compare/matching.py (copied from PersonFS with the module)."""
import os
import sys
import unittest

import helpers  # noqa: F401,E402  (puts the addon folder on sys.path)

from fssync.compare.matching import PersonSummary as P, compare, name_similarity, name_colour, year_colour  # noqa: E402


class TestNameSimilarity(unittest.TestCase):

  def test_abbreviated_surname(self):
    self.assertGreaterEqual(name_similarity('Arias González Piñero', 'Arias G. Piñero'), 0.9)

  def test_spelling_variants(self):
    self.assertEqual(name_similarity('Pavón Gómez', 'Pabón Gómez'), 1.0)
    self.assertEqual(name_similarity('Hidalgo Quiñones', 'Ydalgo Quiñones'), 1.0)
    self.assertEqual(name_similarity('Casado Garzia', 'Casado García'), 1.0)
    self.assertEqual(name_similarity('Cathalina', 'Catalina', True), 1.0)

  def test_given_names(self):
    self.assertEqual(name_similarity('Antonio', 'Antonio María', True), 1.0)
    self.assertEqual(name_similarity('Mª del Pilar', 'María del Pilar', True), 1.0)
    self.assertLess(name_similarity('Manuel', 'Antonio', True), 0.5)

  def test_empty(self):
    self.assertIsNone(name_similarity('', 'Arias'))


class TestCompare(unittest.TestCase):

  def test_same_person_high(self):
    r = compare(P('Manuel', 'Arias González Piñero', 'M', 1902, 1982),
                P('Manuel', 'Arias G. Piñero', 'M', 1902, 1982))
    self.assertEqual(r.level, 'high', r)

  def test_missing_dates_still_high(self):
    r = compare(P('Elisa', 'Pavón Gómez', 'F', None, 1865),
                P('Elisa', 'Pabón Gómez', 'F', 1837, 1865))
    self.assertEqual(r.level, 'high', r)

  def test_old_spelling_high(self):
    r = compare(P('Felipe', 'Hidalgo Quiñones', 'M', 1829, None),
                P('Felipe', 'Ydalgo Quiñones', 'M', 1829, None))
    self.assertEqual(r.level, 'high', r)

  def test_partial_surname_and_death_conflict_medium(self):
    # Gramps: Juan Pavón Bote 1804-1875 ; FS: Juan Pérez Pabón 1804-1863
    r = compare(P('Juan', 'Pavón Bote', 'M', 1804, 1875),
                P('Juan', 'Pérez Pabón', 'M', 1804, 1863))
    self.assertIn(r.level, ('medium', 'high'), r)
    self.assertTrue(any(c.startswith('death') for c in r.conflicts), r)

  def test_surname_typo_not_low(self):
    r = compare(P('Francisco', 'González-Piñero Núñez', 'M'),
                P('Francisco', 'Piñero Muñoz', 'M'))
    self.assertIn(r.level, ('medium', 'high'), r)

  def test_different_people_low(self):
    r = compare(P('Manuel', 'Giralda Olmedo', 'M', 1874, 1958),
                P('Antonio', 'Arias Pérez Pabón', 'M', 1863, 1916))
    self.assertEqual(r.level, 'low', r)

  def test_ten_year_gap_flagged(self):
    r = compare(P('Mª del Pilar', 'Gómez Berrocal', 'F', 1800, 1875),
                P('María del Pilar', 'Gómez Berrocal', 'F', 1800, 1865))
    self.assertTrue(any(c.startswith('death') for c in r.conflicts), r)

  def test_sex_conflict_zero(self):
    r = compare(P('Isabel', 'Gragera Gómez', 'F', 1836),
                P('Isabel', 'Gragera Gómez', 'M', 1836))
    self.assertEqual(r.score, 0)
    self.assertIn('sex', r.conflicts)

  def test_big_birth_gap_capped(self):
    r = compare(P('Manuel', 'Olmedo Pérez', 'M', 1697),
                P('Manuel', 'Olmedo Pérez', 'M', 1734))
    self.assertLess(r.score, 60, r)


class TestCompareColours(unittest.TestCase):

  def test_identical_name(self):
    self.assertEqual(name_colour('Antonio', 'Arias Giralda', 'Antonio', 'Arias Giralda'), 'green')

  def test_name_written_differently(self):
    # second surname missing, old spelling, abbreviation
    self.assertEqual(name_colour('Antonio', 'Arias', 'Antonio', 'Arias Giralda'), 'yellow')
    self.assertEqual(name_colour('Catalina', 'Hidalgo Miguel', 'Catalina', 'Ydalgo Migel'), 'yellow')
    self.assertEqual(name_colour('Mª del Pilar', 'Gómez', 'María del Pilar', 'Gómez'), 'yellow')

  def test_different_names(self):
    self.assertEqual(name_colour('Manuel', 'Torres', 'Andrés', 'De Torres Blanco'), 'red')
    self.assertEqual(name_colour('Ana', 'Blanco', 'Manuela', 'Cabello Fernández'), 'red')

  def test_years(self):
    self.assertIsNone(year_colour(None, None))
    self.assertEqual(year_colour(1800, 1800), 'green')
    self.assertEqual(year_colour(1800, 1802), 'yellow')
    self.assertEqual(year_colour(1800, None), 'yellow')
    self.assertEqual(year_colour(1800, 1810), 'red')


if __name__ == '__main__':
  unittest.main()
