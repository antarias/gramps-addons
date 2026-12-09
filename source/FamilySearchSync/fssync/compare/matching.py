#
# FamilySearch Sync - copied unchanged from PersonFS matching.py
#
# Copyright © 2026
# License «GPL-3.0-or-later»
#
# This program is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation; either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# GNU General Public License for more details.
#
"""
Name/date similarity used to propose links between a Gramps person and a
FamilySearch person.

This module has no Gramps or gedcomx dependency so it can be unit-tested
on its own. It is tuned for Iberian naming (two surnames, particles,
abbreviated surnames such as "Arias G. Piñero", spelling variants such as
Pavón/Pabón or Hidalgo/Ydalgo) but works for other naming systems too.
"""

import difflib
import re
import unicodedata
from dataclasses import dataclass, field
from typing import List, Optional

# particles ignored when comparing names
PARTICLES = {
  'de', 'del', 'la', 'las', 'los', 'el', 'y', 'i', 'e',
  'da', 'das', 'do', 'dos', 'di', 'du', 'des', 'le',
  'van', 'von', 'der', 'den', 'ten', 'ter',
}

# common abbreviations of given names in old records
GIVEN_NAME_ABBREVIATIONS = {
  'ma': 'maria', 'mª': 'maria', 'm': 'maria',
  'fco': 'francisco', 'fca': 'francisca',
  'jph': 'jose', 'jos': 'jose',
  'ant': 'antonio', 'antº': 'antonio',
  'mel': 'manuel', 'mnl': 'manuel',
  'ygn': 'ignacio', 'ign': 'ignacio',
}

HIGH_THRESHOLD = 80     # high confidence
MEDIUM_THRESHOLD = 60   # medium confidence


@dataclass
class PersonSummary:
  """ minimal description of a person for comparison """
  given: str = ''                 # given name(s)
  surname: str = ''               # surname(s), as one string
  sex: Optional[str] = None       # 'M', 'F' or None
  birth_year: Optional[int] = None
  death_year: Optional[int] = None


@dataclass
class MatchResult:
  """ result of a comparison """
  score: int = 0                                   # 0..100
  reasons: List[str] = field(default_factory=list)
  conflicts: List[str] = field(default_factory=list)

  @property
  def level(self):
    if self.score >= HIGH_THRESHOLD:
      return 'high'
    if self.score >= MEDIUM_THRESHOLD:
      return 'medium'
    return 'low'


def _strip_accents(text):
  text = text.replace('ª', 'a').replace('º', 'o')
  text = unicodedata.normalize('NFKD', text)
  return ''.join(c for c in text if not unicodedata.combining(c))


def _phonetic_key(word):
  """ crude phonetic key, tolerant to old Spanish/Portuguese spelling """
  word = word.replace('ph', 'f').replace('th', 't')
  if word.startswith('h'):
    word = word[1:]
  word = re.sub(r'([^cs])h', r'\1', word)
  word = word.replace('v', 'b').replace('y', 'i').replace('z', 'c')
  word = word.replace('ç', 'c').replace('w', 'u')
  # old spelling drops the silent u: Migel = Miguel, Gerra = Guerra
  word = re.sub(r'gu([ei])', r'g\1', word)
  word = re.sub(r'g([ei])', r'j\1', word)
  word = re.sub(r'(.)\1+', r'\1', word)
  return word


@dataclass
class _Word:
  key: str
  abbreviated: bool


def split_name(name, is_given=False):
  """ split a name into normalised words; abbreviations are flagged """
  if not name:
    return []
  name = name.lower().replace('mª', 'mª ')
  words = []
  for word in re.split(r'[\s\-/,]+', name):
    if not word:
      continue
    abbreviated = word.endswith('.') or word.endswith('ª')
    word = word.strip('.()[]"\'')
    if is_given and word in GIVEN_NAME_ABBREVIATIONS:
      word = GIVEN_NAME_ABBREVIATIONS[word]
      abbreviated = False
    word = _strip_accents(word)
    word = re.sub(r'[^a-z]', '', word)
    if not word or word in PARTICLES:
      continue
    if len(word) == 1:
      abbreviated = True
    words.append(_Word(_phonetic_key(word), abbreviated))
  return words


def _word_similarity(a, b):
  if a.key == b.key:
    return 1.0
  if a.abbreviated and b.key.startswith(a.key):
    return 0.8
  if b.abbreviated and a.key.startswith(b.key):
    return 0.8
  if a.abbreviated or b.abbreviated:
    return 0.0
  ratio = difflib.SequenceMatcher(None, a.key, b.key).ratio()
  return ratio if ratio >= 0.75 else 0.0


def name_similarity(a, b, is_given=False):
  """
  similarity 0..1 between two names, or None if one is empty. Every word of
  the shorter name must find a partner in the longer one (so "Antonio" ~
  "Antonio María", and "Arias G. Piñero" ~ "Arias González Piñero").
  """
  words_a = split_name(a, is_given)
  words_b = split_name(b, is_given)
  if not words_a or not words_b:
    return None
  first_a, first_b = words_a[0], words_b[0]
  if len(words_a) > len(words_b):
    words_a, words_b = words_b, words_a
  used = set()
  total = 0.0
  for word in words_a:
    best, best_index = 0.0, None
    for index, other in enumerate(words_b):
      if index in used:
        continue
      similarity = _word_similarity(word, other)
      if similarity > best:
        best, best_index = similarity, index
    if best_index is not None:
      used.add(best_index)
    total += best
  result = total / len(words_a)
  # the first given name carries most of the identity
  if is_given and _word_similarity(first_a, first_b) == 0:
    result *= 0.6
  return result


def _year_similarity(a, b):
  if a is None or b is None:
    return None
  gap = abs(a - b)
  if gap == 0:
    return 1.0
  if gap <= 2:
    return 0.9
  if gap <= 5:
    return 0.6
  if gap <= 10:
    return 0.3
  return 0.0


def compare(gramps_person, fs_person):
  """ compare a Gramps person with a FamilySearch person -> MatchResult """
  result = MatchResult()
  if gramps_person.sex and fs_person.sex and gramps_person.sex != fs_person.sex:
    result.conflicts.append('sex')
    return result

  given = name_similarity(gramps_person.given, fs_person.given, is_given=True)
  surname = name_similarity(gramps_person.surname, fs_person.surname)

  parts = []   # (weight, value)
  for label, weight, value in (('given name', 0.45, given), ('surname', 0.35, surname)):
    if value is None:
      continue
    parts.append((weight, value))
    if value >= 0.95:
      result.reasons.append(label)
    elif value < 0.5:
      result.conflicts.append(label)

  years = []
  for label, a, b in (('birth', gramps_person.birth_year, fs_person.birth_year),
                      ('death', gramps_person.death_year, fs_person.death_year)):
    similarity = _year_similarity(a, b)
    if similarity is None:
      continue
    years.append(similarity)
    if similarity >= 0.9:
      result.reasons.append(label)
    elif similarity <= 0.3:
      result.conflicts.append('%s (%d ≠ %d)' % (label, a, b))
  # no comparable year: neutral, but not rewarded
  parts.append((0.20, sum(years) / len(years) if years else 0.5))

  total_weight = sum(weight for weight, _value in parts)
  score = 100 * sum(weight * value for weight, value in parts) / total_weight
  # a clear birth-year conflict caps the score
  if (gramps_person.birth_year and fs_person.birth_year
      and abs(gramps_person.birth_year - fs_person.birth_year) > 15):
    score = min(score, MEDIUM_THRESHOLD - 10)
  result.score = int(round(score))
  return result


#------------------------------------------------------------------------
# colours for the "FamilySearch: Compare" tool and the gramplet
#------------------------------------------------------------------------

# a difference shown in "red" is a real disagreement and tags the person;
# "yellow" is the same data written differently (spelling, abbreviation,
# a second given name or surname missing on one side) and does not
GREEN, YELLOW, RED = 'green', 'yellow', 'red'
SIMILAR_NAME = 0.8      # name_similarity from which two names are the same
CLOSE_YEARS = 2         # years apart still considered the same date


def _normalise(text):
  return ' '.join((text or '').split()).casefold()


def name_colour(gramps_given, gramps_surname, fs_given, fs_surname):
  """
  colour of the comparison of a Gramps name with a FamilySearch name:
  GREEN identical, YELLOW written differently, RED different names.
  """
  if (_normalise(gramps_given) == _normalise(fs_given)
      and _normalise(gramps_surname) == _normalise(fs_surname)):
    return GREEN
  similarities = [s for s in (name_similarity(gramps_given, fs_given, True),
                              name_similarity(gramps_surname, fs_surname))
                  if s is not None]
  if similarities and min(similarities) >= SIMILAR_NAME:
    return YELLOW
  if not similarities:
    # each side has a different half of the name: nothing to contradict
    return YELLOW
  return RED


def year_colour(gramps_year, fs_year):
  """
  colour of the comparison of two years (None when unknown): GREEN equal,
  YELLOW close or known on one side only, RED far apart, None if both unknown.
  """
  if not gramps_year and not fs_year:
    return None
  if not gramps_year or not fs_year:
    return YELLOW
  gap = abs(gramps_year - fs_year)
  if gap == 0:
    return GREEN
  if gap <= CLOSE_YEARS:
    return YELLOW
  return RED
