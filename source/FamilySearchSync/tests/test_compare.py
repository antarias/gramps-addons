"""Tests of the comparison engine and the tag mapping (no Gramps, no network)."""
import unittest

import helpers  # noqa: F401
from fssync.model import (PersonView, Name, Fact, Date, Relative, ParentFamily,
                          SpouseFamily, MALE, FEMALE, BIRTH, BAPTISM, CHRISTENING,
                          DEATH, MARRIAGE)
from fssync.compare import (compare, tags_for, apply, tag_name, tag_key,
                            GREEN, YELLOW, DARK_YELLOW, ORANGE, RED,
                            ESSENTIALS, PARENTS, FAMILY, FACTS)

RESIDENCE = 'http://gedcomx.org/Residence'


def fact(kind, year=None, formal=None, fid=None):
  formal = formal or ('+%04d' % year if year else '')
  return Fact(kind, date=Date.from_formal(formal), id=fid)


def rel(fsid, gender=None):
  return Relative(fsid=fsid, name=Name('X', ['Y']), gender=gender)


def person(**kw):
  base = dict(id='AAAA-001', gender=MALE, names=[Name('Juan', ['Pavón', 'Bote'])],
              facts=[fact(BIRTH, 1804), fact(DEATH, 1875)])
  base.update(kw)
  return PersonView(**base)


def rows(diffs, section=None, colour=None):
  return [d for d in diffs if (section is None or d.section == section)
          and (colour is None or d.colour == colour)]


def tags(g, f):
  computed = tags_for(compare(g, f))
  return {k for k, v in computed.items() if v}


class TestEssentials(unittest.TestCase):

  def test_identical(self):
    diffs = compare(person(), person())
    self.assertEqual({d.colour for d in diffs}, {GREEN})
    self.assertEqual(tags(person(), person()), {'FS_Identa'})

  def test_sex(self):
    self.assertEqual(rows(compare(person(), person(gender=FEMALE)))[0].colour, RED)
    self.assertEqual(rows(compare(person(gender=None), person()))[0].colour, DARK_YELLOW)
    self.assertEqual(tags(person(gender=None), person()), {'FS_Identa'})

  def test_names(self):
    variant = person(names=[Name('Juan', ['Pabón', 'Bote'])])
    self.assertEqual(rows(compare(person(), variant))[1].colour, YELLOW)
    other = person(names=[Name('Pedro', ['García'])])
    self.assertEqual(rows(compare(person(), other))[1].colour, RED)
    self.assertIn('FS_Esenco', tags(person(), other))

  def test_years(self):
    def death(year):
      return compare(person(), person(facts=[fact(BIRTH, 1804), fact(DEATH, year)]))[3]
    self.assertEqual(death(1875).colour, GREEN)
    self.assertEqual(death(1877).colour, YELLOW)
    self.assertEqual(death(1865).colour, RED)
    detailed = person(facts=[fact(BIRTH, formal='+1804-05-02'), fact(DEATH, 1875)])
    self.assertEqual(compare(person(), detailed)[2].colour, YELLOW)

  def test_one_side_not_tagged(self):
    g = person(facts=[fact(BIRTH, 1804)])
    f = person(facts=[fact(DEATH, 1820)])
    diffs = compare(g, f)
    self.assertEqual([d.colour for d in diffs[2:]], [YELLOW, DARK_YELLOW])
    self.assertEqual(tags(g, f), {'FS_Identa'})

  def test_baptism_is_christening(self):
    g = person(facts=[fact(BAPTISM, 1804)])
    f = person(facts=[fact(CHRISTENING, 1830)])
    diffs = rows(compare(g, f), ESSENTIALS)
    self.assertEqual(len(diffs), 3)          # sex, name, baptism/christening
    self.assertEqual(diffs[2].colour, RED)

  def test_closest_fs_fact(self):
    f = person(facts=[fact(BIRTH, 1790), fact(BIRTH, 1805), fact(DEATH, 1875)])
    self.assertEqual(compare(person(), f)[2].colour, YELLOW)


class TestParents(unittest.TestCase):

  def fs(self, *families):
    return person(parent_families=list(families))

  def test_any_fs_parent_accepted_in_any_order(self):
    g = person(parent_families=[ParentFamily(rel('FATH-002', MALE), rel('MOTH-002', FEMALE))])
    first = ParentFamily(rel('FATH-001', MALE), rel('MOTH-001', FEMALE), id='C1')
    second = ParentFamily(rel('FATH-002', MALE), rel('MOTH-002', FEMALE), id='C2')
    for f in (self.fs(first, second), self.fs(second, first)):
      diffs = rows(compare(g, f), PARENTS)
      self.assertEqual([d.colour for d in diffs][:2], [GREEN, GREEN])
      self.assertEqual({d.colour for d in diffs[2:]}, {DARK_YELLOW})
      self.assertEqual(tags(g, f), {'FS_Identa'})

  def test_other_parent_is_orange(self):
    g = person(parent_families=[ParentFamily(rel('FATH-009', MALE), None)])
    f = self.fs(ParentFamily(rel('FATH-001', MALE), rel('MOTH-001', FEMALE)))
    self.assertEqual(rows(compare(g, f), PARENTS)[0].colour, ORANGE)
    self.assertIn('FS_Gepatro', tags(g, f))

  def test_no_fs_parent_in_role_is_yellow(self):
    g = person(parent_families=[ParentFamily(rel('FATH-009', MALE), None)])
    f = self.fs(ParentFamily(None, rel('MOTH-001', FEMALE)))
    self.assertEqual(rows(compare(g, f), PARENTS)[0].colour, YELLOW)

  def test_unlinked_parent(self):
    g = person(parent_families=[ParentFamily(rel(None, MALE), None)])
    f = self.fs(ParentFamily(rel('FATH-001', MALE), None))
    diffs = rows(compare(g, f), PARENTS)
    self.assertEqual(diffs[0].colour, YELLOW)
    self.assertEqual(diffs[0].fs_ref.fsid, 'FATH-001')
    self.assertEqual(len(diffs), 1)


class TestFamily(unittest.TestCase):

  def test_children_against_all_couples(self):
    g = person(spouse_families=[SpouseFamily(rel('SPOU-001'), children=[rel('CHIL-001')])])
    f = person(spouse_families=[
        SpouseFamily(rel('SPOU-001'), id='R1'),
        SpouseFamily(rel('SPOU-DUP'), children=[rel('CHIL-001'), rel('CHIL-002')], id='R2'),
        SpouseFamily(rel('SPOU-DU2'), children=[rel('CHIL-002')], id='R3')])
    diffs = rows(compare(g, f), FAMILY)
    self.assertEqual(diffs[0].colour, GREEN)       # spouse
    self.assertEqual(diffs[1].colour, GREEN)       # child linked under another couple
    only_fs_children = [d for d in diffs if d.field == 'Child' and d.colour == DARK_YELLOW]
    self.assertEqual([d.fs_ref.fsid for d in only_fs_children], ['CHIL-002'])
    self.assertEqual(tags(g, f), {'FS_Identa'})

  def test_spouse_and_child_not_in_fs(self):
    g = person(spouse_families=[SpouseFamily(rel('SPOU-009'), children=[rel('CHIL-009'), rel(None)])])
    f = person(spouse_families=[SpouseFamily(rel('SPOU-001'), children=[rel('CHIL-001')])])
    colours = [d.colour for d in rows(compare(g, f), FAMILY)]
    self.assertEqual(colours[:3], [ORANGE, ORANGE, YELLOW])
    self.assertIn('FS_Familio', tags(g, f))

  def test_marriage_years(self):
    g = person(spouse_families=[SpouseFamily(rel('SPOU-001'), facts=[fact(MARRIAGE, 1830)])])
    f = person(spouse_families=[SpouseFamily(rel('SPOU-001'), facts=[fact(MARRIAGE, 1836)])])
    self.assertEqual(rows(compare(g, f), FAMILY)[1].colour, ORANGE)


class TestOtherFacts(unittest.TestCase):

  def test_paired_by_id(self):
    g = person(facts=[fact(RESIDENCE, 1850, fid='f1')])
    f = person(facts=[fact(RESIDENCE, 1860, fid='f1')])
    self.assertEqual(rows(compare(g, f), FACTS)[0].colour, ORANGE)
    self.assertIn('FS_Fakto', tags(g, f))

  def test_paired_by_type_only_not_tagged(self):
    g = person(facts=[fact(RESIDENCE, 1850)])
    f = person(facts=[fact(RESIDENCE, 1860)])
    self.assertEqual(rows(compare(g, f), FACTS)[0].colour, YELLOW)
    self.assertEqual(tags(g, f), {'FS_Identa'})


class TestTags(unittest.TestCase):

  def test_hints_unknown_keep_current(self):
    computed = tags_for(compare(person(), person()), has_duplicates=None, has_record_hints=False)
    self.assertEqual(apply({'FS_Dup', 'FS_Dok', 'FS_Familio'}, computed),
                     {'FS_Dup', 'FS_Identa'})

  def test_names(self):
    self.assertEqual(tag_name('FS_Gepatro'), 'FS_Parents')
    self.assertEqual(tag_key('FS_Parents'), 'FS_Gepatro')
    self.assertEqual(tag_key('FS_Gepatro'), 'FS_Gepatro')
    self.assertIsNone(tag_key('Blog'))


if __name__ == '__main__':
  unittest.main()
