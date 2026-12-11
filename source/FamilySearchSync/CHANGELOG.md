# Changes

FamilySearch Sync, a rewrite of PersonFS by Jean Michault. Newest first.

## 0.16.2 — 2026-12-11
- The people views are renamed **FS People** (flat list) and **FS Grouped
  People** (grouped by surname); their settings are kept.
- The Gramps People views are hidden while the addon is installed (only in
  memory: they come back if it is uninstalled); *Configure View* →
  FamilySearch shows them again.
- Import Ancestors and Import Descendants: **Skip living persons** (on by
  default); before, living persons were proposed unticked.
- The FamilySearch tags of a person are kept after the user's own tags and in
  order of importance, so the Pedigree view (Show tags) colours a box with the
  most important one.
- README rewritten for users: installation, quick start, what to use for what,
  safety, tag colours, the charts, troubleshooting.

## 0.16.1 — 2026-12-11
- Import: the children of a couple were proposed twice when both parents were
  walked down (descendants of each ancestor); the second row said *Add
  (already linked)* for a person not in Gramps yet. Each child is proposed
  once; a relative repeated in one generation now says *Add (imported
  above)*.

## 0.16.0 — 2026-12-11
- New tool **Import Descendants**: the spouses and the children of each couple,
  generation by generation, as Import Ancestors does upwards.
- Import Ancestors can also bring the descendants of each ancestor (brothers
  and sisters, nephews, cousins), without going down the direct line again.
- Both have **Create the persons that are not in Gramps** (on by default) and
  a limit of persons per run; living persons come unticked.
- **Auto-link Ancestors is removed**: Import Ancestors with *Create* unticked
  does the same (and also joins the Gramps persons already linked).

## 0.15.0 — 2026-12-11
- New tool **Import Ancestors**: climbs the FamilySearch ancestors of a linked
  person and brings the missing ones into Gramps, joining or linking the
  Gramps persons already there; each generation is shown before writing.
- Stricter matching before linking a Gramps person (gramplet relatives,
  Auto-link, Import Ancestors): a year must agree, the generation must make
  sense and the family counts; namesakes without dates are only
  alternatives. In the gramplet, *Create* is the default unless a match is
  certain; Auto-link ticks only certain proposals and says why.

## 0.14.1 — 2026-12-10
- A person merged in FamilySearch gave "HTTP 301": the redirect headers are
  now read whatever their case, and a redirect with only the new id is
  followed too.

## 0.14.0 — 2026-12-10
- Merges in FamilySearch are no longer hidden by the cache: a person with
  possible duplicates is always asked again (one request), and all its data
  when it changed. *Compare (and merge) in FamilySearch* drops both persons
  from the cache.
- Gramplet: a person merged into another one in FamilySearch is relinked at
  once (no need to run Compare), and it says when another Gramps person is
  linked to the same FamilySearch person.

## 0.13.0 — 2026-12-10
- Places are found first by the FamilySearch place URL that PersonFS kept on
  them; new places keep it too.
- README: *Moving from PersonFS* (what is kept, how to move, what is not
  done yet); no longer marked beta in the text.

## 0.12.0 — 2026-12-10
- Gramplet: **Record hints** section with the historical records FamilySearch
  suggests (collection and confidence), opened from the right-click menu.

## 0.11.0 — 2026-12-10
- Gramplet: **Sources** section with the person's FamilySearch sources, green
  when Gramps already cites them. Copying one adds a citation to the person
  and to the events it supports, kept as PersonFS kept them (`_FSFTID`,
  `FS_coll_` sources, FamilySearch repository), so its citations are reused.

## 0.10.0 — 2026-12-10
- Places copied from FamilySearch go into the Gramps place hierarchy: the
  existing levels are reused (one level more or less, English or Spanish
  country names) and only the missing ones are created.

## 0.9.5 — 2026-12-10
- Right URL for *Compare (and merge) in FamilySearch*.

## 0.9.4 — 2026-12-10
- Gramplet: wider Field column.

## 0.9.3 — 2026-12-10
- People (FamilySearch) views: Tags column and the FamilySearch gramplet in
  the bottom bar by default.
- Gramplet: right-click a relative → *Go to this person in Gramps*, *Open in
  FamilySearch*; possible duplicates listed, with *Compare (and merge) in
  FamilySearch*.

## 0.9.2 — 2026-12-10
- People views with an **FSID** column after the Gramps ID: *People
  (FamilySearch)* and *People Tree (FamilySearch)*.

## 0.9.1 — 2026-12-10
- The relatives connected, linked or created by an import are compared and
  tagged.

## 0.9.0 — 2026-12-10
- Gramplet: import the parents, spouses and children only in FamilySearch,
  joining or linking the Gramps person that is already there instead of
  creating a duplicate.

## 0.8.2 — 2026-12-10
- Dates and places that are the same but written differently (formats,
  accents, levels, country language) count as the same.

## 0.8.1 — 2026-12-10
- Gramplet: copy the comparison as text (right-click or Ctrl+C).

## 0.8.0 — 2026-12-10
- Gramplet: copy FamilySearch names, sex, events, dates and places to Gramps
  in one transaction, keeping the replaced data in notes.

## 0.7.0 — 2026-12-10
- Gramplet: search FamilySearch for the person, link, relink and unlink.
- A person is tagged after linking it.

## 0.6.0 — 2026-12-10
- **FamilySearch** gramplet: the active person side by side with
  FamilySearch, with the Compare colours and the hints; Refresh downloads it
  again and updates its tags.

## 0.5.0 — 2026-12-10
- Persistent FamilySearch cache per tree, with *Reuse FamilySearch data
  downloaded in the last days*.
- Auto-link Ancestors compares and tags the persons it links.

## 0.4.1 — 2026-12-10
- Tools: the summary is shown in a Results tab.

## 0.4.0 — 2026-12-09
- First version: the **Compare** and **Auto-link Ancestors** tools, Gramps
  stays usable while they run (progress window with Cancel), sign-in with the
  browser. Same tags and comparison history as PersonFS.
