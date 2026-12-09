"""
Compare every linked person of a Gramps tree with a FamilySearch capture
(dev/fs_capture.py) using the FamilySearch Sync engine, and list where its
tags differ from the PersonFS tags stored in the tree.

    python3 compare_report.py <gramps db folder> <capture folder> <report.md>

The database is copied to a temporary folder and opened read-only there, so
the tree is never changed. The report contains personal data: keep it out
of git.
"""
import os
import shutil
import sys
import tempfile

ADDON = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'source',
                     'FamilySearchSync')
sys.path.insert(0, os.path.abspath(ADDON))

from fssync.fsclient import FsClient, CaptureSource          # noqa: E402
from fssync.compare import compare, tags_for, tag_key, tag_name, apply  # noqa: E402
from fssync.compare import RED, ORANGE                         # noqa: E402
from fssync.compare.tags import SECTION_TAGS                   # noqa: E402

COMPARED = ('FS_Identa', 'FS_Esenco', 'FS_Nomo', 'FS_Gepatro', 'FS_Familio',
            'FS_Fakto', 'FS_Dup', 'FS_Dok')


def open_copy(folder):
  from gramps.gen.db.utils import make_database
  tmp = tempfile.mkdtemp(prefix='fssync-report-')
  shutil.copytree(folder, os.path.join(tmp, 'db'))
  db = make_database('sqlite')
  db.load(os.path.join(tmp, 'db'), None, mode='r')
  return db, tmp


def main():
  if len(sys.argv) != 4:
    print(__doc__)
    sys.exit(1)
  db_folder, capture, report_path = sys.argv[1:]
  from fssync.gramps_adapter import read_person, get_fsid
  db, tmp = open_copy(db_folder)
  client = FsClient(CaptureSource(capture))
  source = client.source
  tag_keys = {}
  for handle in db.get_tag_handles():
    tag = db.get_tag_from_handle(handle)
    tag_keys[handle] = tag_key(tag.get_name())

  rows = []
  totals_old, totals_new = {}, {}
  for person in sorted(db.iter_people(), key=lambda p: p.get_gramps_id()):
    fsid = get_fsid(person)
    if not fsid:
      continue
    if not source.has('person', fsid):
      rows.append((person, fsid, None, None, None, 'not captured'))
      continue
    gview = read_person(db, person)
    fview = client.person_view(fsid)
    diffs = compare(gview, fview)
    old = {tag_keys.get(h) for h in person.get_tag_list()} & set(COMPARED)
    new = apply(old, tags_for(diffs, fview.has_duplicates, fview.has_record_hints)) & set(COMPARED)
    for key in old:
      totals_old[key] = totals_old.get(key, 0) + 1
    for key in new:
      totals_new[key] = totals_new.get(key, 0) + 1
    rows.append((person, fsid, old, new, diffs, None))
  db.close()
  shutil.rmtree(tmp, ignore_errors=True)

  out = ['# FamilySearch Sync vs PersonFS: tags on the test tree', '']
  out.append('| Tag | PersonFS | FamilySearch Sync |')
  out.append('|---|---|---|')
  for key in COMPARED:
    out.append('| %s | %d | %d |' % (tag_name(key), totals_old.get(key, 0),
                                     totals_new.get(key, 0)))
  same = sum(1 for r in rows if r[2] is not None and r[2] == r[3])
  out += ['', '%d linked persons, %d with the same tags, %d with different tags.'
          % (len(rows), same, len(rows) - same), '']
  for person, fsid, old, new, diffs, problem in rows:
    if problem:
      out += ['## %s %s: %s' % (person.get_gramps_id(), fsid, problem), '']
      continue
    if old == new:
      continue
    name = person.get_primary_name()
    out.append('## %s [%s] %s, %s' % (person.get_gramps_id(), fsid,
                                      name.get_surname(), name.get_first_name()))
    out.append('')
    out.append('- PersonFS: %s' % ', '.join(sorted(tag_name(k) for k in old)))
    out.append('- FamilySearch Sync: %s' % ', '.join(sorted(tag_name(k) for k in new)))
    for key in sorted(old ^ new):
      sections = [s for s, k in SECTION_TAGS.items() if k == key]
      out.append('- %s %s' % ('added' if key in new else 'removed', tag_name(key)))
      for d in diffs:
        if d.section in sections and (key in new and d.colour in (RED, ORANGE)
                                      or key in old and key not in new):
          out.append('    - `%s` %s %s | Gramps: %s | FS: %s'
                     % (d.colour, d.section, d.field, d.gramps or '-', d.fs or '-'))
    out.append('')
  with open(report_path, 'w', encoding='utf-8') as f:
    f.write('\n'.join(out) + '\n')
  print('\n'.join(out[:14]))


if __name__ == '__main__':
  main()
