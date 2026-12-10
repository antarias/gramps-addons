"""Tests of the People views with the FamilySearch ID column (Gramps and GTK needed)."""
import unittest

from gramps_helpers import GrampsDbCase, HAVE_GRAMPS

try:
  import gi
  gi.require_version('Gtk', '3.0')
  import FamilySearchSyncViews as views
  HAVE_VIEWS = HAVE_GRAMPS
except Exception:            # no GTK / Gramps GUI
  HAVE_VIEWS = False

if HAVE_GRAMPS:
  from gramps.gen.config import config
  from gramps.gen.db import DbTxn
  from gramps.gen.lib import Person
  # with a display, loading the plugins shows modal warnings for missing
  # libraries (OsmGpsMap…) and the test would wait for a click
  if HAVE_VIEWS:
    import gramps.gui.dialog as _dialog
    _dialog.MessageHideDialog.__init__ = lambda self, *args, **kwargs: None


class FakeUiState:
  """ what the People models ask of the Gramps window state """
  window = None

  def __getattr__(self, name):
    return lambda *args, **kwargs: None


@unittest.skipUnless(HAVE_VIEWS, 'Gramps GUI is not importable')
class TestViews(GrampsDbCase):

  def test_fsid_column(self):
    with DbTxn('setup', self.db) as txn:
      linked = self.add_person(txn, 'Juan', ['Pérez'], Person.MALE, 'KA00-001')
      other = self.add_person(txn, 'Ana', ['Ruiz'], Person.FEMALE)
    model = views.FsPersonListModel(self.db, FakeUiState())
    self.assertEqual(model.color_column(), 16)
    self.assertEqual(len(model.fmap), 17)
    raw = self.db.get_raw_person_data(linked.get_handle())
    self.assertEqual(model.column_fsid(raw), 'KA00-001')
    self.assertEqual(model.column_id(raw), linked.get_gramps_id())
    self.assertEqual(model.column_fsid(self.db.get_raw_person_data(other.get_handle())), '')
    self.assertEqual(views.fsid_of(linked), 'KA00-001')
    self.assertEqual(len(views.COLUMNS), 16)
    self.assertEqual(views.COLUMNS[views.COL_FSID][0], 'FSID')
    tree = views.FsPersonTreeModel(self.db, FakeUiState())
    self.assertEqual(tree.color_column(), 16)

  def test_defaults(self):
    visible = dict(views.CONFIGSETTINGS)['columns.visible']
    self.assertEqual(visible[-1], views.BasePersonView.COL_TAGS)
    self.assertEqual(visible[2], views.COL_FSID)
    for view in (views.FsPersonListView, views.FsPersonTreeView):
      sidebar, bottombar = view.get_default_gramplets(object.__new__(view))
      self.assertEqual(bottombar[-1], 'FamilySearchSync gramplet')
      self.assertIn('Person Details', bottombar)


if __name__ == '__main__':
  unittest.main()
