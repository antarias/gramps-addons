#
# FamilySearch Sync - Copyright © 2026 Antonio Arias - GPL-3.0-or-later
#
"""
Dates and places that are the same although written differently:
'+1739-12-19' and '19 de diciembre de 1739'; 'Robladillo, Valladolid,
España' and 'Robladillo, Valladolid, Castilla y León, Spain'.
Pure functions over the neutral model.
"""
import re
import unicodedata

MONTHS = {
    'enero': 1, 'ene': 1, 'january': 1, 'jan': 1,
    'febrero': 2, 'feb': 2, 'february': 2,
    'marzo': 3, 'mar': 3, 'march': 3,
    'abril': 4, 'abr': 4, 'april': 4, 'apr': 4,
    'mayo': 5, 'may': 5,
    'junio': 6, 'jun': 6, 'june': 6,
    'julio': 7, 'jul': 7, 'july': 7,
    'agosto': 8, 'ago': 8, 'august': 8, 'aug': 8,
    'septiembre': 9, 'setiembre': 9, 'sep': 9, 'sept': 9, 'set': 9, 'september': 9,
    'octubre': 10, 'oct': 10, 'october': 10,
    'noviembre': 11, 'nov': 11, 'november': 11,
    'diciembre': 12, 'dic': 12, 'december': 12, 'dec': 12,
}
APPROXIMATE = {'abt', 'about', 'circa', 'ca', 'c', 'hacia', 'aprox', 'aproximadamente',
               'h', 'sobre', 'est', 'cal'}
UNSURE = {'bef', 'before', 'aft', 'after', 'antes', 'despues', 'between', 'bet', 'from',
          'entre', 'desde', 'to', 'and', 'hasta', 'or'}
# countries written in another language (folded)
COUNTRIES = {'spain': 'espana', 'portugal': 'portugal', 'france': 'francia',
             'italy': 'italia', 'italia': 'italia', 'mexico': 'mexico', 'cuba': 'cuba',
             'argentina': 'argentina', 'philippines': 'filipinas', 'germany': 'alemania',
             'united states': 'estados unidos', 'united states of america': 'estados unidos',
             'england': 'inglaterra', 'united kingdom': 'reino unido'}


def fold(text):
  """ lower case, without accents, single spaces """
  text = unicodedata.normalize('NFKD', (text or '').casefold())
  return ' '.join(''.join(c for c in text if not unicodedata.combining(c)).split())


def date_parts(date):
  """
  (approximate, year, month, day) of a model.Date, month and day 0 when
  unknown; None for ranges, before/after and anything not understood
  """
  formal = (date.formal or '').strip() if date else ''
  if formal:
    approximate = formal.startswith('A')
    match = re.fullmatch(r'A?([+-]\d{1,4})(?:-(\d{2})(?:-(\d{2}))?)?(?:T.*)?', formal)
    if not match:
      return None
    return (approximate, int(match.group(1)), int(match.group(2) or 0),
            int(match.group(3) or 0))
  text = fold(date.original if date else '')
  if not text:
    return None
  words = re.findall(r'[a-z]+|\d+', text)
  if any(w in UNSURE for w in words):
    return None
  approximate = any(w in APPROXIMATE for w in words)
  words = [w for w in words if w not in APPROXIMATE and w not in ('de', 'del', 'of', 'the')]
  month = 0
  numbers = []
  for word in words:
    if word.isdigit():
      numbers.append(int(word))
    elif word in MONTHS and not month:
      month = MONTHS[word]
    else:
      return None                     # a word we do not know: do not guess
  if month:
    years = [n for n in numbers if n > 31]
    days = [n for n in numbers if n <= 31]
    if len(years) != 1 or len(days) > 1:
      return None
    return approximate, years[0], month, days[0] if days else 0
  # numbers only: 1739, 19/12/1739 (day first) or 1739-12-19
  if len(numbers) == 1 and numbers[0] > 31:
    return approximate, numbers[0], 0, 0
  if len(numbers) == 3:
    if numbers[0] > 31 and numbers[1] <= 12:
      return approximate, numbers[0], numbers[1], numbers[2]
    if numbers[2] > 31 and numbers[1] <= 12:
      return approximate, numbers[2], numbers[1], numbers[0]
  if len(numbers) == 2 and numbers[1] > 31 and 1 <= numbers[0] <= 12:
    return approximate, numbers[1], numbers[0], 0
  return None


def same_date(a, b):
  """ the same date, whatever the format (both must be understood) """
  if not a or not b:
    return False
  if a.formal and a.formal == b.formal:
    return True
  pa, pb = date_parts(a), date_parts(b)
  return pa is not None and pa == pb


def place_levels(text):
  """ 'Robladillo, Valladolid, España' -> ['robladillo', 'valladolid', 'espana'] """
  levels = [fold(level) for level in (text or '').split(',')]
  levels = [level for level in levels if level]
  if levels:
    levels[-1] = COUNTRIES.get(levels[-1], levels[-1])
  return levels


def same_place(a, b):
  """
  the same place, one maybe with more levels: same first level (the
  locality), and the levels of the shorter one appear, in order, in the
  longer one
  """
  la, lb = place_levels(a), place_levels(b)
  if not la or not lb:
    return not la and not lb
  if la[0] != lb[0]:
    return False
  short, long_ = (la, lb) if len(la) <= len(lb) else (lb, la)
  position = 0
  for level in short:
    while position < len(long_) and long_[position] != level:
      position += 1
    if position == len(long_):
      return False
    position += 1
  return True


def less_precise(a, b):
  """ a says less than b and agrees with it ('1739' and '19 Dec 1739') """
  pa, pb = date_parts(a), date_parts(b)
  if pa is None or pb is None or pa[1] != pb[1]:
    return False
  if pa[2] and pa[2] != pb[2]:
    return False
  if pa[3] and pa[3] != pb[3]:
    return False
  return (not pa[2] and pb[2]) or (not pa[3] and pb[3]) or (pa[0] and not pb[0])
