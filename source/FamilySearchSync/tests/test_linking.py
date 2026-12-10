"""
The criterion to link a Gramps person to a FamilySearch person (pure).
"""
import unittest

import helpers  # noqa: F401

from fssync.compare.linking import generation_problem, judge
from fssync.compare.matching import PersonSummary


def person(given='María', surname='García López', sex='F', birth=None, death=None):
  return PersonSummary(given=given, surname=surname, sex=sex, birth_year=birth,
                       death_year=death)


class TestLinking(unittest.TestCase):

  def test_same_name_without_dates_is_not_certain(self):
    evidence = judge(person(), person())
    self.assertTrue(evidence.proposable)
    self.assertFalse(evidence.dated)
    self.assertFalse(evidence.certain)
    self.assertIn('no dates to compare', evidence.explain())

  def test_name_and_a_year(self):
    evidence = judge(person(birth=1820), person(birth=1822))
    self.assertTrue(evidence.certain)
    self.assertIn('birth ✓', evidence.explain())
    # a year far apart is a conflict
    self.assertFalse(judge(person(birth=1820), person(birth=1860)).proposable)

  def test_family_evidence(self):
    weak = person(given='María', surname='García', birth=1820)
    other = person(given='María Josefa', surname='García', birth=1823)
    plain = judge(weak, other)
    supported = judge(weak, other, family=1, family_text='married to the other parent')
    self.assertGreater(supported.score, plain.score)
    self.assertIn('married to the other parent ✓', supported.explain())
    against = judge(person(birth=1820), person(birth=1820), family=-1,
                    family_text='parents linked to other persons')
    self.assertFalse(against.proposable)

  def test_generation(self):
    # a "father" born after the child
    evidence = judge(person(given='Juan', surname='Ruiz', sex='M'),
                     person(given='Juan', surname='Ruiz', sex='M', birth=1900),
                     role='father', anchor_birth_year=1890)
    self.assertFalse(evidence.proposable)
    self.assertIsNone(generation_problem('father', 1860, 1890))
    self.assertIsNotNone(generation_problem('child', 1860, 1890))
    self.assertIsNotNone(generation_problem('spouse', 1800, 1890))
    self.assertIsNone(generation_problem('spouse', 1885, 1890))


if __name__ == '__main__':
  unittest.main()
