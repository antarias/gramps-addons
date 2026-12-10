#
# FamilySearch Sync - a Gramps addon for the FamilySearch Family Tree
#
# Copyright © 2026 Antonio Arias
# License «GPL-3.0-or-later»
#
"""
Where a place written as text ('Robladillo, Valladolid, Castilla y León,
España') goes in the place hierarchy of Gramps, without Gramps: which
existing place is the deepest one already there, and which levels have to
be created under it.

The levels are walked from the top (the country). A level is looked for
among the places enclosed by the last one found, up to two levels down, so
an extra level in Gramps (a region FamilySearch does not write) does not
matter. A level missing in Gramps is skipped when the next one is a direct
child of the last place found; otherwise it and the levels under it are
created. Names are compared without case or accents, and country names in
English or Spanish are the same (equivalence.COUNTRIES).
"""
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from .equivalence import COUNTRIES, fold

MAX_DEPTH = 2     # how far below the last place found a level is looked for


def place_key(text):
  """ 'España' and 'Spain' -> 'espana' """
  key = fold(text)
  return COUNTRIES.get(key, key)


def split_levels(text):
  """ 'Robladillo, Valladolid, España' -> ['España', 'Valladolid', 'Robladillo'] (top first) """
  return [level.strip() for level in reversed((text or '').split(',')) if level.strip()]


@dataclass
class PlaceNode:
  """ what the planner needs of a Gramps place """
  handle: str
  names: set = field(default_factory=set)        # place_key of every name
  parents: Tuple[str, ...] = ()                   # handles of the enclosing places
  type: str = ''


@dataclass
class PlacePlan:
  parent: Optional[str]          # deepest existing place (None: create from the top)
  create: List[str]              # levels to create under it, top first
  top_level: bool = False        # the first level to create is the top one (a country)


class PlaceIndex:
  """ the Gramps places as a tree, to plan where a place text goes """

  def __init__(self, nodes):
    self.nodes: Dict[str, PlaceNode] = {node.handle: node for node in nodes}
    self.children: Dict[Optional[str], List[str]] = {}
    for node in self.nodes.values():
      parents = [p for p in node.parents if p in self.nodes] or [None]
      for parent in parents:
        self.children.setdefault(parent, []).append(node.handle)

  def find(self, level, under, max_depth=MAX_DEPTH):
    """ the shallowest place named level enclosed by under (None: the top), or None """
    key = place_key(level)
    seen = set()
    current = list(self.children.get(under, ()))
    for _depth in range(max_depth):
      following = []
      for handle in current:
        if handle in seen:
          continue
        seen.add(handle)
        if key in self.nodes[handle].names:
          return handle
        following.extend(self.children.get(handle, ()))
      current = following
    return None

  def plan(self, text):
    levels = split_levels(text)
    current, index = None, 0
    while index < len(levels):
      found = self.find(levels[index], current)
      if found:
        current, index = found, index + 1
        continue
      # this level is not in Gramps: skip it if the next one is right under the current place
      later = next((j for j in range(index + 1, len(levels))
                    if self.find(levels[j], current, max_depth=1)), None)
      if later is None:
        return PlacePlan(current, levels[index:], top_level=current is None and index == 0)
      index = later
    return PlacePlan(current, [])

  def sibling_type(self, parent):
    """ the most common type of the places under parent, '' if none """
    counts = {}
    for handle in self.children.get(parent, ()):
      kind = self.nodes[handle].type
      if kind:
        counts[kind] = counts.get(kind, 0) + 1
    return max(counts, key=counts.get) if counts else ''
