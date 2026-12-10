#
# FamilySearch Sync - Copyright © 2026 Antonio Arias - GPL-3.0-or-later
#
"""
Search of the FamilySearch Family Tree (/platform/tree/search).

  hits = search(session, SearchQuery(given='Juan', surname='García', birth_year=1850))

Each hit is the FamilySearch person with its parents and spouses as the
search returns them (enough to tell candidates apart). Searches are never
cached: the tree changes and every search is different.
"""
from dataclasses import dataclass, field
from typing import List, Optional
import urllib.parse

from .. import model
from ..model import PersonView, Relative, FEMALE, MALE
from .parse import build_view
from .session import ATOM_JSON, Response

SEARCH_PATH = '/platform/tree/search'
MAX_RESULTS = 20


@dataclass
class SearchQuery:
  given: str = ''
  surname: str = ''
  sex: Optional[str] = None             # MALE, FEMALE or None
  birth_year: Optional[int] = None
  birth_place: str = ''
  death_year: Optional[int] = None
  death_place: str = ''
  father_given: str = ''
  father_surname: str = ''
  mother_given: str = ''
  mother_surname: str = ''
  spouse_given: str = ''
  spouse_surname: str = ''

  # field -> FamilySearch search parameter
  PARAMETERS = (('given', 'givenName'), ('surname', 'surname'),
                ('birth_year', 'birthLikeDate'), ('birth_place', 'birthLikePlace'),
                ('death_year', 'deathLikeDate'), ('death_place', 'deathLikePlace'),
                ('father_given', 'fatherGivenName'), ('father_surname', 'fatherSurname'),
                ('mother_given', 'motherGivenName'), ('mother_surname', 'motherSurname'),
                ('spouse_given', 'spouseGivenName'), ('spouse_surname', 'spouseSurname'))

  def is_empty(self):
    return not any(str(getattr(self, name) or '').strip() for name, _p in self.PARAMETERS)

  def path(self, count=MAX_RESULTS):
    """ request path with the q.* parameters """
    params = []
    for name, parameter in self.PARAMETERS:
      value = str(getattr(self, name) or '').strip()
      if value:
        params.append(('q.' + parameter, value))
    if self.sex in (MALE, FEMALE):
      params.append(('q.sex', 'Male' if self.sex == MALE else 'Female'))
    params.append(('offset', '0'))
    params.append(('count', str(count)))
    return SEARCH_PATH + '?' + urllib.parse.urlencode(params, quote_via=urllib.parse.quote)


@dataclass
class SearchHit:
  fsid: str
  score: float                          # FamilySearch's own score
  person: PersonView                    # with parent and spouse families
  birth: str = ''                       # 'date, place' as FamilySearch shows it
  death: str = ''

  @property
  def parents(self) -> List[Relative]:
    seen, result = set(), []
    for family in self.person.parent_families:
      for parent in (family.father, family.mother):
        if parent and parent.fsid not in seen:
          seen.add(parent.fsid)
          result.append(parent)
    return result

  @property
  def spouses(self) -> List[Relative]:
    return [f.spouse for f in self.person.spouse_families if f.spouse]


def _display_facts(data):
  """
  search results may carry only the 'display' summary of a person: turn
  its birth and death into facts so that the years can be compared
  """
  if data.get('facts'):
    return data
  display = data.get('display') or {}
  facts = []
  for kind, fact_type in (('birth', model.BIRTH), ('death', model.DEATH)):
    date, place = display.get(kind + 'Date'), display.get(kind + 'Place')
    if date or place:
      facts.append({'type': fact_type, 'date': {'original': date or ''},
                    'place': {'original': place or ''}})
  if not facts:
    return data
  data = dict(data)
  data['facts'] = facts
  return data


def _event_text(display, kind):
  parts = [display.get(kind + 'Date') or '', display.get(kind + 'Place') or '']
  return ', '.join(p for p in parts if p)


def parse_search(body):
  """ search response body (atom JSON) -> [SearchHit], in FamilySearch's order """
  hits = []
  if not isinstance(body, dict):
    return hits
  for entry in body.get('entries') or ():
    fsid = entry.get('id')
    gedcomx = (entry.get('content') or {}).get('gedcomx') or {}
    if not fsid:
      continue
    gedcomx = dict(gedcomx)
    gedcomx['persons'] = [_display_facts(p) for p in gedcomx.get('persons') or ()]
    view = build_view(fsid, Response(200, SEARCH_PATH, body=gedcomx))
    display = {}
    for data in gedcomx['persons']:
      if data.get('id') == fsid:
        display = data.get('display') or {}
    if not view.names and display.get('name'):
      view.names = [model.Name(full_text=display['name'], preferred=True)]
    try:
      score = float(entry.get('score') or 0)
    except (TypeError, ValueError):
      score = 0.0
    hits.append(SearchHit(fsid=fsid, score=score, person=view,
                          birth=_event_text(display, 'birth'),
                          death=_event_text(display, 'death')))
  return hits


def search(session, query, count=MAX_RESULTS):
  """ run a search -> [SearchHit] (204, no results: []) """
  response = session.get(query.path(count), accept=ATOM_JSON, allowed=(200, 204))
  if response.status == 204:
    return []
  return parse_search(response.body)
