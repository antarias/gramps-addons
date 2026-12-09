#
# FamilySearch Sync - Copyright © 2026 Antonio Arias - GPL-3.0-or-later
#
"""
FamilySearch client: pure standard library (urllib, json), no globals.

  session = Session(token)
  client = FsClient(NetworkSource(session))     # or FsClient(CaptureSource(folder))
  view = client.person_view('XXXX-123')
"""
from .errors import (FsError, SessionExpired, PersonNotFound, PersonDeleted,
                     NotCaptured)
from .session import Session, Response
from .sources import Source, NetworkSource, CaptureSource, ENDPOINTS
from .client import FsClient
from . import parse

__all__ = ['FsError', 'SessionExpired', 'PersonNotFound', 'PersonDeleted',
           'NotCaptured', 'Session', 'Response', 'Source', 'NetworkSource',
           'CaptureSource', 'ENDPOINTS', 'FsClient', 'parse']
