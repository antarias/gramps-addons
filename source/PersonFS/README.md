# PersonFS: FamilySearch for Gramps

PersonFS connects [Gramps](https://gramps-project.org/) 6.0 with the
[FamilySearch](https://www.familysearch.org/) Family Tree: compare your persons
with FamilySearch, link them, copy data in both directions and import persons.

## A fork of PersonFS by Jean Michault

This is a fork of **PersonFS**, written by Jean Michault and published in
[jmichault/gramps-kromprogramoj](https://github.com/jmichault/gramps-kromprogramoj)
(folder `fontoj/PersonFS`, branch `gramps60`). It was imported here with its
full history and keeps its license (GPL v3, see [LICENSE](LICENSE)).

Changes in this fork:

- **New tool *FamilySearch: Auto-link Ancestors*** (see below).
- **Ready for two-step verification (MFA)**: sign-in with the system
  browser, so accounts that receive a verification code (by e-mail or
  otherwise) can connect. The gramplet and the three tools share the same
  sign-in and the same session.
- **English interface** when the addon has no translation in your language
  (the original showed its Esperanto source texts), English tool names in the
  menus and English names for the comparison tags.
- **Better comparison**: both surnames are compared, spelling variants and
  abbreviations are tolerated, years are compared, and the red tags mark only
  real contradictions.

The plugin ids are the same as in the original, so this version replaces the
original one; do not install both.

## What it contains

| Element | Where | What it does |
|---|---|---|
| **FS** gramplet | People view, sidebar or bottombar | Compares the active person with FamilySearch, links it, copies data, searches FamilySearch, shows possible duplicates. |
| **FamilySearch: Import** | *Tools → Family Tree Processing* | Imports a FamilySearch person with generations of ancestors and descendants. |
| **FamilySearch: Compare** | *Tools → Family Tree Processing* | Compares every person linked to FamilySearch and tags the differences. |
| **FamilySearch: Auto-link Ancestors** | *Tools → Family Tree Processing* | Climbs your ancestors and proposes links with FamilySearch persons. |

A Gramps person is linked to FamilySearch by an attribute named `_FSFTID`
whose value is the FamilySearch ID (for example `L8P5-F5N`).

## Installation

### Requirements

- Gramps 6.0.
- A FamilySearch account.
- The Python modules `requests` and `gedcomx_v1`. PersonFS installs them
  automatically with pip the first time it runs.

### From the Addon Manager

1. In Gramps open the Addon Manager (*Edit → Addon Manager*, or the puzzle
   icon in the toolbar).
2. In the **Projects** tab, add a project:
   - Name: `antarias` (any name)
   - URL: `https://raw.githubusercontent.com/antarias/gramps-addons/master`
3. In the **Addons** tab, search for **PersonFS** and click **Install**.
4. Restart Gramps.

If you had the original PersonFS installed from the `jmichault` project, this
version replaces it. Back up your family tree first: the tools write links
and tags into it.

### Sign-in (two-step verification / MFA supported)

PersonFS works with FamilySearch accounts that have **two-step verification
(MFA)** enabled; you do not need to turn it off.

The first time a FamilySearch function is used (the FS gramplet or any of the
tools), PersonFS asks for your FamilySearch user name and password. If the
password sign-in is not possible (for example because your account has
two-step verification, or you leave the password empty), it offers to sign in
with your browser:

1. Click **Open FamilySearch**; the sign-in page opens in your browser.
2. Sign in there, including the verification code.
3. Copy the text the final page shows and paste it in the dialog.
4. Click **Connect**.

The gramplet and the tools share this session, which lasts until Gramps is
closed. If you cancel the sign-in started by the gramplet, it does not ask
again at every person; open the gramplet preferences to sign in again.

With MFA, leaving the password empty in the preferences goes straight to the
browser sign-in. If a password is stored, PersonFS notices the first time that
FamilySearch asks for a verification code, remembers it (`fs_mfa` in
PersonFS.ini) and from then on skips the password attempt, so the sign-in
window opens at once. While PersonFS talks to FamilySearch (signing in,
checking what you pasted, loading the first person) a small window says what
it is doing, so Gramps does not look frozen. Your password and the verification code are typed only on
the FamilySearch page.

## The FS gramplet

Add it in the **People** view: click the small arrow at the right of the
sidebar or bottombar tabs, choose *Add a Gramplet* and then **FS**.

For the active person it shows, side by side, the Gramps and FamilySearch
data: names, sex, birth, baptism, death and burial, parents, spouses,
children and other events. The first column shows the status of each line:

- **green**: same data on both sides;
- **yellow**: written differently (spelling, abbreviation, a second surname
  missing), or present only in Gramps;
- **dark yellow**: present only in FamilySearch;
- **orange**: present on both sides but different (for relatives: linked in
  Gramps to someone FamilySearch does not show in that role);
- **red**: contradiction in the essential data (different name, sex, or
  years of birth or death more than two years apart).

From the gramplet you can also:

- open the FamilySearch page of the person (click the ID);
- search FamilySearch and link the person, or create it there if it does
  not exist;
- see the possible duplicates found by FamilySearch and open their merge page;
- launch the import of the person with ancestors and descendants;
- copy names or events to or from FamilySearch (tick the last column, then
  right-click);
- switch to the "Notes" or "Sources" mode to compare notes or sources.

## FamilySearch: Import

Imports a FamilySearch person into Gramps. Choose:

- the FamilySearch ID to start from;
- the number of generations of ancestors and of descendants;
- whether to skip persons already in Gramps, and whether to add spouses,
  sources and notes.

Try it with one or two persons first to see how the imported data looks.

## FamilySearch: Compare

Goes through the persons of a filter (all by default) that are linked to
FamilySearch, compares them like the gramplet does and sets these tags:

| Tag | Meaning | What to do |
|---|---|---|
| `FS_Same` | Nothing contradicts FamilySearch. Differences in spelling, a year or two apart, or data on one side only do not count. | Nothing. |
| `FS_Essentials` | The name, the sex or a year of birth, baptism, death or burial contradicts FamilySearch: a clearly different name, another sex, or years more than two apart. | Check which side is right. If the link is wrong, unlink the person. |
| `FS_Names` | One of the other names (alternative, married…) contradicts FamilySearch. | Copy or correct the name on the wrong side. |
| `FS_Parents` | A parent in Gramps is linked to a different person than the parent FamilySearch shows. | Fix the parent's link, or the parents, on the wrong side. |
| `FS_Family` | A spouse or child in Gramps is linked to a person FamilySearch does not show as spouse or child, or a family event contradicts it. | Usually a duplicate or a wrong link in FamilySearch. |
| `FS_Facts` | Another event (residence, occupation…) has a date more than two years apart. | Check the event. |
| `FS_Duplicates` | FamilySearch suggests possible duplicates of the person. | Review them and merge them in FamilySearch. |
| `FS_Records` | FamilySearch suggests historical records (hints) for the person. | Review them and attach the right ones in FamilySearch. |
| `FS_Confirmed` | Set by hand with the check box of the gramplet: you checked the person and accept it as it is. | Nothing; untick it to review it again. |
| `FS_ChangedInGramps` | The person was changed in Gramps after the last comparison in which it matched FamilySearch. | Compare it again in the gramplet. |
| `FS_ChangedInFS` | The person was changed in FamilySearch after the last comparison in which it matched. | Compare it again and bring over what is new. |

`FS_Same` and the contradiction tags (`FS_Essentials`, `FS_Names`,
`FS_Parents`, `FS_Family`, `FS_Facts`) exclude each other; `FS_Duplicates`,
`FS_Records` and the change tags can come with any of them.

The tags follow the colours of the gramplet: only red (essential data) and
orange (other data) set a tag; green and yellow never do.

Data present on one side only is not tagged; it shows in yellow in the
gramplet. Tags created by older versions with Esperanto names (`FS_Esenco`,
`FS_Gepatro`…) are renamed the first time the tool runs.

Options: *Number of days* skips persons compared less than that many days ago,
and *Force comparison* (on by default) compares everyone anyway. Without
*Force comparison*, a person whose own record has changed neither in Gramps
nor in FamilySearch since the last comparison keeps its tags and is not
downloaded again, which makes later runs much faster; changes made only to
relatives or families are not noticed then, so force the comparison after
linking or fixing relatives. The tool can be cancelled.

To see the tags, add the **Tag** column in the People view
(*View → Configure…*) or use the **Tag** field of the filter sidebar.

## FamilySearch: Auto-link Ancestors

Starting from a person already linked to FamilySearch, it climbs the tree one
generation at a time. For each Gramps parent not linked yet it looks at the
parents FamilySearch shows for the child and scores the match: given names
and surnames (tolerating spelling variants such as Pavón/Pabón or
Hidalgo/Ydalgo and abbreviations such as Mª), sex, and years of birth and
death.

Before writing anything it shows the proposals of each generation: high
matches come ticked, medium ones unticked, and you decide. At the end it
reports:

- new links and parents that were already linked;
- conflicts (a parent linked to a different person) and rejected proposals;
- parents only in Gramps (missing in FamilySearch) and parents only in
  FamilySearch (which you can import).

Options: the start person, the number of generations and whether to tick the
medium matches too.

## Suggested way of working

1. Add the **FS** gramplet, go to yourself (or the oldest person you know
   well) and link it: search FamilySearch from the gramplet and use *Link*.
2. Run **FamilySearch: Auto-link Ancestors** from that person.
3. Run **FamilySearch: Compare** and review, with the tag filter, the persons
   tagged `FS_Essentials`, `FS_Parents`, `FS_Family`, `FS_Facts` and
   `FS_Names` in the gramplet.
4. Review `FS_Duplicates` (merge them in FamilySearch) and `FS_Records`
   (attach the records in FamilySearch).
5. Use **FamilySearch: Import** for the ancestors that exist only in
   FamilySearch, then check the places it created and merge them with yours.

## Tests

Unit tests that do not need Gramps:

```
python -m unittest discover tests
```

## Credits and license

PersonFS © Jean Michault, GPL v3. Changes in this fork © Antonio Arias, GPL v3.
