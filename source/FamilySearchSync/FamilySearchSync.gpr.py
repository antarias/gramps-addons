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
    version = '0.9.0',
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
    id = 'FamilySearchSync autolink',
    name = _("FamilySearch Sync: Auto-link Ancestors"),
    description = _("Proposes links between Gramps ancestors and FamilySearch persons."),
    version = '0.9.0',
    gramps_target_version = major_version,
    status = BETA,
    fname = 'FamilySearchSyncTools.py',
    category = TOOL_DBPROC,
    toolclass = 'AutoLinkTool',
    optionclass = 'AutoLinkOptions',
    tool_modes = [TOOL_MODE_GUI],
    authors = ['Antonio Arias', 'Jean Michault'],
    include_in_listing = False,
)

register(GRAMPLET,
    id = 'FamilySearchSync gramplet',
    name = _("FamilySearch Sync"),
    description = _("The active person side by side with its FamilySearch person; "
                    "search, link, unlink, copy data and import relatives."),
    version = '0.9.0',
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
