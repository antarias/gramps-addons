#
# FamilySearch Sync - a Gramps addon for the FamilySearch Family Tree
#
# Copyright © 2026 Antonio Arias
# Based on PersonFS, Copyright © 2022 Jean Michault
# License «GPL-3.0-or-later»
#
"""
Neutral model shared by the FamilySearch side and the Gramps side.

Plain dataclasses, no Gramps and no network. Both readers (fsclient.parse and
gramps_adapter.reader) build a PersonView, and the comparison engine only
sees PersonViews.

Relatives are explicit per person: a PersonView lists its own parent
families and spouse families, each with Relative summaries. Nothing is
looked up in a global index.
"""
import re
from urllib.parse import unquote_plus
from dataclasses import dataclass, field
from typing import List, Optional

MALE, FEMALE = 'M', 'F'

# GEDCOM X fact types used by the comparison
BIRTH = 'http://gedcomx.org/Birth'
BAPTISM = 'http://gedcomx.org/Baptism'
CHRISTENING = 'http://gedcomx.org/Christening'
DEATH = 'http://gedcomx.org/Death'
BURIAL = 'http://gedcomx.org/Burial'
MARRIAGE = 'http://gedcomx.org/Marriage'
VITAL_TYPES = (BIRTH, BAPTISM, CHRISTENING, DEATH, BURIAL)

# custom FamilySearch types ('data:,…') that mean a standard type
CUSTOM_FACT_TYPES = {
  'baptism': BAPTISM, 'bautismo': BAPTISM,
  'christening': CHRISTENING,
  'birth': BIRTH, 'death': DEATH, 'burial': BURIAL,
  'marriage': MARRIAGE, 'marr': MARRIAGE, 'matrimonio': MARRIAGE,
  'profession': 'http://gedcomx.org/Occupation',
  'occupation': 'http://gedcomx.org/Occupation',
  'residence': 'http://gedcomx.org/Residence',
  'census': 'http://gedcomx.org/Census',
}


def fact_type(raw):
  """ canonical type: standard URIs as they are, known custom types mapped """
  raw = raw or ''
  if raw.startswith('data:,'):
    label = unquote_plus(raw[6:]).strip()
    if label.startswith('http://gedcomx.org/'):
      return label
    return CUSTOM_FACT_TYPES.get(label.casefold(), 'data:,' + label)
  return raw


@dataclass
class Date:
  """ a date as FamilySearch or Gramps shows it, plus what can be compared """
  original: str = ''            # as typed
  formal: str = ''              # GEDCOM X formal date ('+1815-03-02', 'A+1815', '/+1820')
  year: Optional[int] = None    # first year, for comparison
  approximate: bool = False

  def __bool__(self):
    return bool(self.original or self.formal or self.year)

  def __str__(self):
    return self.original or self.formal or (str(self.year) if self.year else '')

  @classmethod
  def from_formal(cls, formal, original=''):
    """ Date from a GEDCOM X formal date (the year is the first one in it) """
    formal = formal or ''
    year = None
    match = re.search(r'([+-])(\d{1,4})', formal)
    if match:
      year = int(match.group(2)) * (-1 if match.group(1) == '-' else 1) or None
    elif original:
      match = re.search(r'\b(\d{3,4})\b', original)
      if match:
        year = int(match.group(1))
    return cls(original=original or '', formal=formal, year=year,
               approximate=formal.startswith('A'))


@dataclass
class Fact:
  """ an event or fact of a person or a couple """
  type: str                     # GEDCOM X type URI, or 'data:,<custom>'
  date: Date = field(default_factory=Date)
  place: str = ''               # place as written
  value: str = ''               # description / value
  id: Optional[str] = None      # FamilySearch fact id (on the Gramps side: the one linked)
  handle: Optional[str] = None  # Gramps event handle
  # FamilySearch place description id (FamilySearch side only)
  place_id: Optional[str] = field(default=None, compare=False)

  @property
  def label(self):
    """ short human name of the type ('Birth', 'Municipal Census') """
    if self.type.startswith('data:,'):
      return unquote_plus(self.type[6:])
    return self.type.rstrip('/').rsplit('/', 1)[-1]


@dataclass
class Name:
  given: str = ''
  surnames: List[str] = field(default_factory=list)   # kept separate on the Gramps side
  type: str = ''                # GEDCOM X name type URI
  preferred: bool = False
  full_text: str = ''
  id: Optional[str] = None

  @property
  def surname(self):
    """ all the surnames as one string ('García López') """
    return ' '.join(s for s in self.surnames if s)

  def __str__(self):
    if self.surname or self.given:
      return '%s, %s' % (self.surname, self.given)
    return self.full_text


@dataclass
class Relative:
  """ short summary of a relative, enough to show it and to compare links """
  fsid: Optional[str] = None    # FamilySearch id (Gramps side: _FSFTID, None if not linked)
  name: Optional[Name] = None
  gender: Optional[str] = None
  birth_year: Optional[int] = None
  death_year: Optional[int] = None
  handle: Optional[str] = None  # Gramps handle

  def __str__(self):
    years = '%s-%s' % (self.birth_year or '', self.death_year or '')
    label = str(self.name) if self.name else ''
    if self.fsid:
      label += ' [%s]' % self.fsid
    return '%s (%s)' % (label, years) if years != '-' else label


@dataclass
class ParentFamily:
  """ the parents of a person in one child-and-parents relationship / family """
  father: Optional[Relative] = None
  mother: Optional[Relative] = None
  id: Optional[str] = None       # FamilySearch relationship id or Gramps family handle


@dataclass
class SpouseFamily:
  """ a couple of the person, with its facts and its children """
  spouse: Optional[Relative] = None
  facts: List[Fact] = field(default_factory=list)
  children: List[Relative] = field(default_factory=list)
  id: Optional[str] = None       # FamilySearch couple relationship id or Gramps family handle


@dataclass
class FsSource:
  """ a source attached to a person in FamilySearch (a source description) """
  id: str                         # source description id
  title: str = ''                 # 'Julia … in entry for …, "Spain, Baptisms, 1502-1940"'
  citation: str = ''              # the citation text FamilySearch writes
  url: str = ''                   # the record or page (about)
  date: Date = field(default_factory=Date)
  place: str = ''
  notes: str = ''
  collection: str = ''            # FamilySearch collection number, '' if none
  collection_title: str = ''      # 'España, bautismos, 1502-1940' (from the citation)
  resource_type: str = ''         # FSREADONLY (records), DEFAULT (user), LEGACY, IGI…
  tags: List[str] = field(default_factory=list)   # GEDCOM X types the source supports


@dataclass
class RecordHint:
  """ a historical record FamilySearch suggests for a person (title and confidence only) """
  url: str
  collection_title: str = ''
  confidence: int = 0             # 1-5


@dataclass
class PersonView:
  """ a person with its own relatives, from FamilySearch or from Gramps """
  id: Optional[str] = None       # FamilySearch id (Gramps side: _FSFTID)
  handle: Optional[str] = None   # Gramps handle
  gramps_id: Optional[str] = None
  gender: Optional[str] = None   # MALE, FEMALE or None
  living: Optional[bool] = None
  names: List[Name] = field(default_factory=list)   # preferred / primary first
  facts: List[Fact] = field(default_factory=list)
  parent_families: List[ParentFamily] = field(default_factory=list)
  spouse_families: List[SpouseFamily] = field(default_factory=list)
  # FamilySearch hints: True / False, or None when they could not be read
  has_duplicates: Optional[bool] = None
  has_record_hints: Optional[bool] = None
  duplicates: List['Relative'] = field(default_factory=list)   # the possible duplicates
  sources: Optional[List[FsSource]] = None   # None: not downloaded
  record_hints: List[RecordHint] = field(default_factory=list)
  forwarded_from: Optional[str] = None   # old id when FamilySearch merged the person
  last_modified: Optional[int] = None    # FamilySearch Last-Modified, Unix seconds

  @property
  def name(self):
    return self.names[0] if self.names else None

  def facts_of(self, *types):
    return [f for f in self.facts if f.type in types]

  def year(self, *types):
    """ first known year of the first fact of these types """
    for fact_type in types:
      for fact in self.facts_of(fact_type):
        if fact.date.year:
          return fact.date.year
    return None

  def summary(self):
    """ Relative summary of this person """
    return Relative(fsid=self.id, name=self.name, gender=self.gender,
                    birth_year=self.year(BIRTH, CHRISTENING, BAPTISM),
                    death_year=self.year(DEATH, BURIAL), handle=self.handle)

  def parent_ids(self):
    return {r.fsid for f in self.parent_families
            for r in (f.father, f.mother) if r and r.fsid}

  def spouse_ids(self):
    return {f.spouse.fsid for f in self.spouse_families if f.spouse and f.spouse.fsid}

  def child_ids(self):
    return {c.fsid for f in self.spouse_families for c in f.children if c.fsid}
