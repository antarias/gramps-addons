# FamilySearch Sync: architecture

FamilySearch Sync is a Gramps 6 addon that compares, links and imports
between a Gramps family tree and the FamilySearch Family Tree. It replaces
PersonFS (Jean Michault's addon, forked in `source/PersonFS`), whose code it
reuses where that code is sound. GPL v3; credit to Jean Michault.

## Why a rewrite

The bugs fixed in PersonFS 2.1.x came from its structure, not from single
lines:

- **Global mutable state**: `tree._FsSeanco`, `PersonFS.fs_Tree` and the
  `gedcomx_v1` class-level indexes. A relationship was linked to a person
  only if that person had already been downloaded, so the result of a
  comparison depended on download order (false `FS_Family`/`FS_Parents`).
- **One function did everything**: download, comparison, GTK rows and tag
  writing in `kompariFsGr`, with the tags read back through `locals()`.
- **Network on the GTK thread**: Gramps freezes during every request.
- **pip at runtime** (`instdep`): unreliable in Gramps AIO on Windows.
- Esperanto identifiers, no tests, name copies that lose data.

## Layers

Each layer only imports the ones above it in this list. PersonFS itself was
removed from this repository in 0.5.0; the paths `source/PersonFS/...` below
refer to its git history.

| # | Layer | Package | Depends on | Gramps? |
|---|---|---|---|---|
| 1 | FamilySearch client | `fssync/fsclient/` | stdlib | no |
| 2 | Neutral model | `fssync/model.py` | stdlib | no |
| 3 | Gramps adapter | `fssync/gramps_adapter/` | 2, Gramps | yes |
| 4 | Comparison engine | `fssync/compare/` | 2, `matching.py` | no |
| 5 | Services | `fssync/services/` | 1–4 | yes (via 3) |
| 6 | UI (gramplet, tools) | top level `*.py`, `*.gpr.py` | 5 | yes |

Everything lives in one package, `fssync`, so module names cannot clash with
other addons in Gramps' `sys.path` (PersonFS used flat names like `tree`).

1. **FamilySearch client** (`fsclient/`). `urllib` + `json` only, no
   `requests`, no `gedcomx_v1`. A `Session` object (bearer token, timeout,
   retries) is passed explicitly; there are no globals. It handles
   `429 Retry-After`, retries on 5xx/network errors, `301` +
   `X-Entity-Forwarded-Id` (merged persons: the new id is reported to the
   caller), `401` → `SessionExpired`, `410` → `PersonDeleted`. Redirects are
   followed by hand and only to FamilySearch hosts, so the token never goes
   elsewhere. Responses come from a **source**: `NetworkSource(session)` or
   `CaptureSource(folder)` (files saved by `dev/fs_capture.py`), so tests and
   offline work never touch the network. `parse.py` turns the JSON into the
   neutral model. The token is never logged or printed.
2. **Neutral model** (`model.py`). Plain dataclasses shared by both sides:
   `PersonView` (id, gender, living, names with given name and a list of
   surnames, facts with date/place/value, parent families, spouse families
   with their facts and children, duplicate/record hints) and `Relative`
   (a short summary of a relative: id, name, years). **Relatives are
   explicit per person**: a person's parents are read from the
   child-and-parents relationships *where that person is the child*, in the
   responses for that person. Nothing depends on what was downloaded before.
3. **Gramps adapter** (`gramps_adapter/`). `reader.py` turns a Gramps person
   and its families into a `PersonView` (surnames kept separate, `_FSFTID`
   attribute = FamilySearch id, event types mapped to GEDCOM X types with the
   table taken from PersonFS `fs_constants.py`). `writer.py` makes small
   writes, each in the caller's transaction or its own: link/unlink
   (`_FSFTID`), status tags (old Esperanto names renamed), and data copied
   from FamilySearch, which is always added (alternate names, new events);
   an existing date or place is replaced only on request and then kept in a
   note on the event. Tag and link changes keep the person's "last changed"
   time. `status.py` reads and writes the PersonFS table `personfs_stato`
   unchanged.
4. **Comparison engine** (`compare/`). Pure functions:
   `compare(gramps_view, fs_view) -> list[Difference]` and
   `tags_for(differences, ...) -> set[str]`. A `Difference` has section,
   field, Gramps value, FamilySearch value, colour and kind. Name and year
   similarity come from PersonFS `matching.py` (copied unchanged with its
   tests).
5. **Services** (`fssync/services/`). Compare and Import (ancestors and descendants)
   as plain classes that take the database and a per-run `Cache` of
   FamilySearch persons. Their steps are of two kinds: *fetch* steps only use
   the network and may run in a worker thread; *plan/apply* steps read and
   write Gramps and run in the GTK thread. They call the engine and write
   through the adapter.
6. **UI** (`fssync/ui/`, `FamilySearchSyncTools.py`). The tools collect
   options and show progress and results. A `Job` runs the work in a thread;
   `job.main(f)` runs a Gramps step in the GTK thread (via `GLib.idle_add`)
   and returns its result, so the worker code stays linear. A small progress
   window with Cancel is shown; changing the open tree cancels the run.
   Sign-in (`fssync/auth.py` + `ui/signin.py`): the pasted block is checked
   in a worker thread; the session lives only in memory (`SignIn`). For
   development, `FSSYNC_CAPTURE=<capture folder>` reads a capture instead of
   the network.

## Colours and tags

Kept from PersonFS (see its README):

| Colour | Meaning |
|---|---|
| green | same on both sides |
| yellow | written differently, or only in Gramps (or a relative not linked yet) |
| dark yellow | only in FamilySearch |
| orange | on both sides but different (a relative linked to a person FamilySearch does not show in that role) |
| red | contradiction in essential data (name, sex, years of birth/christening/death/burial more than 2 apart) |

Only red and orange set a tag. Section → tag: essentials → `FS_Essentials`,
other names → `FS_Names`, parents → `FS_Parents`, spouses/children/family
events → `FS_Family`, other events → `FS_Facts`. No tag → `FS_Same`.
`FS_Duplicates` and `FS_Records` come from the FamilySearch hints; when a
hint could not be read, the current tag is kept. A Gramps parent is accepted
if it is *any* FamilySearch parent of the person; spouses and children are
compared against *all* the person's FamilySearch relationships.

## Kept from PersonFS

- `matching.py` (name/year similarity, Iberian spelling variants, tests).
- Auto-link logic (`autolink.py`), ported in phase 4.
- The `personfs_stato` table and the tag names (`fs_db.TAG_NAMES`): read and
  kept, so existing trees keep their history; Esperanto tag names are renamed.
- Sign-in with the system browser: the user signs in on FamilySearch and
  pastes the "User Info (JWT)" block; its `sessionId` is the bearer token.
  App key `a02j000000KTRjpAAH`, redirect
  `https://misbach.github.io/fs-auth/index_raw.html`.
- The fact type mapping of `fs_constants.py`.

## Dropped

`gedcomx_v1`, `instdep` (pip at runtime), `requests`, Selenium /
`minibrowser` / `getcode`, password sign-in, Esperanto identifiers and
strings, global state.

## Phases

0. This document.
1. `fsclient/` + `model.py`, with tests on anonymised fixtures.
2. `compare/` + `gramps_adapter/reader.py`; run over the capture and the test
   tree and explain every difference with the PersonFS tags
   (`dev/compare_report.py`).
3. Gramps writer: link/unlink, tags, `personfs_stato`, copy single fields
   (done; `compare.tags.change_tags` keeps the PersonFS change tags).
4. Compare and Auto-link tools on the services, non-blocking, with progress
   and cancel (done, 0.4.0 beta: `FamilySearchSyncTools.py`, `fssync/services`,
   `fssync/ui`, `fssync/auth.py`; installable next to PersonFS).
   0.5.0: persistent cache of FamilySearch responses
   (`fsclient/store.py`: `ResponseStore` + `CachedSource`, one SQLite file
   per tree in `<Gramps user folder>/gramps60/familysearch-sync`, placed by
   `ui/cache.py`), option "Reuse FamilySearch data downloaded in the last
   days", and Auto-link compares and tags the persons it links. PersonFS
   removed from the repository (it stays in the git history).
5. Gramplet: side-by-side view, sign-in, copy actions; Import.
   0.6.0: `FamilySearchSyncGramplet.py`, read-only side-by-side view of the
   active person through the cache (`fsclient.store.source_for`: offline
   `StoredSource` when not signed in, Refresh for one person), rows grouped
   by `fssync/ui/rows.py` (no GTK, tested).
   0.7.0: link, relink and unlink from the gramplet. `fsclient/search.py`
   (SearchQuery -> /platform/tree/search, parse_search -> SearchHit with
   parents and spouses), `compare/candidates.py` (query_for, rank: pure),
   `services/search.py` (linked_index, link, unlink), `ui/search.py`
   (SearchDialog).
   0.8.0: copy from FamilySearch to Gramps. `compare/copy.py` plans the
   CopyActions of a comparison row (pure: primary/alternate name with
   surnames split, sex, add event, event date/place); `services/copy.py`
   applies them with the writer (`set_primary_name`, `set_gender`, …) in
   the caller's transaction; the gramplet offers them per row (← mark,
   Copy to Gramps, right-click menu).
   0.8.1-0.8.2: rows as text; `compare/equivalence.py` (same dates and
   places written differently).
   0.9.0: import relatives. `services/relatives.py` plans CONNECT / LINK /
   CREATE / LINK_ONLY for the relative rows (Gramps candidates scored with
   matching), fetch() downloads the persons to create, apply() joins them
   with `writer.create_person`, `new_family`, `set_parent`, `add_child`.
   0.9.1: the relatives joined are compared and tagged after an import.
   0.9.2: `FamilySearchSyncViews.py`, People views (list and tree) whose
   models insert an FSID column (15) before the tag colour (16).
   0.9.3: Tags column and the gramplet by default in those views;
   `PersonView.duplicates` (from the matches response) listed in the
   gramplet, with *Compare (and merge) in FamilySearch*; *Go to this person
   in Gramps* for the relative rows.
   0.10.0: `compare/places.py` plans where a place text goes in the place
   hierarchy (PlaceIndex: levels from the top, two levels of slack);
   `writer.find_or_add_place` creates only the missing levels with PlaceRefs.
   0.11.0: sources. `FsClient.person_view(sources=True)` (the gramplet only)
   parses the sources response into `FsSource`; `gramps_adapter/sources.py`
   writes them as PersonFS did (citation _FSFTID, FS_coll_ sources,
   FamilySearch repository); `services/sources.py` rows and actions.
   0.12.0: `PersonView.record_hints` (RecordHint: URL, collection title and
   confidence only, as FamilySearch allows) listed in the gramplet. The
   record-matches service answers 200 with a normal sign-in; the 403 was
   only in the old capture.
   0.13.0: `Fact.place_id` (FamilySearch place description id): places are
   found first by the URL PersonFS kept on them, and new ones get it too.
   README: moving from PersonFS.
   0.14.x: merges followed through the cache (persons with possible
   duplicates asked again), case-insensitive redirect headers.
   0.15.0: `compare/linking.py` (judge: name score, a dated year, generation,
   family evidence -> proposable / certain), used by relatives.plan,
   AutoLinkService and the new `services/importer.py` (Import Ancestors,
   reusing relatives.apply to create and join parents).
   0.16.0: importer walks down too (build_down: spouses, then the children of
   each couple; `stop` keeps collateral walks off the direct line), `create`
   off replaces Auto-link (services/autolink.py removed).
   Next: release 1.0 once 0.10-0.13 are tested in a real tree.
6. Retire PersonFS (migration note in the README: done), release 1.0.

## Tests

`python -m unittest discover tests` from `source/FamilySearchSync`. Fixtures
in `tests/fixtures/` are built from the capture with names, ids and places
replaced (`dev/make_fixtures.py`); the raw capture is personal data and is
never committed. Tests of the Gramps adapter are skipped when Gramps cannot
be imported.
