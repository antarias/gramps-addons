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

# the order of the FamilySearch tags on a person, least important first: the
# Pedigree view (Show tags) colours a box with the last coloured tag, and the
# FamilySearch tags go after the user's own ones
PRIORITY = ('FS_Konf', 'FS_Identa', 'FS_Dok', 'FS_Dup', 'FS_Gramps', 'FS_FS', 'FS_Nomo',
            'FS_Fakto', 'FS_Familio', 'FS_Gepatro', 'FS_Esenco')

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


def ordered(keys):
  """ tag keys (None: not a FamilySearch tag) -> their positions, in PRIORITY order
  after the others (which keep their order) """
  others = [i for i, key in enumerate(keys) if key not in PRIORITY]
  ours = sorted((i for i, key in enumerate(keys) if key in PRIORITY),
                key=lambda i: PRIORITY.index(keys[i]))
  return others + ours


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


def change_tags(status, identical, gramps_changed, fs_changed, now):
  """
  update a status (gramps_adapter.status.Status or anything with the same
  fields) after a comparison, as PersonFS did, and return the change tags:
  {'FS_Gramps': …, 'FS_FS': …} with True / False / None (unknown, keep).

  status.matched is the time of the last comparison in which the person
  matched FamilySearch. A person that matches now gets matched = now. The
  change tags say whether Gramps (gramps_changed) or FamilySearch
  (fs_changed, None if unknown) changed the person after that time.
  """
  status.compared = now
  if identical and (not status.matched
                    or (gramps_changed or 0) > status.matched
                    or (fs_changed or 0) > status.matched):
    status.matched = now
  in_gramps = bool(status.matched and (gramps_changed or 0) > status.matched)
  if fs_changed is None:
    in_fs = None
  else:
    in_fs = bool(status.matched and fs_changed > status.matched)
  status.gramps_modified = gramps_changed
  if fs_changed is not None:
    status.fs_modified = fs_changed
  return {'FS_Gramps': in_gramps, 'FS_FS': in_fs}


def apply(current, computed):
  """ the set of tag keys after applying tags_for() to the current keys """
  keys = set(current)
  for key, value in computed.items():
    if value is True:
      keys.add(key)
    elif value is False:
      keys.discard(key)
  return keys
