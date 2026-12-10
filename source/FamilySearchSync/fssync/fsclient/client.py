#
# FamilySearch Sync - Copyright © 2026 Antonio Arias - GPL-3.0-or-later
#
""" high-level reads: one call per person, the result in the neutral model """
import email.utils

from .errors import FsError, NotCaptured, SessionExpired
from . import parse

RELATIVE_ENDPOINTS = ('parents', 'spouses', 'children')


class FsClient:
  """
  Reads FamilySearch persons through a Source (network or capture).
  It keeps no state between calls: caching belongs to the run that uses it.
  """

  def __init__(self, source):
    self.source = source

  def person_view(self, fsid, relatives=True, hints=True, sources=False):
    """
    PersonView of fsid with its parents, spouses and children (relatives),
    the duplicate and record hints (hints) and its sources (sources). If
    FamilySearch merged the person into another one, the view has the new id
    and forwarded_from.
    """
    response = self.source.get('person', fsid)
    current = fsid
    if response.forwarded_id and response.forwarded_id != fsid:
      current = response.forwarded_id
    body = response.body if isinstance(response.body, dict) else {}
    persons = body.get('persons') or ()
    if persons and persons[0].get('id') and persons[0]['id'] != fsid:
      current = persons[0]['id']

    relative_responses = []
    if relatives:
      for name in RELATIVE_ENDPOINTS:
        relative_responses.append(self.source.get(name, current))
    duplicates = record_hints = None
    duplicate_list, hint_list = [], []
    if hints:
      matches = self._optional('matches', current)
      duplicates = parse.duplicates_from(matches)
      duplicate_list = parse.duplicate_list(matches)
      record_matches = self._optional('record-matches', current)
      record_hints = parse.record_hints_from(record_matches)
      hint_list = parse.record_hint_list(record_matches)
    view = parse.build_view(current, response, relative_responses,
                            duplicates=duplicates, record_hints=record_hints)
    view.duplicates = duplicate_list
    view.record_hints = hint_list
    if sources:
      view.sources = parse.sources_from(self._optional('sources', current))
    if current != fsid:
      view.forwarded_from = fsid
    view.last_modified = last_modified(response)
    return view

  def _optional(self, name, fsid):
    """ a hint request: failing only makes the hint unknown """
    try:
      return self.source.get(name, fsid)
    except SessionExpired:
      raise
    except FsError:            # NotCaptured included
      return None


def last_modified(response):
  """ Last-Modified header of a response as Unix seconds, or None """
  for key, value in (response.headers or {}).items():
    if key.lower() == 'last-modified' and value:
      try:
        return int(email.utils.parsedate_to_datetime(value).timestamp())
      except (TypeError, ValueError):
        return None
  return None
