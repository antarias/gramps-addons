"""Tests of what the gramplet shows (no GTK, no Gramps)."""
import unittest

import helpers  # noqa: F401
from fssync.compare import Difference, GREEN, YELLOW, DARK_YELLOW, ORANGE, RED
from fssync.compare import ESSENTIALS, PARENTS, FACTS
from fssync.model import Name, Relative
from fssync.ui.rows import group, worst, hint_text, differing_sections, relative_text


def diff(section, field, colour):
  return Difference(section, field, 'g', 'f', colour, 'kind')


class TestRows(unittest.TestCase):

  def test_groups_in_section_order_with_worst_colour(self):
    groups = group([diff(FACTS, 'Residence', YELLOW),
                    diff(ESSENTIALS, 'Sex', GREEN),
                    diff(PARENTS, 'Father', ORANGE),
                    diff(ESSENTIALS, 'Birth', RED),
                    diff(FACTS, 'Census', DARK_YELLOW)])
    self.assertEqual([g.section for g in groups], [ESSENTIALS, PARENTS, FACTS])
    self.assertEqual([g.colour for g in groups], [RED, ORANGE, DARK_YELLOW])
    self.assertEqual([r.field for r in groups[0].rows], ['Sex', 'Birth'])
    self.assertEqual(differing_sections(groups), ['Essentials', 'Parents'])

  def test_labels_are_translated(self):
    groups = group([diff(PARENTS, 'Mother', GREEN)], lambda text: text.upper())
    self.assertEqual(groups[0].label, 'PARENTS')

  def test_worst_and_hints(self):
    self.assertEqual(worst([]), GREEN)
    self.assertEqual(worst([YELLOW, 'unknown', GREEN]), YELLOW)
    self.assertIsNone(hint_text(None, 'yes', 'no'))
    self.assertEqual(hint_text(True, 'yes', 'no'), 'yes')
    self.assertEqual(hint_text(False, 'yes', 'no'), 'no')

  def test_relative_text(self):
    self.assertEqual(relative_text(None), '')
    self.assertEqual(relative_text(Relative(fsid='KA00-001')), 'KA00-001')
    self.assertEqual(relative_text(Relative(name=Name(given='Ana', surnames=['Ruiz']),
                                            birth_year=1820)), 'Ruiz, Ana (1820-)')


if __name__ == '__main__':
  unittest.main()
