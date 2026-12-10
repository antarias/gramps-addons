#
# FamilySearch Sync - Copyright © 2026 Antonio Arias - GPL-3.0-or-later
#
"""
Candidates for linking a Gramps person: the search query built from the
person, and the FamilySearch search hits ranked by the matching score.
Pure functions over the neutral model.
"""
from dataclasses import dataclass
from typing import Dict, Optional

from . import matching
from ..fsclient.search import SearchHit, SearchQuery
from ..model import BAPTISM, BIRTH, BURIAL, CHRISTENING, DEATH


def summary(rel):
  """ model.Relative -> matching.PersonSummary """
  name = rel.name
  return matching.PersonSummary(given=name.given if name else '',
                                surname=name.surname if name else '',
                                sex=rel.gender, birth_year=rel.birth_year,
                                death_year=rel.death_year)


def _first(view, types):
  """ (year, place) of the first fact of these types with a date or place """
  for fact_type in types:
    for fact in view.facts_of(fact_type):
      if fact.date.year or fact.place:
        return fact.date.year, fact.place
  return None, ''


def _given_surname(relative):
  name = relative.name if relative else None
  return (name.given, name.surname) if name else ('', '')


def query_for(view):
  """ search query for a Gramps person (PersonView read from Gramps) """
  name = view.name
  birth_year, birth_place = _first(view, (BIRTH, CHRISTENING, BAPTISM))
  death_year, death_place = _first(view, (DEATH, BURIAL))
  query = SearchQuery(given=name.given if name else '', surname=name.surname if name else '',
                      sex=view.gender, birth_year=birth_year, birth_place=birth_place,
                      death_year=death_year, death_place=death_place)
  if view.parent_families:
    family = view.parent_families[0]
    query.father_given, query.father_surname = _given_surname(family.father)
    query.mother_given, query.mother_surname = _given_surname(family.mother)
  spouses = [f.spouse for f in view.spouse_families if f.spouse and f.spouse.name]
  if len(spouses) == 1:
    query.spouse_given, query.spouse_surname = _given_surname(spouses[0])
  return query


@dataclass
class Candidate:
  hit: SearchHit
  match: matching.MatchResult
  linked_to: Optional[str] = None       # Gramps id of the person already linked to it

  @property
  def fsid(self):
    return self.hit.fsid


def rank(view, hits, linked: Dict[str, str] = None, own_handle=None):
  """
  candidates for a Gramps person, best first: our matching score, then
  FamilySearch's order. linked: FSID -> (handle, Gramps id) of linked persons.
  """
  linked = linked or {}
  wanted = summary(view.summary())
  result = []
  for order, hit in enumerate(hits):
    match = matching.compare(wanted, summary(hit.person.summary()))
    owner = linked.get(hit.fsid)
    linked_to = owner[1] if owner and owner[0] != own_handle else None
    result.append((order, Candidate(hit, match, linked_to)))
  result.sort(key=lambda pair: (-pair[1].match.score, pair[0]))
  return [candidate for _order, candidate in result]
