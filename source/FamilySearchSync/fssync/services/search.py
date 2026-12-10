#
# FamilySearch Sync - Copyright © 2026 Antonio Arias - GPL-3.0-or-later
#
"""
Search a FamilySearch person for a Gramps person, and link or unlink it.

query_for() and rank() are pure (compare.candidates); linked_index(), link()
and unlink() read or write the Gramps database (GTK thread). The search itself
(fsclient.search) only talks to FamilySearch and may run in a worker.
"""
from ..compare.candidates import Candidate, query_for, rank
from ..gramps_adapter import get_fsid, writer

__all__ = ['Candidate', 'query_for', 'rank', 'linked_index', 'link', 'unlink']


def linked_index(db):
  """ FSID -> (handle, Gramps id) of every linked person of the tree """
  index = {}
  for person in db.iter_people():
    fsid = get_fsid(person)
    if fsid:
      index.setdefault(fsid, (person.get_handle(), person.get_gramps_id()))
  return index


def link(db, handle, fsid, txn=None):
  """ link (or relink) a Gramps person to a FamilySearch id """
  return writer.link_person(db, handle, fsid, txn)


def unlink(db, handle, txn=None):
  """ remove the link, the FamilySearch tags and the comparison status """
  return writer.unlink_person(db, handle, txn)
