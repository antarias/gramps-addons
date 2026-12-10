#
# FamilySearch Sync - a Gramps addon for the FamilySearch Family Tree
#
# Copyright © 2026 Antonio Arias
# License «GPL-3.0-or-later»
#
"""
The FamilySearch sources of a person next to its Gramps citations, and
copying them: each source becomes a citation (gramps_adapter.sources)
attached to the person and to the events of the types it supports.
"""
from dataclasses import dataclass
from typing import List

from ..gramps_adapter import sources as gramps_sources
from ..model import FsSource

ADD_SOURCE = 'add-source'


@dataclass
class SourceRow:
  """ a FamilySearch source and whether the Gramps person already cites it """
  source: FsSource
  in_gramps: bool


@dataclass
class SourceAction:
  source: FsSource
  text: str
  kind: str = ADD_SOURCE
  alternative: bool = False


def source_rows(db, person, fs_sources):
  """ [SourceRow] of the FamilySearch sources of person (a Gramps Person) """
  cited = gramps_sources.person_source_ids(db, person)
  return [SourceRow(s, s.id in cited) for s in fs_sources or ()]


def actions_for(row):
  if row.in_gramps:
    return []
  title = row.source.title or row.source.collection_title or row.source.id
  return [SourceAction(row.source, 'Add the source "%s"' % title)]


def event_handles(gramps_view, fs_source):
  """ the Gramps events of the person of the types the source supports """
  types = set(fs_source.tags)
  return [f.handle for f in gramps_view.facts if f.handle and f.type in types]


def apply(db, gramps_view, action, txn, index=None):
  return gramps_sources.add_source(db, gramps_view.handle, action.source,
                                   event_handles(gramps_view, action.source), index, txn)


__all__ = ['SourceRow', 'SourceAction', 'ADD_SOURCE', 'source_rows', 'actions_for',
           'event_handles', 'apply']
