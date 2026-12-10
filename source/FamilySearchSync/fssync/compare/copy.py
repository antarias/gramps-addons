#
# FamilySearch Sync - Copyright © 2026 Antonio Arias - GPL-3.0-or-later
#
"""
What can be copied from FamilySearch to Gramps for one comparison row.

actions_for(difference, gramps_view) -> [CopyAction], the first ones being
what "Copy to Gramps" does; an action marked `alternative` is only offered
in the row's menu. Nothing here writes: services.copy applies the actions
without losing data (the old primary name becomes an alternate name, a
replaced date or place is kept in a note on the event).

Relatives (parents, spouses, children) are not copied here.
"""
from dataclasses import dataclass, replace
import unicodedata
from typing import List, Optional

from .. import model
from ..model import Name
from .engine import ESSENTIALS, FACTS, NAMES
from .equivalence import less_precise, same_date, same_place

PRIMARY_NAME = 'primary_name'
ADD_NAME = 'add_name'
ADD_EVENT = 'add_event'
EVENT_DATE = 'event_date'
EVENT_PLACE = 'event_place'
SEX = 'sex'

# words that belong to the surname that follows them
PARTICLES = {'de', 'del', 'la', 'las', 'los', 'da', 'das', 'do', 'dos', 'di', 'du', 'van',
             'von', 'der', 'den', 'le', 'san', 'santa', 'santo', 'mac', 'mc'}
CONNECTORS = {'y', 'i', 'e'}
GENDERS = {'male': model.MALE, 'female': model.FEMALE}


@dataclass
class CopyAction:
  kind: str
  text: str                         # what it does, in English (translated by the UI)
  value: object = None              # Name, Fact, Date, place text or gender
  target: Optional[str] = None      # Gramps event handle for EVENT_DATE / EVENT_PLACE
  fact_id: Optional[str] = None     # FamilySearch fact id, remembered on the event
  alternative: bool = False         # only in the row menu
  place_id: Optional[str] = None    # FamilySearch place id for EVENT_PLACE


def _fold(text):
  text = unicodedata.normalize('NFKD', (text or '').casefold())
  return ' '.join(''.join(c for c in text if not unicodedata.combining(c)).split())


def split_surnames(text, hint=None):
  """
  'Pérez Gómez' -> ['Pérez', 'Gómez']; 'de la Fuente y García' ->
  ['de la Fuente y', 'García']: particles stay with the surname that
  follows, a connector with the one before. When `hint` (the Gramps
  surnames) is the same text, its split is kept.
  """
  words = (text or '').split()
  if not words:
    return []
  if hint and len(hint) > 1:
    joined = ' '.join(hint)
    if _fold(joined) == _fold(text):
      return list(_split_like(words, hint))
  surnames, pending = [], []
  for word in words:
    lower = word.casefold()
    if lower in CONNECTORS and surnames and not pending:
      surnames[-1] += ' ' + word
    elif lower in PARTICLES:
      pending.append(word)
    else:
      surnames.append(' '.join(pending + [word]))
      pending = []
  if pending:                     # only particles at the end: keep them
    if surnames:
      surnames[-1] += ' ' + ' '.join(pending)
    else:
      surnames.append(' '.join(pending))
  return surnames


def _split_like(words, hint):
  """ the FamilySearch words grouped as the Gramps surnames (same words) """
  index = 0
  for surname in hint:
    count = len(surname.split())
    yield ' '.join(words[index:index + count])
    index += count


def _fs_name(fs_name, gramps_name):
  """ the FamilySearch name with its surnames split """
  surnames = []
  hint = gramps_name.surnames if gramps_name else None
  for text in fs_name.surnames or []:
    surnames.extend(split_surnames(text, hint))
  return replace(fs_name, surnames=surnames)


def _fact_actions(g, f):
  if g is None:
    return [CopyAction(ADD_EVENT, 'Add the %s from FamilySearch' % f.label.lower(), f,
                       fact_id=f.id)]
  actions = []
  if (f.date and not same_date(g.date, f.date) and _fold(str(g.date)) != _fold(str(f.date))
      and not less_precise(f.date, g.date)):
    text = ('Set the date of the %s' if not g.date else 'Replace the date of the %s '
            '(the old one is kept in a note)') % g.label.lower()
    actions.append(CopyAction(EVENT_DATE, text, f.date, g.handle, f.id))
  if f.place and not same_place(g.place, f.place):
    text = ('Set the place of the %s' if not g.place else 'Replace the place of the %s '
            '(the old one is kept in a note)') % g.label.lower()
    actions.append(CopyAction(EVENT_PLACE, text, f.place, g.handle, f.id,
                              place_id=f.place_id))
  return actions


def actions_for(difference, gramps_view=None):
  """ what can be copied to Gramps for one Difference, default actions first """
  d = difference
  if d.section not in (ESSENTIALS, NAMES, FACTS):
    return []
  if d.field == 'Sex':
    gender = GENDERS.get(d.fs)
    if gender and d.gramps != d.fs:
      return [CopyAction(SEX, 'Set the sex to %s' % d.fs, gender)]
    return []
  if isinstance(d.fs_ref, Name):
    primary = gramps_view.name if gramps_view else None
    name = _fs_name(d.fs_ref, primary)
    if d.section == ESSENTIALS:
      if d.gramps_ref is not None and _fold(str(d.gramps_ref)) == _fold(str(name)) \
          and d.gramps_ref.surnames == name.surnames:
        return []
      return [CopyAction(PRIMARY_NAME, 'Make it the primary name (the Gramps one becomes '
                         'an alternate name)', name),
              CopyAction(ADD_NAME, 'Add it as an alternate name', name, alternative=True)]
    if d.gramps_ref is None or _fold(str(d.gramps_ref)) != _fold(str(name)):
      return [CopyAction(ADD_NAME, 'Add it as an alternate name', name)]
    return []
  if isinstance(d.fs_ref, model.Fact):
    return _fact_actions(d.gramps_ref, d.fs_ref)
  return []


def default_actions(actions: List[CopyAction]):
  return [a for a in actions if not a.alternative]
