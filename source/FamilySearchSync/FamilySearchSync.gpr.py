#
# FamilySearch Sync - a Gramps addon for the FamilySearch Family Tree
#
# Copyright © 2026 Antonio Arias
# Based on PersonFS, Copyright © 2022 Jean Michault
# License «GPL-3.0-or-later»
#
from gramps.version import major_version

# Beta: it can be installed next to PersonFS (different ids and tool names).
# Both read and write the same tags and the same personfs_stato table.

register(TOOL,
    id = 'FamilySearchSync compare',
    name = _("FamilySearch Sync: Compare"),
    description = _("Compares the persons linked to FamilySearch and tags the differences."),
    version = '0.16.2',
    gramps_target_version = major_version,
    status = BETA,
    fname = 'FamilySearchSyncTools.py',
    category = TOOL_DBPROC,
    toolclass = 'CompareTool',
    optionclass = 'CompareOptions',
    tool_modes = [TOOL_MODE_GUI],
    authors = ['Antonio Arias', 'Jean Michault'],
    include_in_listing = True,
)

register(TOOL,
    id = 'FamilySearchSync import',
    name = _("FamilySearch Sync: Import Ancestors"),
    description = _("Imports the FamilySearch ancestors of a person (and their "
                    "descendants if asked), linking the Gramps persons already there."),
    version = '0.16.2',
    gramps_target_version = major_version,
    status = BETA,
    fname = 'FamilySearchSyncTools.py',
    category = TOOL_DBPROC,
    toolclass = 'ImportAncestorsTool',
    optionclass = 'ImportAncestorsOptions',
    tool_modes = [TOOL_MODE_GUI],
    authors = ['Antonio Arias', 'Jean Michault'],
    include_in_listing = False,
)

register(TOOL,
    id = 'FamilySearchSync import descendants',
    name = _("FamilySearch Sync: Import Descendants"),
    description = _("Imports the FamilySearch spouses and descendants of a person, "
                    "linking the Gramps persons already there."),
    version = '0.16.2',
    gramps_target_version = major_version,
    status = BETA,
    fname = 'FamilySearchSyncTools.py',
    category = TOOL_DBPROC,
    toolclass = 'ImportDescendantsTool',
    optionclass = 'ImportDescendantsOptions',
    tool_modes = [TOOL_MODE_GUI],
    authors = ['Antonio Arias', 'Jean Michault'],
    include_in_listing = False,
)

register(GRAMPLET,
    id = 'FamilySearchSync gramplet',
    name = _("FamilySearch Sync"),
    description = _("The active person side by side with its FamilySearch person; "
                    "search, link, unlink, copy data and import relatives."),
    version = '0.16.2',
    gramps_target_version = major_version,
    status = BETA,
    fname = 'FamilySearchSyncGramplet.py',
    height = 350,
    expand = True,
    gramplet = 'FamilySearchSyncGramplet',
    gramplet_title = _("FamilySearch"),
    navtypes = ['Person'],
    authors = ['Antonio Arias', 'Jean Michault'],
    include_in_listing = False,
)

for _view_id, _view_name, _view_class, _icon in (
    ('FamilySearchSync people list', _("FS People"), 'FsPersonListView',
     'gramps-tree-list'),
    ('FamilySearchSync people tree', _("FS Grouped People"), 'FsPersonTreeView',
     'gramps-tree-group')):
  register(VIEW,
      id = _view_id,
      name = _view_name,
      description = _("The People view with an FSID (FamilySearch ID) column after the ID."),
      version = '0.16.2',
      gramps_target_version = major_version,
      status = BETA,
      fname = 'FamilySearchSyncViews.py',
      authors = ['Antonio Arias'],
      category = ("People", _("People")),
      viewclass = _view_class,
      stock_icon = _icon,
  )


def _hide_gramps_people_views():
  """
  Hide the Gramps People views (FS People and FS Grouped People replace
  them) for this session only: they are hidden in memory, never in Gramps'
  own settings, so they come back as soon as this addon is uninstalled.
  The option is in Configure View of the FS views (FamilySearchSync.ini).
  """
  try:
    from gramps.gen.config import config
    from gramps.gui.pluginmanager import GuiPluginManager
  except Exception:                     # no GUI (command line, listing builders)
    return
  manager = getattr(GuiPluginManager, '_GuiPluginManager__instance', None)
  if not isinstance(manager, GuiPluginManager) or getattr(manager, '_fssync_hidden', None):
    return
  settings = config.register_manager('FamilySearchSync', use_config_path=True)
  settings.register('views.hide-gramps-people', True)
  settings.load()
  settings.save()
  if not settings.get('views.hide-gramps-people'):
    return
  hidden = manager._GuiPluginManager__hidden_plugins
  ours = {'personview', 'personlistview'} - hidden    # not hidden by the user
  hidden.update(ours)
  manager._fssync_hidden = ours

  def keep_out(method, explicit):
    def wrapper(plugin_id):
      if explicit:
        ours.discard(plugin_id)         # hidden by the user from now on
      method(plugin_id)                 # it saves Gramps' settings with ours in them…
      config.set('plugin.hiddenplugins', sorted(hidden - ours))
      config.save()                     # …so save them again without
    return wrapper
  manager.hide_plugin = keep_out(manager.hide_plugin, True)
  manager.unhide_plugin = keep_out(manager.unhide_plugin, False)


try:
  _hide_gramps_people_views()
except Exception as _error:             # never stop Gramps from starting
  print('FamilySearch Sync: the Gramps People views were not hidden (%s)' % _error)
