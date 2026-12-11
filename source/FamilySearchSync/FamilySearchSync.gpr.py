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
    version = '0.16.0',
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
    version = '0.16.0',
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
    version = '0.16.0',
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
    version = '0.16.0',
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
    ('FamilySearchSync people list', _("People (FamilySearch)"), 'FsPersonListView',
     'gramps-tree-list'),
    ('FamilySearchSync people tree', _("People Tree (FamilySearch)"), 'FsPersonTreeView',
     'gramps-tree-group')):
  register(VIEW,
      id = _view_id,
      name = _view_name,
      description = _("The People view with an FSID (FamilySearch ID) column after the ID."),
      version = '0.16.0',
      gramps_target_version = major_version,
      status = BETA,
      fname = 'FamilySearchSyncViews.py',
      authors = ['Antonio Arias'],
      category = ("People", _("People")),
      viewclass = _view_class,
      stock_icon = _icon,
  )
