#
# FamilySearch Sync - Copyright © 2026 Antonio Arias - GPL-3.0-or-later
#
""" translation of the addon strings (English when there is no translation) """
import os

from gramps.gen.const import GRAMPS_LOCALE as glocale

_ADDON = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
try:
  _trans = glocale.get_addon_translator(os.path.join(_ADDON, 'FamilySearchSync.gpr.py'))
except ValueError:
  _trans = glocale.get_addon_translator(os.path.join(_ADDON, 'FamilySearchSync.gpr.py'),
                                        languages=list(glocale.language) + ['en'])
_ = _trans.gettext
ngettext = _trans.ngettext
