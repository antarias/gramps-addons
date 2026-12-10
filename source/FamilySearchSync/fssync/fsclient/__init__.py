#
# FamilySearch Sync - Copyright © 2026 Antonio Arias - GPL-3.0-or-later
#
"""
FamilySearch client: pure standard library (urllib, json), no globals.

  session = Session(token)
  client = FsClient(NetworkSource(session))     # or FsClient(CaptureSource(folder))
  view = client.person_view('XXXX-123')
  # with a persistent cache (store.py):
  client = FsClient(CachedSource(NetworkSource(session), ResponseStore(path), fresh_after))
"""
from .errors import (FsError, SessionExpired, PersonNotFound, PersonDeleted,
                     NotCaptured, NotCached)
from .session import Session, Response
from .sources import Source, NetworkSource, CaptureSource, ENDPOINTS
from .client import FsClient
from .store import ResponseStore, CachedSource, StoredSource, source_for
from .search import SearchQuery, SearchHit, search, parse_search
from . import parse

__all__ = ['FsError', 'SessionExpired', 'PersonNotFound', 'PersonDeleted',
           'NotCaptured', 'NotCached', 'StoredSource', 'Session', 'Response', 'Source', 'NetworkSource',
           'CaptureSource', 'ENDPOINTS', 'FsClient', 'ResponseStore', 'CachedSource',
           'SearchQuery', 'SearchHit', 'search', 'parse_search', 'parse']
