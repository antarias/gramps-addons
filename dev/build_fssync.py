"""
Build download/FamilySearchSync.addon.tgz and its entry in
listings/addons-en.json, the way make.py does for single-folder addons
(make.py only packs the top-level *.py files; this addon has a package).

    python3 dev/build_fssync.py
"""
import glob
import json
import os
import re
import tarfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCE = os.path.join(ROOT, 'source')
ADDON = 'FamilySearchSync'


def files():
  patterns = ['%s/*.py' % ADDON, '%s/locale/*/LC_MESSAGES/*.mo' % ADDON]
  with open(os.path.join(SOURCE, ADDON, 'MANIFEST'), encoding='utf-8') as f:
    patterns += f.read().split()
  found = set()
  for pattern in patterns:
    found.update(glob.glob(pattern, root_dir=SOURCE))
  return sorted(f for f in found if '__pycache__' not in f)


def version():
  with open(os.path.join(SOURCE, ADDON, ADDON + '.gpr.py'), encoding='utf-8') as f:
    return re.search(r"version = '([^']+)'", f.read()).group(1)


def main():
  def owner(info):
    info.uname = info.gname = 'gramps'
    return info
  target = os.path.join(ROOT, 'download', ADDON + '.addon.tgz')
  with tarfile.open(target, 'w:gz', encoding='utf-8') as tar:
    for name in files():
      tar.add(os.path.join(SOURCE, name), arcname=name, filter=owner)
  listing_path = os.path.join(ROOT, 'listings', 'addons-en.json')
  with open(listing_path, encoding='utf-8') as f:
    listing = json.load(f)
  entry = {'n': 'FamilySearch Sync', 'i': 'FamilySearchSync compare', 't': 2,
           'd': 'Compares, links and (soon) imports between Gramps and FamilySearch. '
                'Beta: successor of PersonFS.',
           'v': version(), 'g': '6.0', 's': 2, 'z': ADDON + '.addon.tgz'}
  listing = [e for e in listing if e.get('z') != entry['z']] + [entry]
  with open(listing_path, 'w', encoding='utf-8') as f:
    json.dump(listing, f, indent=4, ensure_ascii=False)
    f.write('\n')
  print('built %s (%s), %d files' % (target, entry['v'], len(files())))


if __name__ == '__main__':
  main()
