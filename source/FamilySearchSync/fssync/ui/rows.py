#
# FamilySearch Sync - Copyright © 2026 Antonio Arias - GPL-3.0-or-later
#
"""
What the gramplet shows, without GTK: the differences of one person
grouped by section, each group with its worst colour, plus the
FamilySearch hints. Kept apart from the widgets so it can be tested.
"""
from dataclasses import dataclass, field
from typing import List, Optional

from ..compare import (GREEN, YELLOW, DARK_YELLOW, ORANGE, RED,
                       ESSENTIALS, NAMES, PARENTS, FAMILY, FACTS)

SECTION_ORDER = (ESSENTIALS, NAMES, PARENTS, FAMILY, FACTS)
SECTION_LABELS = {
    ESSENTIALS: 'Essentials',
    NAMES: 'Other names',
    PARENTS: 'Parents',
    FAMILY: 'Spouses and children',
    FACTS: 'Other events',
}
# worst first
SEVERITY = {RED: 4, ORANGE: 3, DARK_YELLOW: 2, YELLOW: 1, GREEN: 0}
# readable on light and dark themes
COLOURS = {GREEN: '#7cc47c', YELLOW: '#f0dc5a', DARK_YELLOW: '#c8b400',
           ORANGE: '#f2a03d', RED: '#e05a5a'}


@dataclass
class Row:
  field: str
  gramps: str
  fs: str
  colour: str
  difference: object = None      # the compare.Difference of the row


@dataclass
class Group:
  section: str
  label: str
  colour: str
  rows: List[Row] = field(default_factory=list)


def worst(colours):
  colours = [c for c in colours if c in SEVERITY]
  return max(colours, key=SEVERITY.get) if colours else GREEN


def group(differences, translate=lambda text: text):
  """ differences -> [Group] in section order, keeping the engine's row order """
  by_section = {}
  for difference in differences:
    by_section.setdefault(difference.section, []).append(
        Row(difference.field, difference.gramps, difference.fs, difference.colour,
            difference))
  groups = []
  for section in SECTION_ORDER + tuple(s for s in by_section if s not in SECTION_ORDER):
    rows = by_section.get(section)
    if rows:
      groups.append(Group(section, translate(SECTION_LABELS.get(section, section)),
                          worst(r.colour for r in rows), rows))
  return groups


def hint_text(value, yes, no):
  """ text of a FamilySearch hint: True, False or None (could not be read) """
  if value is None:
    return None
  return yes if value else no


def differing_sections(groups):
  """ labels of the sections with a contradiction or a difference (red/orange) """
  return [g.label for g in groups if g.colour in (RED, ORANGE)]


def relative_text(relative):
  """ 'Surname, Given (1820-1890)' of a model.Relative """
  if relative is None:
    return ''
  text = str(relative.name) if relative.name else (relative.fsid or '?')
  if relative.birth_year or relative.death_year:
    text += ' (%s-%s)' % (relative.birth_year or '', relative.death_year or '')
  return text
