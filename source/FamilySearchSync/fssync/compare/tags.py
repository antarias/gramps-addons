#
# FamilySearch Sync - Copyright © 2026 Antonio Arias
# Tag names from PersonFS fs_db.py, Copyright © 2022 Jean Michault
# License «GPL-3.0-or-later»
#
"""
Differences -> status tags. Keys are the PersonFS keys (stored in existing
trees through the tag names below); names are what the user sees.
"""
from . import engine

TAG_NAMES = {
  'FS_Identa': 'FS_Same',
  'FS_Konf': 'FS_Confirmed',
  'FS_Esenco': 'FS_Essentials',
  'FS_Nomo': 'FS_Names',
  'FS_Gepatro': 'FS_Parents',
  'FS_Familio': 'FS_Family',
  'FS_Fakto': 'FS_Facts',
  'FS_Dup': 'FS_Duplicates',
  'FS_Dok': 'FS_Records',
  'FS_Gramps': 'FS_ChangedInGramps',
  'FS_FS': 'FS_ChangedInFS',
}
TAG_COLOURS = {
  'FS_Identa': 'green', 'FS_Konf': 'green', 'FS_Gramps': 'yellow', 'FS_FS': 'yellow',
}

SECTION_TAGS = {
  engine.ESSENTIALS: 'FS_Esenco',
  engine.NAMES: 'FS_Nomo',
  engine.PARENTS: 'FS_Gepatro',
  engine.FAMILY: 'FS_Familio',
  engine.FACTS: 'FS_Fakto',
}
CONTRADICTION_TAGS = tuple(SECTION_TAGS.values())


def tag_name(key):
  """ name in Gramps of the tag with this key """
  return TAG_NAMES.get(key, key)


def tag_key(name):
  """ key of a tag name (old Esperanto names are their own key) """
  for key, value in TAG_NAMES.items():
    if name in (key, value):
      return key
  return None


def tags_for(differences, has_duplicates=None, has_record_hints=None):
  """
  key -> True (set), False (remove) or None (unknown: keep the current tag)
  for the comparison tags. Only red and orange rows set a tag; FS_Identa is
  set when no contradiction tag is.
  """
  result = {key: False for key in CONTRADICTION_TAGS}
  for difference in differences:
    if difference.colour in (engine.RED, engine.ORANGE):
      result[SECTION_TAGS[difference.section]] = True
  result['FS_Identa'] = not any(result[key] for key in CONTRADICTION_TAGS)
  result['FS_Dup'] = has_duplicates
  result['FS_Dok'] = has_record_hints
  return result


def apply(current, computed):
  """ the set of tag keys after applying tags_for() to the current keys """
  keys = set(current)
  for key, value in computed.items():
    if value is True:
      keys.add(key)
    elif value is False:
      keys.discard(key)
  return keys
