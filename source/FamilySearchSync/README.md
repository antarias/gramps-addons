# FamilySearch Sync for Gramps

> **Moved** to [antarias/gramps-familysearch-sync](https://github.com/antarias/gramps-familysearch-sync).
> This copy stays at 0.16.2 and is no longer updated.

FamilySearch Sync compares and links the persons of a
[Gramps](https://gramps-project.org/) 6 family tree with the
[FamilySearch](https://www.familysearch.org/) Family Tree, and brings
FamilySearch data and relatives into Gramps without duplicating anybody.
It only reads FamilySearch: nothing is ever written to the FamilySearch tree.

It is a fork of **PersonFS** by Jean Michault (see [Credits](#credits-and-license)),
and it keeps what PersonFS wrote in a tree. What changed in each version is in
[CHANGELOG.md](CHANGELOG.md).

## Installation

1. In Gramps open the **Addon Manager** (*Edit → Preferences → Addons*) and add
   a project:
   - Name: `antarias`
   - URL: `https://raw.githubusercontent.com/antarias/gramps-addons/master`
2. Check for updates and install **FamilySearch Sync**.
3. Restart Gramps.

You need Gramps 6.0 and a FamilySearch account. Nothing else is installed.

## Quick start

1. **Back up your tree** (*Family Trees → Make Backup…*).
2. Open the People category: the **FS People** view has an FSID column and the
   **FamilySearch** gramplet in its bottom bar.
3. Select a person and, in the gramplet, click **Search…**. Sign in when asked
   (see [Sign-in](#sign-in)), choose the right FamilySearch person and link it.
   The gramplet then shows both side by side.
4. Run **Tools → Family Tree Processing → FamilySearch Sync: Compare** to tag
   every linked person with what differs.
5. To bring a branch from FamilySearch, run **FamilySearch Sync: Import
   Ancestors** (or **Import Descendants**) from a linked person, with few
   generations the first time.

## What to use for what

| I want to… | Use |
|---|---|
| link one person and see it next to FamilySearch | the gramplet: **Search…** |
| copy a name, date, place, event or source from FamilySearch | the gramplet: select the rows → **Copy to Gramps** |
| add a missing parent, spouse or child | the gramplet: its row → **Copy to Gramps** |
| bring the ancestors of a person (and their brothers, sisters, cousins) | **Import Ancestors** |
| bring the descendants of a person | **Import Descendants** |
| only link the persons already in Gramps, creating nobody | an import tool with **Create the persons that are not in Gramps** unticked |
| know which linked persons differ from FamilySearch | **Compare**, then the tags (FS People view, filters) |
| see who is linked while browsing the charts | [tag colours in the charts](#linked-persons-in-the-charts) |
| review a possible duplicate or a historical record | the gramplet: right-click its row → open it in FamilySearch |

## Safety

- Nothing is written to FamilySearch.
- Nothing in Gramps is overwritten: a replaced name becomes an alternate name,
  a replaced date or place is kept in a note on the event.
- Every change is shown before it is written, and each step is one
  transaction: *Edit → Undo* takes it back (one copy in the gramplet, one
  generation in an import).
- A wrong link is removed with **Unlink** in the gramplet.
- Back up the tree before a first big import.

## Tools

The tools are in *Tools → Family Tree Processing*. While they run, Gramps
stays usable: a small window shows the progress and has a **Cancel** button;
what was done before cancelling is kept. The summary is in the tool window's
**Results** tab.

### FamilySearch Sync: Compare

Compares every person of a filter (all by default) that is linked to
FamilySearch (attribute `_FSFTID`) and sets these tags:

| Tag | Colour | Meaning |
|---|---|---|
| `FS_Same` | green | Nothing contradicts FamilySearch. |
| `FS_Confirmed` | green | Confirmed by hand in PersonFS (kept, never set). |
| `FS_ChangedInGramps` / `FS_ChangedInFS` | yellow | The person changed in Gramps / in FamilySearch after the last comparison in which it matched. |
| `FS_Essentials` | red | Name, sex or a year of birth, baptism, death or burial contradicts FamilySearch (years more than 2 apart). |
| `FS_Parents` | red | A Gramps parent is linked to someone who is not a parent in FamilySearch, while FamilySearch shows another one. |
| `FS_Family` | red | A spouse or child is linked to someone FamilySearch does not show as spouse or child, or a marriage year differs by more than 2. |
| `FS_Facts` | red | Another event, linked to a FamilySearch fact, has a year more than 2 apart. |
| `FS_Names` | red | Reserved; other names are shown but never tagged. |
| `FS_Duplicates` | red | FamilySearch suggests possible duplicates. |
| `FS_Records` | red | FamilySearch suggests historical records (kept as it was when they cannot be read). |

The colours can be changed in *Edit → Tag → Organize Tags*. A person can have
several of these tags; they are kept after your own tags and in this order,
from the least to the most important, so a chart that colours a person with
its last tag shows the most important one: `FS_Confirmed`, `FS_Same`,
`FS_Records`, `FS_Duplicates`, `FS_ChangedInGramps`, `FS_ChangedInFS`,
`FS_Names`, `FS_Facts`, `FS_Family`, `FS_Parents`, `FS_Essentials`. (A person
tagged before this order existed is reordered the next time it is compared.)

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

You see each generation before anything is written (*Tick all* / *Untick
all*; the *Why* column says what agrees and what is missing). An unticked
relative stops its line; *Stop* ends the run. Each generation is one
transaction (one *Undo*). Options:

- **Create the persons that are not in Gramps** (on): untick it to only link
  and join the Gramps persons already there; the summary lists the missing
  ones. (This replaces the former *Auto-link Ancestors* tool.)
- **Also the descendants of each ancestor** (Import Ancestors, 0): after the
  ancestors, it goes down that many generations from the start person and
  each ancestor, without going down the direct line again: 1 brings the
  brothers and sisters of each one, 2 also their children (nephews, cousins).
- **Skip living persons** (on): living relatives are not created; the summary
  lists them and their lines stop there.
- **Stop after this many persons** (200): the run stops after the generation
  that reaches it.
- **Add the FamilySearch sources** of the persons imported (off), and
  **Compare and tag** them at the end (on, reusing the data already
  downloaded).

Going up, only one FamilySearch parent set is followed: the only one, or the
one that agrees with the Gramps parents; when there are several, the summary
lists them and that line stops. Going down, a child is joined to the family
of the couple FamilySearch shows, so the spouse comes first (the same
generation). Spouses are not followed further down, only the children.

### How a Gramps person is matched

Before linking a Gramps person to a FamilySearch person (the import tools and
importing relatives in the gramplet), a similar name is not enough:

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

It is the last tab of the bottom bar in the FS People views; in other views,
right-click the tabs → *Add a gramplet* → *FamilySearch*. It shows the active
person next to its FamilySearch person, by sections (essentials, other names,
parents, spouses and children, other events, sources, record hints, possible
duplicates).

Colours: green same; yellow variant or only in Gramps (or a relative not
linked yet); dark yellow only in FamilySearch; orange different; red
contradiction in essential data. Rows marked ← can be copied to Gramps.

- **Search…** finds the person in FamilySearch (with the name, dates, parents
  and spouse from Gramps, which you can change) and links the one you choose;
  you can also paste a FamilySearch ID or URL. *Linked to* warns of a
  candidate already linked to another Gramps person.
- **Refresh** downloads this person again and updates its tags.
- **Copy to Gramps** copies the selected rows after showing what will change:
  names, sex, events, dates, places, sources and relatives (parents, spouses,
  children). Right-click a row for the other choices. See [Details](#details).
- **Unlink** removes the link, the FamilySearch tags and the comparison
  status (nothing changes in FamilySearch).
- Right-click a row: *Go to this person in Gramps*, *Open … in FamilySearch*,
  *Compare (and merge) in FamilySearch* for a possible duplicate, *Open the
  record in FamilySearch* for a source or a record hint, *Copy as text*.
- The FamilySearch ID opens the person on familysearch.org.
- A person already compared shows at once, even without signing in. Only
  looking never writes to the tree.

## People views with the FSID

**FS People** (flat list) and **FS Grouped People** (grouped by surname) are
the Gramps People views with an **FSID** column (the FamilySearch ID) right
after the ID, the **Tags** column at the end and the FamilySearch gramplet in
the bottom bar. The FSID column can be sorted, searched, moved or hidden with
*Configure View*, like the others. (If a view was opened with an older
version, right-click the bottom bar tabs → *Restore default gramplets*.)

**The Gramps People views are hidden** while FamilySearch Sync is installed,
because these two do everything they do. They are hidden only in memory,
never in Gramps' own settings, so they come back by themselves if the addon is
uninstalled. To show them again with the addon installed: *Configure View* in
FS People → **FamilySearch** tab → untick **Hide the Gramps People and
Grouped People views**, and restart Gramps.

## Linked persons in the charts

The charts can show at a glance who is linked and how it compares, through the
[tag colours](#familysearch-sync-compare):

- **Pedigree**: *Configure View* → tick **Show tags**. Each person's box takes
  the colour of its most important FamilySearch tag.
- **Graph View** (an addon): *Configure View* → tick **Show tags**. Each box
  gets a row of small squares, one per tag.

The fan charts do not use tags. A person linked but never compared has no
FamilySearch tag yet: run Compare (or Refresh in the gramplet) to tag it.

## Sign-in

The first time FamilySearch is needed, a dialog asks you to sign in with your
browser (two-step verification works):

1. Click **Open FamilySearch** and sign in on the FamilySearch page.
2. On the page titled "FamilySearch Authenticator", copy the whole block under
   "User Info (JWT)".
3. Paste it in the dialog and click **Connect**.

The sign-in lasts until Gramps is closed. It is never saved, and your
password is typed only on the FamilySearch page.

## FamilySearch cache

What is downloaded from FamilySearch is kept in a cache, so running Compare
again, or Compare after an import, does not download everything again. The
option **Reuse FamilySearch data downloaded in the last days** (7 by default)
sets how old that data may be; **0 downloads everything again**. The results
end with how many responses came from the cache.

Merges in FamilySearch are not hidden by the cache: a person with possible
duplicates is always asked again, so a person merged into another one is
relinked to it.

The cache is one file per tree, `familysearch-sync/<tree id>.sqlite` in the
Gramps user folder (on Windows `%APPDATA%\gramps\gramps60\familysearch-sync`).
It holds what FamilySearch showed you, including living persons, never the
sign-in. It is not part of the tree or its backups, and you can delete it at
any time.

## Troubleshooting

| Problem | What to do |
|---|---|
| It asks to sign in again | The sign-in ended (Gramps was closed or FamilySearch expired it): sign in again; nothing is lost. |
| A person was linked to the wrong FamilySearch person | Gramplet → **Unlink**, then **Search…** to link the right one. |
| An import created or joined something wrong | *Edit → Undo* (one generation at a time). |
| FamilySearch merged two persons | Nothing to do: the link follows the merge at the next Refresh or Compare. |
| The data looks old | **Refresh** in the gramplet, or run the tool with the cache days at 0. |
| The Gramps People views are gone | They are hidden on purpose: see [People views](#people-views-with-the-fsid). |
| No tag colours in Pedigree | Tick *Show tags* in its *Configure View*; a person never compared has no tag. |
| Something else | Note what you did and the error, and open an issue at [antarias/gramps-addons](https://github.com/antarias/gramps-addons/issues). |

## Moving from PersonFS

FamilySearch Sync keeps what PersonFS wrote in the tree, so nothing has to be
converted:

- the links (`_FSFTID` attribute on persons and events) and the tags;
- the comparison history (the `personfs_stato` table), so Compare goes on
  where PersonFS left it;
- the citations (`_FSFTID` = FamilySearch source id), the `FS_coll_` sources
  and the "FamilySearch" repository, which are reused instead of duplicated;
- the places with a FamilySearch URL.

Both addons can be installed at the same time. To move:

1. Back up the tree.
2. Install FamilySearch Sync and open the **FS People** view.
3. Run *FamilySearch Sync: Compare* on a few persons and check the tags.
4. When you no longer need PersonFS, hide or uninstall it in the Plugin
   Manager. Its settings file (`PersonFS.ini`) is not read and can be deleted.

What PersonFS did and FamilySearch Sync does not (yet): writing to
FamilySearch (sending Gramps data, sources or notes), and notes and memories.

## Details

**Names.** A FamilySearch name becomes the primary name, and the old primary
name, with its citations, becomes an alternate name (or, from the menu, it is
added as an alternate name). The surnames are kept separate, split as in
Gramps when they are the same words (`Pérez Gómez` → `Pérez` + `Gómez`;
particles such as *de la* go to the surname prefix). Other FamilySearch names
are added as alternate names.

**Events, dates and places.** An event only in FamilySearch is added; the
date or place of an event is set, and a replaced date or place is kept in a
note on the event. The event remembers its FamilySearch fact, so later
comparisons pair them. Dates and places that are the same written
differently are not offered: `1739-12-19` and *19 de diciembre de 1739*;
*Robladillo, Valladolid, España* and *Robladillo, Valladolid, Castilla y
León, Spain* (same locality, the levels of one found in the other, accents,
capitals and the country language ignored). A FamilySearch date less precise
than the Gramps one is not offered either.

**Place hierarchy.** *Robladillo, Valladolid, Castilla y León, Spain* is found
as Robladillo inside Valladolid inside España, even if Gramps has one level
more or less; only the missing levels are created, each one inside the one
above (a new top level is a Country). A place whose whole name is written as
is in Gramps is reused.

**Relatives.** A parent goes to the parent family with that place empty (the
one with the same other parent), or to a new family; a spouse to a new
family; a child to the family with the spouse FamilySearch shows (add the
spouse first, or both at once). The relatives connected, linked or created
are compared and tagged too.

**Sources.** A FamilySearch source becomes a citation attached to the person
and to the events it supports (Birth, Death…), with the title as page, the
date, the record URL and the FamilySearch citation in a note. Citations are
kept as PersonFS kept them (attribute `_FSFTID` = the FamilySearch source id,
one Source per collection, `FS_coll_<number>`, in a Repository
"FamilySearch"), so the ones it created are reused. Green in the gramplet
means Gramps already cites it.

**Record hints** show only the title, the collection, the confidence (★) and
a link: review and attach them on FamilySearch.

## Credits and license

FamilySearch Sync is a fork of **PersonFS**, the FamilySearch addon for Gramps
written by Jean Michault, from
[jmichault/gramps-kromprogramoj](https://github.com/jmichault/gramps-kromprogramoj)
(`fontoj/PersonFS`, branch `gramps60`). It was imported into this repository
with its history and rewritten as FamilySearch Sync to be reliable, tested
and to keep Gramps responsive (see [ARCHITECTURE.md](ARCHITECTURE.md), which
also explains how to run the tests). Its name and year matching, its tags and
its comparison history are kept. Many thanks to Jean Michault.

FamilySearch Sync © Antonio Arias; PersonFS © Jean Michault. GPL v3, see
[LICENSE](LICENSE).
