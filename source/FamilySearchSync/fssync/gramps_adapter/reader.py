#
# FamilySearch Sync - Copyright © 2026 Antonio Arias - GPL-3.0-or-later
#
"""
Gramps person + families -> neutral PersonView. Read only.

The link with FamilySearch is the attribute _FSFTID (the FamilySearch id) on
persons, and on events for the FamilySearch fact they were matched with.
"""
from gramps.gen.lib import Date as GrampsDate, EventRoleType, EventType, NameType, Person

from .. import model
from ..model import Date, Fact, Name, Relative, ParentFamily, SpouseFamily, PersonView
from .fact_types import to_gedcomx

FSID_ATTRIBUTE = '_FSFTID'

GENDERS = {Person.MALE: model.MALE, Person.FEMALE: model.FEMALE}
NAME_TYPES = {
  NameType.BIRTH: 'http://gedcomx.org/BirthName',
  NameType.MARRIED: 'http://gedcomx.org/MarriedName',
  NameType.AKA: 'http://gedcomx.org/AlsoKnownAs',
}
BIRTH_LIKE = (EventType.BIRTH, EventType.CHRISTEN, EventType.BAPTISM)
DEATH_LIKE = (EventType.DEATH, EventType.BURIAL, EventType.CREMATION)


def get_fsid(obj):
  """ value of the _FSFTID attribute, or None """
  if obj is None:
    return None
  for attribute in obj.get_attribute_list():
    if attribute.get_type() == FSID_ATTRIBUTE:
      return attribute.get_value().strip() or None
  return None


def _formal(date):
  """ Gramps Date -> GEDCOM X formal date (gregorian), '' if not a regular date """
  if date.is_empty() or not date.get_year_valid() or date.get_modifier() == GrampsDate.MOD_TEXTONLY:
    return ''
  if date.get_calendar() != GrampsDate.CAL_GREGORIAN:
    date = GrampsDate(date)
    date.convert_calendar(GrampsDate.CAL_GREGORIAN)

  def one(year, month, day):
    text = '%s%04d' % ('-' if year < 0 else '+', abs(year))
    if month:
      text += '-%02d' % month
      if day:
        text += '-%02d' % day
    return text

  year, month, day = date.get_year(), date.get_month(), date.get_day()
  modifier = date.get_modifier()
  if modifier == GrampsDate.MOD_ABOUT:
    return 'A' + one(year, month, day)
  if modifier == GrampsDate.MOD_BEFORE:
    return '/' + one(year, month, day)
  if modifier == GrampsDate.MOD_AFTER:
    return one(year, month, day) + '/'
  if modifier in (GrampsDate.MOD_RANGE, GrampsDate.MOD_SPAN):
    stop = date.get_stop_date()     # (day, month, year, slash)
    return one(year, month, day) + '/' + one(stop[2], stop[1], stop[0])
  return one(year, month, day)


def read_date(date):
  if date is None or date.is_empty():
    return Date()
  try:
    from gramps.gen.datehandler import displayer
    original = displayer.display(date)
  except Exception:            # no locale set up (tests)
    original = date.get_text() or ''
  formal = _formal(date)
  year = date.get_year() if date.get_year_valid() else None
  return Date(original=original or formal, formal=formal, year=year or None,
              approximate=date.get_modifier() == GrampsDate.MOD_ABOUT)


def _place_text(db, handle):
  if not handle:
    return ''
  place = db.get_place_from_handle(handle)
  if place is None:
    return ''
  try:
    from gramps.gen.display.place import displayer
    return displayer.display(db, place)
  except Exception:
    return place.get_name().get_value()


def read_event(db, event):
  return Fact(type=to_gedcomx(event.get_type()), date=read_date(event.get_date_object()),
              place=_place_text(db, event.get_place_handle()),
              value=event.get_description() or '', id=get_fsid(event),
              handle=event.get_handle())


def read_name(name, preferred=False):
  surnames = []
  for surname in name.get_surname_list():
    if surname.get_surname():
      surnames.append(' '.join(p for p in (surname.get_prefix(), surname.get_surname()) if p))
  name_type = NAME_TYPES.get(int(name.get_type()), '')
  given = name.get_first_name() or ''
  return Name(given=given, surnames=surnames, type=name_type, preferred=preferred,
              full_text=' '.join(p for p in [given] + surnames if p))


def _events(db, person, roles=(EventRoleType.PRIMARY,)):
  for ref in person.get_event_ref_list():
    if int(ref.get_role()) in roles:
      event = db.get_event_from_handle(ref.ref)
      if event is not None:
        yield event


def _year_of(db, person, ref, types):
  """ year of the birth/death reference event, else of the first event of types """
  events = []
  if ref is not None:
    event = db.get_event_from_handle(ref.ref)
    if event is not None:
      events.append(event)
  for wanted in types:
    events.extend(e for e in _events(db, person) if int(e.get_type()) == wanted)
  for event in events:
    date = event.get_date_object()
    if date.get_year_valid() and date.get_year():
      return date.get_year()
  return None


def relative(db, handle):
  """ Relative summary of a Gramps person, or None """
  if not handle:
    return None
  person = db.get_person_from_handle(handle)
  if person is None:
    return None
  return Relative(fsid=get_fsid(person), name=read_name(person.get_primary_name(), True),
                  gender=GENDERS.get(person.get_gender()),
                  birth_year=_year_of(db, person, person.get_birth_ref(), BIRTH_LIKE),
                  death_year=_year_of(db, person, person.get_death_ref(), DEATH_LIKE),
                  handle=handle)


def read_person(db, person):
  """ PersonView of a Gramps person, with its parent and spouse families """
  view = PersonView(id=get_fsid(person), handle=person.get_handle(),
                    gramps_id=person.get_gramps_id(),
                    gender=GENDERS.get(person.get_gender()))
  view.names = [read_name(person.get_primary_name(), True)]
  view.names += [read_name(n) for n in person.get_alternate_names()]
  # birth and death reference events first, so they win when there are several
  primary = list(_events(db, person))
  first = []
  for ref in (person.get_birth_ref(), person.get_death_ref()):
    if ref is not None:
      first += [e for e in primary if e.get_handle() == ref.ref and e not in first]
  ordered = first + [e for e in primary if e not in first]
  view.facts = [read_event(db, e) for e in ordered]

  main = person.get_main_parents_family_handle()
  handles = person.get_parent_family_handle_list()
  if main in handles:
    handles = [main] + [h for h in handles if h != main]
  for handle in handles:
    family = db.get_family_from_handle(handle)
    if family is None:
      continue
    view.parent_families.append(ParentFamily(
        father=relative(db, family.get_father_handle()),
        mother=relative(db, family.get_mother_handle()), id=handle))

  for handle in person.get_family_handle_list():
    family = db.get_family_from_handle(handle)
    if family is None:
      continue
    if family.get_father_handle() == person.get_handle():
      spouse = family.get_mother_handle()
    else:
      spouse = family.get_father_handle()
    facts = []
    for ref in family.get_event_ref_list():
      if int(ref.get_role()) in (EventRoleType.FAMILY, EventRoleType.PRIMARY):
        event = db.get_event_from_handle(ref.ref)
        if event is not None:
          facts.append(read_event(db, event))
    children = [relative(db, ref.ref) for ref in family.get_child_ref_list()]
    view.spouse_families.append(SpouseFamily(
        spouse=relative(db, spouse), facts=facts,
        children=[c for c in children if c], id=handle))
  return view
