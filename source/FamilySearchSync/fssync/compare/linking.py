#
# FamilySearch Sync - a Gramps addon for the FamilySearch Family Tree
#
# Copyright © 2026 Antonio Arias
# License «GPL-3.0-or-later»
#
"""
Whether a Gramps person is the FamilySearch person it looks like, before
linking them. Names alone are not enough (a tree has many María García):

- the name score (matching.compare) must be high and without conflicts;
- `dated`: at least one year (birth or death) agrees within 5 years;
- the generation must make sense next to the person it is a relative of
  (a parent born 13-75 years before the child, a spouse within 35 years);
- the family counts: `family` > 0 when the Gramps person is already where
  FamilySearch puts it (married to the other parent, parent of the child…),
  < 0 when its Gramps relatives are linked to other FamilySearch persons.

`proposable`: it may be offered. `certain`: it may be the default (ticked,
or what Copy to Gramps does): dated, no conflicts, and a high score or the
family agreeing. Everything else is only offered as an alternative.
"""
from dataclasses import dataclass, field
from typing import List, Optional

from . import matching

DATED_GAP = 5                   # years apart that still "agree"
CERTAIN_SCORE = 90              # without family evidence
PARENT_GAP = (13, 75)           # a parent is born this many years before the child
SPOUSE_GAP = 35


@dataclass
class Evidence:
  score: int = 0
  reasons: List[str] = field(default_factory=list)
  conflicts: List[str] = field(default_factory=list)
  dated: bool = False
  family: int = 0               # > 0 supports, < 0 contradicts, 0 unknown

  @property
  def proposable(self):
    return self.score >= matching.HIGH_THRESHOLD and not self.conflicts

  @property
  def certain(self):
    return (self.proposable and self.dated
            and (self.score >= CERTAIN_SCORE or self.family > 0))

  @property
  def level(self):
    if self.certain:
      return 'high'
    return 'medium' if self.proposable or self.score >= matching.MEDIUM_THRESHOLD else 'low'

  def explain(self):
    """ 'given name ✓, surname ✓, birth ✓, family ✓' or the problems """
    parts = ['%s ✓' % reason for reason in self.reasons]
    if not self.dated and not any('≠' in c for c in self.conflicts):
      parts.append('no dates to compare')
    parts += ['%s ✗' % conflict for conflict in self.conflicts]
    return ', '.join(parts)


def _year_agrees(a, b):
  return a is not None and b is not None and abs(a - b) <= DATED_GAP


def generation_problem(role, birth_year, anchor_birth_year):
  """
  why a person born in birth_year cannot be the role ('father', 'mother',
  'parent', 'spouse', 'child') of someone born in anchor_birth_year; None if it can
  """
  if birth_year is None or anchor_birth_year is None or not role:
    return None
  if role in ('father', 'mother', 'parent'):
    gap = anchor_birth_year - birth_year
  elif role == 'child':
    gap = birth_year - anchor_birth_year
  elif role == 'spouse':
    gap = abs(birth_year - anchor_birth_year)
    return 'spouse %d years apart' % gap if gap > SPOUSE_GAP else None
  else:
    return None
  low, high = PARENT_GAP
  if gap < low or gap > high:
    return '%s born %d, %s' % (role, birth_year,
                               'too late' if gap < low else 'too early')
  return None


def judge(gramps, fs, role=None, anchor_birth_year=None, family=0, family_text=''):
  """
  gramps, fs: matching.PersonSummary. role: what fs is of the anchor person
  (born anchor_birth_year). family: family evidence, explained by family_text.
  -> Evidence
  """
  result = matching.compare(gramps, fs)
  evidence = Evidence(score=result.score, reasons=list(result.reasons),
                      conflicts=list(result.conflicts))
  evidence.dated = (_year_agrees(gramps.birth_year, fs.birth_year)
                    or _year_agrees(gramps.death_year, fs.death_year))
  birth = gramps.birth_year if gramps.birth_year is not None else fs.birth_year
  problem = generation_problem(role, birth, anchor_birth_year)
  if problem:
    evidence.conflicts.append(problem)
  evidence.family = family
  if family > 0:
    evidence.reasons.append(family_text or 'family')
    evidence.score = min(100, evidence.score + 5)
  elif family < 0:
    evidence.conflicts.append(family_text or 'family linked elsewhere')
  return evidence


__all__ = ['Evidence', 'judge', 'generation_problem', 'DATED_GAP', 'CERTAIN_SCORE']
