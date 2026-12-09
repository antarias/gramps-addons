"""
Build anonymised test fixtures for FamilySearch Sync from a capture made by
dev/fs_capture.py.

    python -I make_fixtures.py <capture folder> <fixtures folder> FSID [FSID...]

Every FamilySearch id becomes a fake one (same id -> same fake id), every
word of a name becomes a made-up word (same word -> same made-up word, so two
names that were equal stay equal), places and fact values become neutral
text, and attributions, links, sources and display data are removed. Dates
are kept. Read the output before committing it.
"""
import itertools
import json
import os
import re
import sys

# FamilySearch ids (also inside relationship ids such as P2SM3B-889); a match
# without letters is a date such as 1837-03 and is left alone
ID_RE = re.compile(r'[A-Z0-9]{4}-[A-Z0-9]{2,4}\b')
DROP_KEYS = {'attribution', 'links', 'identifiers', 'sourceDescriptions',
             'places', 'description', 'sources', 'personInfo', 'display',
             'sortKey', 'changeMessage', 'contributor', 'resource',
             'evidence', 'notes', 'qualifiers', 'collection', 'title',
             'updated', 'id_'}
SYLLABLES = ['ba', 'lo', 'mi', 'ra', 'te', 'su', 'no', 've', 'ca', 'di',
             'fo', 'ga', 'le', 'pu', 'si', 'to']


def fake_words():
  for length in (2, 3, 4):
    for combo in itertools.product(SYLLABLES, repeat=length):
      yield ''.join(combo).capitalize()


class Anonymiser:

  def __init__(self):
    self.ids = {}
    self.words = {}
    self.places = {}
    self._words = fake_words()

  def fsid(self, real):
    if real not in self.ids:
      n = len(self.ids) + 1
      self.ids[real] = 'KA%02d-%03d' % (n // 1000, n % 1000)
    return self.ids[real]

  def word(self, real):
    key = real.casefold()
    if key not in self.words:
      self.words[key] = next(self._words)
    return self.words[key]

  def name_text(self, text):
    return re.sub(r'\w+', lambda m: self.word(m.group(0)), text or '')

  def place(self, text):
    if text not in self.places:
      self.places[text] = 'Place %d' % (len(self.places) + 1)
    return self.places[text]

  def ids_in(self, text):
    def replace(match):
      text = match.group(0)
      return self.fsid(text) if re.search('[A-Z]', text) else text
    return ID_RE.sub(replace, text)

  def walk(self, obj, parent_key=''):
    if isinstance(obj, dict):
      out = {}
      for key, value in obj.items():
        if key in DROP_KEYS:
          continue
        if key in ('fullText',) or (key == 'value' and parent_key == 'parts'):
          out[key] = self.name_text(value)
        elif key == 'place':
          out[key] = {'original': self.place(value.get('original', ''))}
        elif key == 'value' and isinstance(value, str):
          out[key] = 'value'
        else:
          out[key] = self.walk(value, key)
      return out
    if isinstance(obj, list):
      return [self.walk(v, parent_key) for v in obj]
    if isinstance(obj, str):
      return self.ids_in(obj)
    return obj


def main():
  if len(sys.argv) < 4:
    print(__doc__)
    sys.exit(1)
  capture, out = sys.argv[1], sys.argv[2]
  anon = Anonymiser()
  for real in sys.argv[3:]:
    folder = os.path.join(capture, 'persons', real)
    target = os.path.join(out, 'persons', anon.fsid(real))
    os.makedirs(target, exist_ok=True)
    for file in sorted(os.listdir(folder)):
      with open(os.path.join(folder, file), encoding='utf-8') as f:
        data = json.load(f)
      body = data.get('body')
      if data.get('status') not in (200, 204):
        body = {'description': 'blocked'}      # error pages carry incident ids
      result = {
          'url': anon.ids_in(data.get('url', '')),
          'final_url': anon.ids_in(data.get('final_url', '')),
          'status': data.get('status'),
          'headers': {k: anon.ids_in(v) for k, v in (data.get('headers') or {}).items()
                      if k in ('Content-Type', 'X-Entity-Forwarded-Id')},
          'body': anon.walk(body) if isinstance(body, (dict, list)) else None,
      }
      with open(os.path.join(target, file), 'w', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=1, sort_keys=True)
  print('fixtures for', ', '.join('%s' % anon.fsid(r) for r in sys.argv[3:]))


if __name__ == '__main__':
  main()
