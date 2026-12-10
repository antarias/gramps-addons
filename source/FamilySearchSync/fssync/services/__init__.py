#
# FamilySearch Sync - Copyright © 2026 Antonio Arias - GPL-3.0-or-later
#
"""
Services: what the tools do, without GTK.

Each service splits its work in two kinds of steps:
- fetch steps only talk to FamilySearch (FsClient) and may run in a worker
  thread; they never touch the Gramps database;
- plan/apply steps read and write the Gramps database and must run in the
  thread that owns it (the GTK main thread in Gramps).
The UI (fssync.ui) runs the fetch steps in a worker and the others through
GLib.idle_add; tests and dev scripts call them in sequence.
"""
from .run import Cache, Cancelled
from .compare import CompareService, CompareItem, CompareOutcome
from .autolink import AutoLinkService, Proposal, Generation
from .search import Candidate, query_for, rank, linked_index

__all__ = ['Cache', 'Cancelled', 'CompareService', 'CompareItem', 'CompareOutcome',
           'AutoLinkService', 'Proposal', 'Generation',
           'Candidate', 'query_for', 'rank', 'linked_index']
