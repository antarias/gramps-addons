"""
Where a place text goes in the Gramps place hierarchy (pure: no Gramps).
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fssync.compare.places import PlaceIndex, PlaceNode, place_key, split_levels


def node(handle, name, parent=None, kind=''):
  return PlaceNode(handle, {place_key(name)}, (parent,) if parent else (), kind)


def tree():
  return PlaceIndex([
      node('es', 'España', kind='Country'),
      node('cyl', 'Castilla y León', 'es', 'State'),
      node('va', 'Valladolid', 'cyl', 'Province'),
      node('rob', 'Robladillo', 'va', 'Village'),
      node('sm', 'Santa María de la Anunciación', 'rob', 'Church'),
      node('pu', 'Puras', 'va', 'Village'),
      node('fr', 'France', kind='Country'),
  ])


class TestPlaces(unittest.TestCase):

  def test_split_and_key(self):
    self.assertEqual(split_levels('Robladillo, Valladolid,España'),
                     ['España', 'Valladolid', 'Robladillo'])
    self.assertEqual(place_key('Spain'), place_key('ESPAÑA'))

  def test_everything_there(self):
    plan = tree().plan('Robladillo, Valladolid, Castilla y León, España')
    self.assertEqual((plan.parent, plan.create), ('rob', []))

  def test_fs_has_no_region(self):
    # Gramps has Castilla y León between España and Valladolid
    plan = tree().plan('Santa Maria De La Anunciacion,Robladillo,Valladolid,Spain')
    self.assertEqual((plan.parent, plan.create), ('sm', []))

  def test_gramps_has_no_region(self):
    index = PlaceIndex([node('es', 'España'), node('va', 'Valladolid', 'es')])
    plan = index.plan('Robladillo, Valladolid, Castilla y León, España')
    self.assertEqual((plan.parent, plan.create), ('va', ['Robladillo']))

  def test_new_levels_under_the_deepest(self):
    plan = tree().plan('San Juan, Robladillo, Valladolid, España')
    self.assertEqual((plan.parent, plan.create), ('rob', ['San Juan']))
    # a missing village is created, not matched with a church elsewhere
    plan = tree().plan('Santa María de la Anunciación, Mucientes, Valladolid, España')
    self.assertEqual((plan.parent, plan.create),
                     ('va', ['Mucientes', 'Santa María de la Anunciación']))

  def test_new_country(self):
    plan = tree().plan('Lisboa, Portugal')
    self.assertEqual((plan.parent, plan.create, plan.top_level),
                     (None, ['Portugal', 'Lisboa'], True))

  def test_sibling_type(self):
    index = tree()
    self.assertEqual(index.sibling_type('va'), 'Village')
    self.assertEqual(index.sibling_type(None), 'Country')
    self.assertEqual(index.sibling_type('sm'), '')


if __name__ == '__main__':
  unittest.main()
