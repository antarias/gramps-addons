# Phase 2 check: FamilySearch Sync tags vs PersonFS tags

Run on 2026-12-09 with `dev/compare_report.py` over the test tree (152
persons linked to FamilySearch) and a capture of their FamilySearch data made
the same day with `dev/fs_capture.py`. The detailed report, with names, stays
with the data and out of git.

| Tag | PersonFS | FamilySearch Sync |
|---|---|---|
| FS_Same | 139 | 149 |
| FS_Essentials | 1 | 1 |
| FS_Names | 0 | 0 |
| FS_Parents | 3 | 0 |
| FS_Family | 9 | 2 |
| FS_Facts | 0 | 0 |
| FS_Duplicates | 13 | 13 |
| FS_Records | 6 | 6 |

142 persons get the same tags. The other 10 lose a tag and become FS_Same;
FamilySearch Sync adds no tag that PersonFS did not set.

- **FS_Parents (3 persons)**: FamilySearch shows two or three sets of parents
  (duplicates or a wrong extra couple). The Gramps parents are among them.
  PersonFS 2.1.8 picked one parent of each sex from an unordered set and could
  compare against the wrong set.
- **FS_Family (7 persons)**: every Gramps spouse and linked child is a spouse
  or child of the person in FamilySearch. Most have duplicate spouses or
  couples in FamilySearch. PersonFS 2.1.8 read couples only from the
  relationships the gedcomx_v1 library had attached to the person, which
  depends on download order.

The PersonFS tags were written by a Compare run that ended before PersonFS
2.1.9 (which fixes both problems) was committed. FS_Records is kept as it was
because the record-hints service answered 403 to the capture (it needs
another kind of sign-in; to be investigated).

The remaining red/orange rows are real: a death year 1875 in Gramps against
1865 in FamilySearch (FS_Essentials), and two persons whose Gramps spouse is
not a spouse in FamilySearch (FS_Family).
