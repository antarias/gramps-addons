#
# FamilySearch Sync - Copyright © 2026 Antonio Arias - GPL-3.0-or-later
#
"""
Gramps adapter: the only layer that touches the Gramps database.
reader: Gramps person -> neutral PersonView.
writer: small transactional writes (links, tags, copied data).
status: the personfs_stato table.
"""
from .reader import read_person, get_fsid, FSID_ATTRIBUTE
from . import writer
from .status import Status, StatusStore

__all__ = ['read_person', 'get_fsid', 'FSID_ATTRIBUTE', 'writer', 'Status', 'StatusStore']
