#
# FamilySearch Sync - Copyright © 2026 Antonio Arias
# Based on PersonFS utila.py and fs_db.py, Copyright © 2022 Jean Michault
# License «GPL-3.0-or-later»
#
"""
Small writes to the Gramps database. Rules:

- each function changes one thing and only what it is asked to change;
- nothing is dropped: names and events are added, never replaced, and a
  date or place that is overwritten is kept in a note on the event;
- every function takes an optional transaction; without one it opens its
  own, so a caller can group several writes in one undoable step;
- changing only tags or links keeps the person's "last changed" time, so
  that the comparison does not see a Gramps change where there is none.
"""
from contextlib import contextmanager

from gramps.gen.db import DbTxn
from gramps.gen.lib import (Attribute, ChildRef, Date as GrampsDate, Event, EventRef,
                            EventRoleType, Family,
                            Name as GrampsName, NameType, Note, NoteType, Person, Place, PlaceName,
                            PlaceRef, PlaceType,
                            StyledText, Surname, Tag, Url, UrlType)

from .. import model
from ..compare.equivalence import COUNTRIES
from ..compare.places import PlaceIndex, PlaceNode, place_key
from ..compare.tags import TAG_NAMES, TAG_COLOURS, CONTRADICTION_TAGS, ordered, tag_key
from .fact_types import to_gramps
from .reader import FSID_ATTRIBUTE, get_fsid
from .status import StatusStore

TITLE = 'FamilySearch'
NAME_TYPES = {
  'http://gedcomx.org/BirthName': NameType.BIRTH,
  'http://gedcomx.org/MarriedName': NameType.MARRIED,
  'http://gedcomx.org/AlsoKnownAs': NameType.AKA,
}
STATUS_TAGS = tuple(TAG_NAMES)


class WouldLoseData(Exception):
  """ the write would overwrite Gramps data and the caller did not allow it """


@contextmanager
def transaction(db, title=TITLE, txn=None):
  """ the caller's transaction, or a new one committed at the end """
  if txn is not None:
    yield txn
    return
  with DbTxn(title, db) as new:
    yield new


# ----------------------------------------------------------------------
# links (_FSFTID)
# ----------------------------------------------------------------------

def _set_fsid(obj, fsid):
  """ set the _FSFTID attribute of obj; True if it changed """
  for attribute in obj.get_attribute_list():
    if attribute.get_type() == FSID_ATTRIBUTE:
      if attribute.get_value() == fsid:
        return False
      attribute.set_value(fsid)
      return True
  attribute = Attribute()
  attribute.set_type(FSID_ATTRIBUTE)
  attribute.set_value(fsid)
  obj.add_attribute(attribute)
  return True


def link_person(db, handle, fsid, txn=None):
  """ link a Gramps person to a FamilySearch id (also after a merge in FS) """
  if not fsid:
    raise ValueError('no FamilySearch id')
  person = db.get_person_from_handle(handle)
  if not _set_fsid(person, fsid):
    return False
  with transaction(db, 'FamilySearch: link', txn) as t:
    db.commit_person(person, t, person.get_change_time())
    store = StatusStore(db)
    status = store.get(handle)
    if status.fsid != fsid:
      status.fsid = fsid
      store.put(status)
  return True


def unlink_person(db, handle, txn=None):
  """
  remove the link of a Gramps person: the _FSFTID attribute, the status
  tags and the status row (they describe a comparison that no longer applies)
  """
  person = db.get_person_from_handle(handle)
  before = len(person.get_attribute_list())
  person.set_attribute_list([a for a in person.get_attribute_list()
                             if a.get_type() != FSID_ATTRIBUTE])
  tag_handles = {h for h in (_tag_handle(db, key) for key in STATUS_TAGS) if h}
  tags_before = set(person.get_tag_list())
  person.set_tag_list([h for h in person.get_tag_list() if h not in tag_handles])
  changed = (before != len(person.get_attribute_list())
             or tags_before != set(person.get_tag_list()))
  with transaction(db, 'FamilySearch: unlink', txn) as t:
    if changed:
      db.commit_person(person, t, person.get_change_time())
    StatusStore(db).delete(handle)
  return changed


def link_event(db, event_handle, fact_id, txn=None):
  """ remember which FamilySearch fact a Gramps event is """
  event = db.get_event_from_handle(event_handle)
  if not fact_id or not _set_fsid(event, fact_id):
    return False
  with transaction(db, 'FamilySearch: link event', txn) as t:
    db.commit_event(event, t, event.get_change_time())
  return True


# ----------------------------------------------------------------------
# tags
# ----------------------------------------------------------------------

def _tag_handle(db, key):
  tag = db.get_tag_from_name(TAG_NAMES[key])
  return tag.get_handle() if tag else None


def ensure_tags(db, txn=None):
  """
  create the status tags that are missing; tags with the old Esperanto name
  (FS_Esenco…) are renamed, so the persons keep them. -> {key: handle}
  """
  result = {}
  with transaction(db, 'FamilySearch: tags', txn) as t:
    for key, name in TAG_NAMES.items():
      tag = db.get_tag_from_name(name)
      if tag is None:
        tag = db.get_tag_from_name(key)          # older PersonFS
        if tag is not None:
          tag.set_name(name)
          db.commit_tag(tag, t)
      if tag is None:
        tag = Tag()
        tag.set_name(name)
        tag.set_color(TAG_COLOURS.get(key, 'red'))
        db.add_tag(tag, t)
      result[key] = tag.get_handle()
  return result


def current_tags(db, person):
  """ status tag keys the person has """
  keys = set()
  for key in STATUS_TAGS:
    handle = _tag_handle(db, key)
    if handle and handle in person.get_tag_list():
      keys.add(key)
  return keys


def set_tags(db, handle, computed, txn=None):
  """
  computed: {key: True (set) / False (remove) / None (keep)}, as given by
  compare.tags_for(). Writes only if something changes. -> True if changed
  """
  person = db.get_person_from_handle(handle)
  tags = list(person.get_tag_list())
  wanted = [(key, value) for key, value in computed.items() if value is not None]
  with transaction(db, 'FamilySearch: tags', txn) as t:
    handles = ensure_tags(db, t) if any(v for _k, v in wanted) else {
        key: _tag_handle(db, key) for key, _v in wanted}
    for key, value in wanted:
      tag = handles.get(key)
      if tag is None:
        continue
      if value and tag not in tags:
        tags.append(tag)
      elif not value and tag in tags:
        tags.remove(tag)
    keys = [tag_key(db.get_tag_from_handle(h).get_name()) for h in tags]
    tags = [tags[i] for i in ordered(keys)]
    if tags == list(person.get_tag_list()):
      return False
    person.set_tag_list(tags)
    db.commit_person(person, t, person.get_change_time())
  return True


def has_contradiction_tag(db, person):
  return bool(current_tags(db, person) & set(CONTRADICTION_TAGS))


# ----------------------------------------------------------------------
# data copied from FamilySearch: added, never replacing
# ----------------------------------------------------------------------

def to_gramps_date(date):
  """ model.Date -> Gramps Date (None if empty); text-only if not regular """
  if date is None or not date:
    return None
  result = GrampsDate()
  result.set_calendar(GrampsDate.CAL_GREGORIAN)
  formal = (date.formal or '').strip()
  if not formal:
    if date.original:
      result.set_text_value(date.original)
      return result
    return None
  approximate = formal.startswith('A')
  formal = formal.lstrip('A')
  first, slash, last = formal.partition('/')

  def ymd(text):
    text = text.strip()
    if not text:
      return 0, 0, 0
    sign = -1 if text.startswith('-') else 1
    parts = [int(p) for p in text.lstrip('+-').split('T')[0].split('-') if p.isdigit()]
    parts += [0, 0, 0]
    return sign * parts[0], parts[1], parts[2]

  y1, m1, d1 = ymd(first)
  y2, m2, d2 = ymd(last)
  if slash and y1 and y2:
    modifier = GrampsDate.MOD_RANGE
    value = (d1, m1, y1, False, d2, m2, y2, False)
  elif slash and y1:
    modifier = GrampsDate.MOD_AFTER
    value = (d1, m1, y1, False)
  elif slash and y2:
    modifier = GrampsDate.MOD_BEFORE
    value = (d2, m2, y2, False)
  elif y1:
    modifier = GrampsDate.MOD_ABOUT if approximate else GrampsDate.MOD_NONE
    value = (d1, m1, y1, False)
  else:
    result.set_text_value(date.original or formal)
    return result
  if approximate and modifier != GrampsDate.MOD_RANGE:
    modifier = GrampsDate.MOD_ABOUT if modifier == GrampsDate.MOD_NONE else modifier
  result.set(quality=GrampsDate.QUAL_NONE, modifier=modifier,
             calendar=GrampsDate.CAL_GREGORIAN, value=value)
  return result


def find_place(db, text):
  """ handle of the place whose name or title is text, or None """
  text = (text or '').strip()
  if not text:
    return None
  try:
    from gramps.gen.display.place import displayer
  except Exception:              # pragma: no cover
    displayer = None
  for place in db.iter_places():
    if text in (place.get_name().get_value(), place.get_title()):
      return place.get_handle()
    if displayer is not None:
      try:
        if displayer.display(db, place) == text:
          return place.get_handle()
      except Exception:
        pass
  return None


def _place_index(db):
  """ the Gramps places as a PlaceIndex """
  nodes = []
  for place in db.iter_places():
    names = {place_key(n.get_value()) for n in place.get_all_names() if n.get_value()}
    parents = tuple(ref.ref for ref in place.get_placeref_list())
    nodes.append(PlaceNode(place.get_handle(), names, parents, place.get_type().xml_str()))
  return PlaceIndex(nodes)


def _place_text(db, place):
  """ the full name of a place ('Robladillo, Valladolid, España') """
  try:
    from gramps.gen.display.place import displayer
    text = displayer.display(db, place)
    if text:
      return text
  except Exception:              # pragma: no cover
    pass
  return place.get_title() or place.get_name().get_value()


FS_PLACE_URL = 'https://api.familysearch.org/platform/places/description/%s'


def find_place_by_fsid(db, place_id):
  """ the place with the URL of this FamilySearch place (as PersonFS kept it), or None """
  if not place_id:
    return None
  suffix = '/places/description/%s' % place_id
  for place in db.iter_places():
    for url in place.get_url_list():
      if (url.get_path() or '').split('?')[0].rstrip('/').endswith(suffix):
        return place.get_handle()
  return None


def existing_place(db, text, place_id=None):
  """ the place text names, written as is or found in the hierarchy; None if it is not there """
  handle = find_place_by_fsid(db, place_id) or find_place(db, text)
  if handle or not (text or '').strip():
    return handle
  plan = _place_index(db).plan(text)
  return plan.parent if not plan.create else None


def find_or_add_place(db, text, txn, place_id=None):
  """
  the place text names: a place written as is, or the place found in the
  hierarchy (España > Valladolid > Robladillo); the levels that are not
  there are created, each one enclosed by the one above
  """
  text = (text or '').strip()
  if not text:
    return None
  handle = find_place_by_fsid(db, place_id) or find_place(db, text)
  if handle:
    return handle
  index = _place_index(db)
  plan = index.plan(text)
  parent = plan.parent
  for position, level in enumerate(plan.create):
    kind = ''
    if position == 0:
      if plan.top_level:
        if len(plan.create) > 1 or place_key(level) in COUNTRIES.values():
          kind = 'Country'
      else:
        kind = index.sibling_type(parent)
    place = Place()
    name = PlaceName()
    name.set_value(level)
    place.set_name(name)
    if kind:
      place_type = PlaceType()
      place_type.set_from_xml_str(kind)
      place.set_type(place_type)
    if parent:
      ref = PlaceRef()
      ref.set_reference_handle(parent)
      place.add_placeref(ref)
    if place_id and position == len(plan.create) - 1:
      url = Url()                   # the FamilySearch place, as PersonFS kept it
      url.set_path(FS_PLACE_URL % place_id)
      url.set_type(UrlType('FamilySearch'))
      place.add_url(url)
    db.add_place(place, txn)
    parent = place.get_handle()
  return parent


def _new_event(db, fact, txn):
  event = Event()
  event.set_type(to_gramps(fact.type))
  date = to_gramps_date(fact.date)
  if date is not None:
    event.set_date_object(date)
  if fact.value:
    event.set_description(fact.value)
  place = find_or_add_place(db, fact.place, txn, fact.place_id)
  if place:
    event.set_place_handle(place)
  if fact.id:
    _set_fsid(event, fact.id)
  db.add_event(event, txn)
  return event


def add_event(db, handle, fact, txn=None):
  """ add a FamilySearch fact to a Gramps person as a new event -> event handle """
  with transaction(db, 'FamilySearch: add %s' % fact.label, txn) as t:
    person = db.get_person_from_handle(handle)
    event = _new_event(db, fact, t)
    ref = EventRef()
    ref.set_reference_handle(event.get_handle())
    ref.set_role(EventRoleType.PRIMARY)
    person.add_event_ref(ref)
    kind = model.fact_type(fact.type)
    if kind == model.BIRTH and person.get_birth_ref() is None:
      person.set_birth_ref(ref)
    if kind == model.DEATH and person.get_death_ref() is None:
      person.set_death_ref(ref)
    db.commit_person(person, t)
  return event.get_handle()


def add_family_event(db, family_handle, fact, txn=None):
  """ add a FamilySearch couple fact to a Gramps family -> event handle """
  with transaction(db, 'FamilySearch: add %s' % fact.label, txn) as t:
    family = db.get_family_from_handle(family_handle)
    event = _new_event(db, fact, t)
    ref = EventRef()
    ref.set_reference_handle(event.get_handle())
    ref.set_role(EventRoleType.FAMILY)
    family.add_event_ref(ref)
    db.commit_family(family, t)
  return event.get_handle()


def _gramps_surname(text, primary):
  """ 'de la Fuente y' -> Surname(prefix 'de la', surname 'Fuente', connector 'y') """
  from ..compare.copy import CONNECTORS, PARTICLES
  words = (text or '').split()
  connector = ''
  if len(words) > 1 and words[-1].casefold() in CONNECTORS:
    connector = words.pop()
  prefix = []
  while len(words) > 1 and words[0].casefold() in PARTICLES:
    prefix.append(words.pop(0))
  surname = Surname()
  surname.set_prefix(' '.join(prefix))
  surname.set_surname(' '.join(words))
  surname.set_connector(connector)
  surname.set_primary(primary)
  return surname


def _gramps_name(name, default_type=NameType.AKA):
  """ model.Name -> Gramps Name, one Gramps surname per surname """
  new = GrampsName()
  new.set_first_name(name.given)
  new.set_type(NameType(NAME_TYPES.get(name.type, default_type)))
  for index, text in enumerate(name.surnames or ['']):
    new.add_surname(_gramps_surname(text, index == 0))
  return new


def _same_name(existing, name):
  """ a Gramps name with the same given name and surnames as a model.Name """
  from ..compare.copy import CONNECTORS
  from .reader import read_name

  def bare(surnames):     # the reader leaves the connectors out
    return [' '.join(w for i, w in enumerate(text.split())
                     if not (i and w.casefold() in CONNECTORS and i == len(text.split()) - 1))
            for text in surnames]
  other = read_name(existing)
  return other.given == name.given and bare(other.surnames) == bare(name.surnames)


def add_alternate_name(db, handle, name, txn=None):
  """
  add a FamilySearch name to a Gramps person as an alternate name; the
  primary name is never touched. Returns False if the person already has
  exactly this name.
  """
  person = db.get_person_from_handle(handle)
  for existing in [person.get_primary_name()] + person.get_alternate_names():
    if _same_name(existing, name):
      return False
  with transaction(db, 'FamilySearch: add name', txn) as t:
    person.add_alternate_name(_gramps_name(name))
    db.commit_person(person, t)
  return True


def set_primary_name(db, handle, name, txn=None):
  """
  make a FamilySearch name the primary name of a Gramps person. The old
  primary name, with its citations and notes, becomes an alternate name;
  an alternate name equal to the new one is promoted instead of duplicated.
  Returns False if the primary name is already this one.
  """
  person = db.get_person_from_handle(handle)
  primary = person.get_primary_name()
  if _same_name(primary, name):
    return False
  alternates = person.get_alternate_names()
  promoted = next((a for a in alternates if _same_name(a, name)), None)
  if promoted is not None:
    alternates.remove(promoted)
  else:
    promoted = _gramps_name(name, NameType.BIRTH)
  alternates.append(primary)
  with transaction(db, 'FamilySearch: primary name', txn) as t:
    person.set_primary_name(promoted)
    person.set_alternate_names(alternates)
    db.commit_person(person, t)
  return True


def set_gender(db, handle, gender, txn=None):
  """ set the sex of a Gramps person (model.MALE / FEMALE) -> True if changed """
  value = {model.MALE: Person.MALE, model.FEMALE: Person.FEMALE}[gender]
  person = db.get_person_from_handle(handle)
  if person.get_gender() == value:
    return False
  with transaction(db, 'FamilySearch: sex', txn) as t:
    person.set_gender(value)
    db.commit_person(person, t)
  return True


def _keep_in_note(db, event, label, old_text, txn):
  note = Note()
  note.set_styledtext(StyledText('%s before the copy from FamilySearch: %s' % (label, old_text)))
  note.set_type(NoteType.EVENT)
  db.add_note(note, txn)
  event.add_note(note.get_handle())


def set_event_date(db, event_handle, date, replace=False, txn=None):
  """
  copy a FamilySearch date to a Gramps event. An empty Gramps date is
  filled; a different one is replaced only with replace=True, and then the
  old date is kept in a note on the event. -> True if changed
  """
  new = to_gramps_date(date)
  if new is None:
    return False
  event = db.get_event_from_handle(event_handle)
  old = event.get_date_object()
  if not old.is_empty() and old.is_equal(new):
    return False
  if not old.is_empty() and not replace:
    raise WouldLoseData('the event already has a date')
  with transaction(db, 'FamilySearch: date', txn) as t:
    if not old.is_empty():
      from .reader import read_date
      _keep_in_note(db, event, 'Date', str(read_date(old)), t)
    event.set_date_object(new)
    db.commit_event(event, t)
  return True


def set_event_place(db, event_handle, place_text, replace=False, txn=None, place_id=None):
  """ like set_event_date, for the place (found by name or created) """
  if not (place_text or '').strip():
    return False
  event = db.get_event_from_handle(event_handle)
  old = event.get_place_handle()
  existing = existing_place(db, place_text, place_id)
  if old and old == existing:
    return False
  if old and not replace:
    raise WouldLoseData('the event already has a place')
  with transaction(db, 'FamilySearch: place', txn) as t:
    new = existing or find_or_add_place(db, place_text, t, place_id)
    if old:
      place = db.get_place_from_handle(old)
      _keep_in_note(db, event, 'Place', _place_text(db, place), t)
    event.set_place_handle(new)
    db.commit_event(event, t)
  return True



# ----------------------------------------------------------------------
# relatives: new persons and family links
# ----------------------------------------------------------------------

def create_person(db, view, txn):
  """
  a new Gramps person from a FamilySearch PersonView: names (surnames split),
  sex, events and the _FSFTID link -> handle. The caller checks that it is
  not in the tree yet.
  """
  from ..compare.copy import split_surnames
  person = Person()
  if view.gender in (model.MALE, model.FEMALE):
    person.set_gender(Person.MALE if view.gender == model.MALE else Person.FEMALE)
  else:
    person.set_gender(Person.UNKNOWN)
  names = []
  for name in view.names or [model.Name(given='', surnames=[])]:
    surnames = [part for text in name.surnames for part in split_surnames(text)]
    names.append(_gramps_name(model.Name(given=name.given, surnames=surnames,
                                         type=name.type), NameType.BIRTH))
  person.set_primary_name(names[0])
  for name in names[1:]:
    person.add_alternate_name(name)
  _set_fsid(person, view.id)
  for fact in view.facts:
    event = _new_event(db, fact, txn)
    ref = EventRef()
    ref.set_reference_handle(event.get_handle())
    ref.set_role(EventRoleType.PRIMARY)
    person.add_event_ref(ref)
    kind = model.fact_type(fact.type)
    if kind == model.BIRTH and person.get_birth_ref() is None:
      person.set_birth_ref(ref)
    if kind == model.DEATH and person.get_death_ref() is None:
      person.set_death_ref(ref)
  db.add_person(person, txn)
  store = StatusStore(db)
  store.ensure_table()
  status = store.get(person.get_handle())
  status.fsid = view.id
  store.put(status)
  return person.get_handle()


def new_family(db, father, mother, txn):
  """ a new family with these parents (handles or None) -> family handle """
  family = Family()
  family.set_father_handle(father)
  family.set_mother_handle(mother)
  db.add_family(family, txn)
  for handle in (father, mother):
    if handle:
      person = db.get_person_from_handle(handle)
      person.add_family_handle(family.get_handle())
      db.commit_person(person, txn)
  return family.get_handle()


def set_parent(db, family_handle, handle, role, txn):
  """ put a person as father or mother of a family whose slot is empty """
  family = db.get_family_from_handle(family_handle)
  current = family.get_father_handle() if role == 'father' else family.get_mother_handle()
  if current == handle:
    return False
  if current:
    raise WouldLoseData('the family already has a %s' % role)
  if role == 'father':
    family.set_father_handle(handle)
  else:
    family.set_mother_handle(handle)
  db.commit_family(family, txn)
  person = db.get_person_from_handle(handle)
  if family_handle not in person.get_family_handle_list():
    person.add_family_handle(family_handle)
    db.commit_person(person, txn)
  return True


def add_child(db, family_handle, child_handle, txn):
  """ add a child to a family (nothing if it is there) -> True if added """
  family = db.get_family_from_handle(family_handle)
  if child_handle in [ref.ref for ref in family.get_child_ref_list()]:
    return False
  ref = ChildRef()
  ref.set_reference_handle(child_handle)
  family.add_child_ref(ref)
  db.commit_family(family, txn)
  child = db.get_person_from_handle(child_handle)
  if family_handle not in child.get_parent_family_handle_list():
    child.add_parent_family_handle(family_handle)
    db.commit_person(child, txn)
  return True


__all__ = ['WouldLoseData', 'transaction', 'link_person', 'unlink_person', 'link_event',
           'ensure_tags', 'current_tags', 'set_tags', 'has_contradiction_tag',
           'to_gramps_date', 'find_place', 'find_place_by_fsid', 'existing_place', 'find_or_add_place', 'add_event', 'add_family_event',
           'add_alternate_name', 'set_primary_name', 'set_gender', 'create_person', 'new_family',
           'set_parent', 'add_child', 'set_event_date', 'set_event_place', 'get_fsid']
