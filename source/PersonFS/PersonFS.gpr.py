#
# Gramplet - fs (familysearch)
#
# Kopirajto © 2022 Jean Michault
# Licenco «GPL-3.0-or-later»
#
# Ĉi tiu programo estas libera programaro; vi povas redistribui ĝin kaj/aŭ modifi
# ĝi laŭ la kondiĉoj de la Ĝenerala Publika Permesilo de GNU kiel eldonita de
# la Free Software Foundation; ĉu versio 3 de la Licenco, aŭ
# (laŭ via elekto) ajna posta versio.
#
# Ĉi tiu programo estas distribuata kun la espero, ke ĝi estos utila,
# sed SEN AJN GARANTIO; sen eĉ la implicita garantio de
# KOMERCEBLECO aŭ TAĜECO POR APARTA CELO. Vidu la
# GNU Ĝenerala Publika Permesilo por pliaj detaloj.
#
# Vi devus esti ricevinta kopion de la Ĝenerala Publika Permesilo de GNU
# kune kun ĉi tiu programo; se ne, skribu al 
# Free Software Foundation, Inc., 51 Franklin Street, Fifth Floor, Boston, MA 02110-1301 USA.
#

#------------------------------------------------------------------------
#
# FS Gramplet
#
#------------------------------------------------------------------------
from gramps.version import major_version

# Names are written in English on purpose: Gramps translates the .gpr.py
# strings only with its own catalogue, so the Esperanto originals showed
# untranslated in the menus for any language without an addon translation.
register(GRAMPLET,
         id = "FS Gramplet",
         name = _("PersonFS"),
         description = _("Compares the active person with FamilySearch and links, copies and imports data."),
         status = STABLE,
         fname="PersonFS.py",
         height=100,
         expand=True,
         gramplet = 'PersonFS',
         gramplet_title=_("FS"),
         detached_width = 500,
         detached_height = 500,
         version = 'beta 2.1.4',
         gramps_target_version= major_version,
         navtypes=["Person"],
         #requires_mod=["gedcomx_v1","packaging","requests"],
         include_in_listing = True,
         )

register(TOOL,
    id    = 'Importo de FamilySearch',
    name  = _("FamilySearch: Import"),
    description =  _("Imports persons from FamilySearch, with their ancestors and descendants."),
    version = 'beta 2.1.4',
    gramps_target_version = major_version,
    status = STABLE,
    fname = 'Importo.py',
    category = TOOL_DBPROC,
    toolclass = 'FSImporto',
    optionclass = 'FSImportoOpcionoj',
    tool_modes = [TOOL_MODE_GUI],
    include_in_listing = False,
)

register(TOOL,
    id    = 'FamilySearch komparo',
    name  = _("FamilySearch: Compare"),
    description =  _("Compares the persons linked to FamilySearch and tags the differences."),
    version = 'beta 2.1.4',
    gramps_target_version = major_version,
    status = STABLE,
    fname = 'komparo.py',
    category = TOOL_DBPROC,
    toolclass = 'FSKomparo',
    optionclass = 'FSKomparoOpcionoj',
    tool_modes = [TOOL_MODE_GUI],
    include_in_listing = False,
)

register(TOOL,
    id    = 'FamilySearch autolink',
    name  = _("FamilySearch: Auto-link Ancestors"),
    description =  _("Proposes links between Gramps ancestors and FamilySearch persons."),
    version = 'beta 2.1.4',
    gramps_target_version = major_version,
    status = STABLE,
    fname = 'autolink.py',
    category = TOOL_DBPROC,
    toolclass = 'FSAutoLink',
    optionclass = 'FSAutoLinkOptions',
    tool_modes = [TOOL_MODE_GUI],
    include_in_listing = False,
)
