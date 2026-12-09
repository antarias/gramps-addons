#
# FamilySearch Sync - Copyright © 2026 Antonio Arias - GPL-3.0-or-later
#
"""
Gramps adapter: the only layer that touches the Gramps database.
reader: Gramps person -> neutral PersonView. (writer: phase 3)
"""
from .reader import read_person, get_fsid, FSID_ATTRIBUTE

__all__ = ['read_person', 'get_fsid', 'FSID_ATTRIBUTE']
