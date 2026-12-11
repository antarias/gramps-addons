#
# FamilySearch Sync - a Gramps addon for the FamilySearch Family Tree
#
# Copyright © 2026 Antonio Arias
# License «GPL-3.0-or-later»
#
"""
People views with an "FSID" column (the FamilySearch ID, _FSFTID attribute) right
after the Gramps ID: the flat list and the tree grouped by surname. They
are the Gramps People views with one more column, which can be sorted,
searched and hidden like the others (Configure View).
"""
from gi.repository import Gtk

from gramps.gen.config import config
from gramps.gen.const import GRAMPS_LOCALE as glocale
from gramps.gui.views.listview import TEXT
from gramps.gui.views.treemodels.flatbasemodel import FlatBaseModel
from gramps.gui.views.treemodels.peoplemodel import (PeopleBaseModel, PersonListModel,
                                                     PersonTreeModel)
from gramps.gui.views.treemodels.treebasemodel import TreeBaseModel
from gramps.plugins.lib.libpersonview import BasePersonView
from gramps.plugins.view.personlistview import PersonListView
from gramps.plugins.view.persontreeview import PersonTreeView

from fssync.ui.i18n import _

FSID_ATTRIBUTE = '_FSFTID'
COL_FSID = 15            # model column: after the 15 Gramps columns, before the tag colour
GRAMPLET = 'FamilySearchSync gramplet'   # id of the FamilySearch gramplet


def fsid_of(data):
  """ _FSFTID of a person as the People models get it (object or raw dict) """
  attributes = getattr(data, 'attribute_list', None)
  if attributes is None and hasattr(data, 'get_attribute_list'):
    attributes = data.get_attribute_list()
  for attribute in attributes or ():
    kind = getattr(attribute, 'type', None)
    if kind is None and hasattr(attribute, 'get_type'):
      kind = attribute.get_type()
    name = ''
    if isinstance(kind, dict):
      name = kind.get('string') or ''
    elif kind is not None:
      name = getattr(kind, 'string', '') or str(kind)
    if name == FSID_ATTRIBUTE:
      value = getattr(attribute, 'value', None)
      if value is None and hasattr(attribute, 'get_value'):
        value = attribute.get_value()
      return value or ''
  return ''


class _FsidColumn:
  """ adds the FSID column to a People model """

  def _add_fsid_column(self):
    self.fmap.insert(COL_FSID, self.column_fsid)
    self.smap.insert(COL_FSID, self.column_fsid)

  def color_column(self):
    return COL_FSID + 1

  def column_fsid(self, data):
    handle = data.handle
    cached, value = self.get_cached_value(handle, 'FSFTID')
    if not cached:
      value = fsid_of(data)
      self.set_cached_value(handle, 'FSFTID', value)
    return value


class FsPersonListModel(_FsidColumn, PersonListModel):

  def __init__(self, db, uistate, scol=0, order=None, search=None, skip=set(),
               sort_map=None):
    PeopleBaseModel.__init__(self, db)
    self._add_fsid_column()
    kwargs = {} if order is None else {'order': order}
    FlatBaseModel.__init__(self, db, uistate, search=search, skip=skip, scol=scol,
                           sort_map=sort_map, **kwargs)


class FsPersonTreeModel(_FsidColumn, PersonTreeModel):

  def __init__(self, db, uistate, scol=0, order=None, search=None, skip=set(),
               sort_map=None):
    PeopleBaseModel.__init__(self, db)
    self._add_fsid_column()
    kwargs = {} if order is None else {'order': order}
    TreeBaseModel.__init__(self, db, uistate, search=search, skip=skip, scol=scol,
                           sort_map=sort_map, **kwargs)


C = BasePersonView
COLUMNS = list(BasePersonView.COLUMNS) + [(_('FSID'), TEXT, None)]
CONFIGSETTINGS = (
    ('columns.visible', [C.COL_NAME, C.COL_ID, COL_FSID, C.COL_GEN, C.COL_BDAT, C.COL_DDAT,
                         C.COL_TAGS]),
    ('columns.rank', [C.COL_NAME, C.COL_ID, COL_FSID, C.COL_GEN, C.COL_BDAT, C.COL_BPLAC,
                      C.COL_DDAT, C.COL_DPLAC, C.COL_SPOUSE, C.COL_PARENTS, C.COL_MARRIAGES,
                      C.COL_CHILDREN, C.COL_TODO, C.COL_PRIV, C.COL_CHAN, C.COL_TAGS]),
    ('columns.size', [250, 75, 75, 100, 175, 100, 175, 100, 30, 30, 30, 30, 30, 100, 100, 90]),
)


HIDE_OPTION = 'views.hide-gramps-people'


def settings():
  """ FamilySearchSync.ini, registered by the .gpr.py at start-up """
  if config.has_manager('FamilySearchSync'):
    manager = config.get_manager('FamilySearchSync')
  else:
    manager = config.register_manager('FamilySearchSync', use_config_path=True)
  try:
    manager.get(HIDE_OPTION)
  except AttributeError:
    manager.register(HIDE_OPTION, True)
    manager.load()
  return manager


def familysearch_page(configdialog):
  """ Configure View → FamilySearch: hide or show the Gramps People views """
  manager = settings()
  box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, border_width=12)
  check = Gtk.CheckButton(label=_('Hide the Gramps People and Grouped People views'))
  check.set_active(bool(manager.get(HIDE_OPTION)))

  def toggled(button):
    manager.set(HIDE_OPTION, button.get_active())
    manager.save()
  check.connect('toggled', toggled)
  note = Gtk.Label(label=_('FS People and FS Grouped People do everything they do, with the '
                           'FSID column. The change is seen after restarting Gramps. They '
                           'are only hidden while FamilySearch Sync is installed.'))
  note.set_xalign(0)
  note.set_line_wrap(True)
  box.pack_start(check, False, False, 0)
  box.pack_start(note, False, False, 0)
  return _('FamilySearch'), box


class FsPersonListView(PersonListView):
  """ the People flat list with the FSID column """
  COLUMNS = COLUMNS
  CONFIGSETTINGS = CONFIGSETTINGS

  def __init__(self, pdata, dbstate, uistate, nav_group=0):
    BasePersonView.__init__(self, pdata, dbstate, uistate,
                            _('FS People'), FsPersonListModel,
                            nav_group=nav_group)

  def get_config_name(self):
    # .v2: the defaults gained the Tags column
    return __name__ + '.list.v2'

  def get_default_gramplets(self):
    sidebar, bottombar = super().get_default_gramplets()
    return sidebar, tuple(bottombar) + (GRAMPLET,)

  def _get_configure_page_funcs(self):
    return list(super()._get_configure_page_funcs()) + [familysearch_page]


class FsPersonTreeView(PersonTreeView):
  """ the People tree grouped by surname with the FSID column """
  COLUMNS = COLUMNS
  CONFIGSETTINGS = CONFIGSETTINGS

  def __init__(self, pdata, dbstate, uistate, nav_group=0):
    BasePersonView.__init__(self, pdata, dbstate, uistate,
                            _('FS Grouped People'), FsPersonTreeModel,
                            nav_group=nav_group)

  def get_config_name(self):
    # .v2: the defaults gained the Tags column
    return __name__ + '.tree.v2'

  def get_default_gramplets(self):
    sidebar, bottombar = super().get_default_gramplets()
    return sidebar, tuple(bottombar) + (GRAMPLET,)

  def _get_configure_page_funcs(self):
    return list(super()._get_configure_page_funcs()) + [familysearch_page]
