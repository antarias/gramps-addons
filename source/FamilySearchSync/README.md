# FamilySearch Sync for Gramps

FamilySearch Sync compares and links the persons of a
[Gramps](https://gramps-project.org/) 6 family tree with the
[FamilySearch](https://www.familysearch.org/) Family Tree.

## A fork of PersonFS

FamilySearch Sync is a fork of **PersonFS**, the FamilySearch addon for
Gramps by Jean Michault. PersonFS is written by Jean Michault and comes from
[jmichault/gramps-kromprogramoj](https://github.com/jmichault/gramps-kromprogramoj)
(`fontoj/PersonFS`, branch `gramps60`); it was imported into this repository
with its history (`source/PersonFS`, kept in the git history) and then
rewritten as FamilySearch Sync to be reliable, tested and to keep Gramps
responsive (see [ARCHITECTURE.md](ARCHITECTURE.md)). Its name and year
matching, its tags and its comparison history are kept, so a tree already
compared with PersonFS goes on where it was. Many thanks to Jean Michault.

It has two tools, a gramplet that shows a person side by side with
FamilySearch (search, link, copy data, sources and relatives to Gramps,
record hints and possible duplicates) and People views with the FSID.
It only reads FamilySearch: nothing is written to the FamilySearch tree.
Back up your tree before a first big run. What changed in each version is in
[CHANGELOG.md](CHANGELOG.md).

## Tools

The three tools are in *Tools → Family Tree Processing*. While they run, Gramps stays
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
compared in the last N days; how old the cached FamilySearch data may be (see
[FamilySearch cache](#familysearch-cache)).

### FamilySearch Sync: Import Ancestors and Import Descendants

Starting from a linked person, they walk the FamilySearch tree one
generation at a time: **Import Ancestors** climbs through the parents (5
generations by default); **Import Descendants** goes down through the
spouses and the children of each couple (3 by default). For each
FamilySearch relative:

- the Gramps relative in that place is already linked to it: it walks on;
- it is there but not linked yet: it proposes to link it;
- the Gramps parent is linked to another FamilySearch person: a conflict,
  that line stops;
- there is none: the Gramps person already linked to it is joined to the
  family; a Gramps person not linked that is certainly the same is linked
  and joined; otherwise the relative is created from FamilySearch (names,
  sex, events, places in the hierarchy, link) and joined. Possible but not
  certain matches are listed so you can untick and link by hand.

With **Create the persons that are not in Gramps** unticked, nobody is
created: only the Gramps persons already there are linked and joined, and the
summary lists the relatives missing in Gramps. (This replaces the former
*Auto-link Ancestors* tool.)

Going up, only one FamilySearch parent set is followed: the only one, or the
one that agrees with the Gramps parents; when there are several, the summary
lists them and that line stops. Going down, a child is joined to the family
of the couple FamilySearch shows, so the spouse comes first (the same
generation). Spouses are not followed further down, only the children.

**Also the descendants of each ancestor** (Import Ancestors, 0 by default):
after the ancestors, it goes down that many generations from the start person
and each ancestor, without going down the direct line again: 1 brings the
brothers and sisters of each one, 2 also their children (nephews, cousins).

You see each generation before anything is written (*Tick all* / *Untick
all*, the *Why* column says what agrees and what is missing). Living persons
come unticked. An unticked relative stops its line; *Stop* ends the run. Each
generation is one transaction (one *Undo*). The run stops after the generation
that reaches **Stop after this many persons** (200 by default). Options: add
the FamilySearch sources of the persons imported, and compare and tag them at
the end (on by default, reusing the data already downloaded). Nothing is
written to FamilySearch.

### How a Gramps person is matched

Before linking a Gramps person to a FamilySearch person (Import Ancestors,
Import Descendants, importing relatives in the gramplet), a similar name is not
enough:

- the name and surnames score high (spelling variants allowed) and nothing
  contradicts them (sex, names, years more than 15 apart);
- at least one year agrees (birth or death, 5 years apart at most);
- the generation makes sense (a parent born 13-75 years before the child, a
  spouse within 35 years);
- the family counts: married to the other parent, same children, same
  parents… raise it; parents linked to other FamilySearch persons are a
  conflict.

Only a certain match (name, a year and no conflict) is the default; a match
without dates (*no dates to compare*) is only offered as an alternative.

## The FamilySearch gramplet

Add it to the People view bottom bar or sidebar (right-click the tabs →
*Add a gramplet* → *FamilySearch*). It shows the active person next to its
FamilySearch person, grouped by section (essentials, other names, parents,
spouses and children, other events), with the colours of the Compare tool,
and says whether FamilySearch suggests duplicates or records.

- It reads through the cache: a person already compared shows at once, even
  without signing in. Others need **Sign in**.
- **Refresh** downloads only this person again and updates its tags, as
  Compare does.
- **Search…** searches FamilySearch for the person, with the name, birth,
  death, parents and spouse taken from Gramps (you can change them). The
  candidates are ranked by how well they match; *Linked to* shows a
  candidate already linked to another Gramps person (likely a duplicate).
  Double-click one, or type or paste a FamilySearch ID or URL, to link it.
  The person is then downloaded, compared and tagged. On a linked person
  Search… changes the link, after asking.
- **Unlink** removes the `_FSFTID` attribute, the FamilySearch tags and the
  comparison status, after asking. Nothing changes in FamilySearch.
- **Copy to Gramps** copies the selected rows marked with ← (several rows can
  be selected) after showing what will change; right-click a row for the
  other choices. Nothing in Gramps is lost:
  - a FamilySearch name becomes the primary name and the old primary name,
    with its citations, becomes an alternate name (or, from the menu, it is
    added as an alternate name); the surnames are kept separate, split as
    in Gramps when they are the same words (`Pérez Gómez` → `Pérez` +
    `Gómez`, particles such as *de la* go to the surname prefix);
  - other FamilySearch names are added as alternate names;
  - an event only in FamilySearch is added; the date or place of an event
    is set, and a replaced date or place is kept in a note on the event;
    the event remembers its FamilySearch fact, so later comparisons pair
    them;
  - the sex is set.
  Dates and places that are the same written differently are not offered
  (and are green): `1739-12-19` and *19 de diciembre de 1739* or *14 Jun
  1736*; *Robladillo, Valladolid, España* and *Robladillo, Valladolid,
  Castilla y León, Spain* (same locality, the levels of one found in the
  other, accents, capitals and the country language ignored). A FamilySearch
  date less precise than the Gramps one is not offered either.
  Places follow the Gramps place hierarchy: *Robladillo, Valladolid,
  Castilla y León, Spain* is found as Robladillo inside Valladolid inside
  España, even if Gramps has one level more or less, and only the levels
  that are missing are created, each one inside the one above (a new top
  level is a Country). A place whose whole name is written as is in Gramps
  is reused as before. The whole copy is one transaction
  (one *Undo*), and the person is compared and tagged again.
- **Relatives**: the parents, spouses and children only in FamilySearch
  (dark yellow) are marked with ← too. Copy to Gramps adds them without
  duplicating anybody:
  - a Gramps person already linked to that FamilySearch person is only
    joined to the family;
  - a Gramps person not linked yet that is certainly the same (see [How a
    Gramps person is matched](#how-a-gramps-person-is-matched)) is linked and
    joined; possible matches that are not certain are only in the row menu,
    with what agrees and what is missing;
  - otherwise the relative is downloaded and created, with its names
    (surnames split), sex, events and link, and joined.
  A parent goes to the parent family with that place empty (the one with
  the same other parent), or to a new family; a spouse to a new family; a
  child to the family with the spouse that FamilySearch shows (add the
  spouse first, or both at once). A Gramps relative not linked yet (yellow)
  can be linked from its row. Afterwards the relatives connected, linked
  or created are compared and tagged too, as Compare does.
- The FamilySearch id opens the person on familysearch.org.
- Right-click a relative → *Go to this person in Gramps* (when it is in the
  tree, linked or not) and *Open … in FamilySearch*.
- **Sources**: the FamilySearch sources of the person are listed in their
  own section, green when Gramps already cites them. Copy to Gramps (or
  right-click → *Add the source …*) adds a citation, attached to the person
  and to the events the source supports (Birth, Death…), with the title as
  page, the date, the record URL and the FamilySearch citation in a note.
  The citations are kept as PersonFS kept them (attribute `_FSFTID` = the
  FamilySearch source id, one Source per collection, `FS_coll_<number>`,
  in a Repository "FamilySearch"), so the ones it created are reused.
  Right-click → *Open the record in FamilySearch*.
- **Record hints**: the historical records FamilySearch suggests are listed
  with their collection and confidence (★); right-click → *Open the record
  in FamilySearch* to review and attach it there.
- When FamilySearch suggests possible duplicates they are listed in their
  own section; right-click one → *Compare (and merge) in FamilySearch* opens
  the FamilySearch page that compares both persons, where they can be
  merged.
- Right-click → *Copy the selected rows as text* (or Ctrl+C) and *Copy
  everything as text* put the comparison in the clipboard.
- Only looking at a person never writes to the tree.

Colours: green same; yellow variant or only in Gramps (or a relative not
linked yet); dark yellow only in FamilySearch; orange different; red
contradiction in essential data.

## People views with the FSID

Two more views in the People category, **People (FamilySearch)** (flat
list) and **People Tree (FamilySearch)** (grouped by surname), are the
Gramps People views with an **FSID** column (the FamilySearch ID, attribute
`_FSFTID`) right after the ID. Choose them in the toolbar of the People
category. The column can be sorted, used in the search bar, moved or hidden
with *Configure View*, like the others. The **Tags** column is shown at the
end, and the FamilySearch gramplet is the last tab of the bottom bar (if the
view was opened with an older version, right-click the bottom bar tabs →
*Restore default gramplets*).

## FamilySearch cache

What the tools download from FamilySearch is kept in a cache, so running
Compare again, or Compare after an import, does not download everything
again. The option **Reuse FamilySearch data downloaded in the last days**
(7 by default) sets how old that data may be; **0 downloads everything again**
and refreshes the cache. The results end with how many responses came from
the cache and how many were downloaded.

Merges in FamilySearch are not hidden by the cache: a person with possible
duplicates is always asked again (one small request), and all its data when
it changed, so a person merged into another one is relinked to it.

The cache is one file per tree, `familysearch-sync/<tree id>.sqlite` in the
Gramps user folder (on Windows `%APPDATA%\gramps\gramps60\familysearch-sync`).
It holds what FamilySearch showed you, including living persons, never the
sign-in. It is not part of the tree or its backups, and you can delete it at
any time.

## Sign-in

The first time a tool runs it asks you to sign in with your browser
(two-step verification works):

1. Click **Open FamilySearch** and sign in on the FamilySearch page.
2. On the page titled "FamilySearch Authenticator", copy the whole block under
   "User Info (JWT)".
3. Paste it in the dialog and click **Connect**.

The sign-in lasts until Gramps is closed. It is never saved, and your
password is typed only on the FamilySearch page.

## Moving from PersonFS

FamilySearch Sync keeps what PersonFS wrote in the tree, so nothing has to be
converted:

- the links (`_FSFTID` attribute on persons and events) and the tags
  (`FS_Same`, `FS_Essentials`, … see above);
- the comparison history (the `personfs_stato` table), so Compare goes on
  where PersonFS left it;
- the citations (`_FSFTID` = FamilySearch source id), the `FS_coll_` sources
  and the "FamilySearch" repository, which are reused instead of duplicated;
- the places with a FamilySearch URL, found by it when copying.

Both addons can be installed at the same time. To move:

1. Back up the tree.
2. Install FamilySearch Sync and add the **FamilySearch** gramplet to the
   People view (or use the *People (FamilySearch)* view, which has it).
3. Run *FamilySearch Sync: Compare* on a few persons and check the tags.
4. When you no longer need PersonFS, hide or uninstall it in the Plugin
   Manager. Its settings file (`PersonFS.ini`) is not read and can be deleted.

What PersonFS did and FamilySearch Sync does not (yet): writing to
FamilySearch (sending Gramps data, sources or notes), importing a whole
branch from FamilySearch in one go (FamilySearch Sync imports parents,
spouses and children from the gramplet, person by person), and notes and
memories.

## Requirements

Gramps 6.0 and a FamilySearch account. No extra Python modules: nothing is
installed with pip.

## Tests

From this folder:

```
python -m unittest discover tests
```

## Credits and license

Based on PersonFS © Jean Michault
([jmichault/gramps-kromprogramoj](https://github.com/jmichault/gramps-kromprogramoj)).
FamilySearch Sync © Antonio Arias. GPL v3, see [LICENSE](LICENSE).
