# FamilySearch Sync for Gramps

FamilySearch Sync compares and links the persons of a
[Gramps](https://gramps-project.org/) 6 family tree with the
[FamilySearch](https://www.familysearch.org/) Family Tree. It is the successor
of PersonFS, Jean Michault's addon, rewritten to be reliable and to keep
Gramps responsive (see [ARCHITECTURE.md](ARCHITECTURE.md)).

**Beta.** This version has the two tools below. The gramplet (side-by-side
view of a person, copy of data) and the import come in later versions; until
then keep PersonFS installed for them. Both addons can be installed at the
same time: they use the same tags and the same comparison history, so you can
use either one on the same tree. Back up your tree before trying a beta.

## Tools

Both are in *Tools → Family Tree Processing*. While they run, Gramps stays
usable: a small window shows the progress and has a **Cancel** button. What
was done before cancelling is kept. When the tool ends, the summary is in the tool window's
**Results** tab.

### FamilySearch Sync: Compare

Compares every person of a filter (all by default) that is linked to
FamilySearch (attribute `_FSFTID`) and sets these tags:

| Tag | Meaning |
|---|---|
| `FS_Same` | Nothing contradicts FamilySearch. |
| `FS_Essentials` | Name, sex or a year of birth, baptism, death or burial contradicts FamilySearch (years more than 2 apart). |
| `FS_Names` | Reserved; other names are shown but never tagged. |
| `FS_Parents` | A Gramps parent is linked to someone who is not a parent in FamilySearch, while FamilySearch shows another one. |
| `FS_Family` | A spouse or child is linked to someone FamilySearch does not show as spouse or child, or a marriage year differs by more than 2. |
| `FS_Facts` | Another event, linked to a FamilySearch fact, has a year more than 2 apart. |
| `FS_Duplicates` | FamilySearch suggests possible duplicates. |
| `FS_Records` | FamilySearch suggests historical records (kept as it was when they cannot be read). |
| `FS_ChangedInGramps` / `FS_ChangedInFS` | The person changed after the last comparison in which it matched. |

Data present on one side only, or written differently, is never tagged. A
Gramps parent is accepted if it is any of the FamilySearch parents (persons
with several parent sets in FamilySearch are common); spouses and children are
checked against all the person's FamilySearch relationships. If FamilySearch
merged a person into another one, the link is updated.

Options: the person filter; *Compare everyone* (default) or skip persons
compared in the last N days.

### FamilySearch Sync: Auto-link Ancestors

Starting from a linked person, it climbs the Gramps ancestors one generation
at a time and, for each parent not linked yet, proposes the FamilySearch
parent that matches best (names with spelling variants, sex, years). You tick
the proposals of each generation before anything is written. Nothing is ever
written to FamilySearch. At the end it lists new links, conflicts, rejected
proposals and parents found only on one side.

## Sign-in

The first time a tool runs it asks you to sign in with your browser
(two-step verification works):

1. Click **Open FamilySearch** and sign in on the FamilySearch page.
2. On the page titled "FamilySearch Authenticator", copy the whole block under
   "User Info (JWT)".
3. Paste it in the dialog and click **Connect**.

The sign-in lasts until Gramps is closed. It is never saved, and your
password is typed only on the FamilySearch page.

## Requirements

Gramps 6.0 and a FamilySearch account. No extra Python modules: nothing is
installed with pip.

## Tests

From this folder:

```
python -m unittest discover tests
```

## Credits and license

Based on PersonFS © Jean Michault. FamilySearch Sync © Antonio Arias.
GPL v3, see [LICENSE](LICENSE).
