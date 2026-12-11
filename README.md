# Gramps addons

Addons for [Gramps](https://gramps-project.org/) 6.0.

| Addon | Type | Description |
|---|---|---|
| [FamilySearch Sync](source/FamilySearchSync) | Tools and gramplet | Compares and links the persons of a Gramps tree with the FamilySearch Family Tree. Tools: **Compare** tags the differences, **Import Ancestors** and **Import Descendants** walk the FamilySearch tree generation by generation (optionally with the collateral lines) and bring the missing relatives into Gramps, or only link those already there (a Gramps person is linked only when a year agrees and nothing contradicts). Gramplet **FamilySearch**: the active person side by side with FamilySearch, search and link or unlink, copy names, sex, events, dates, places (into the place hierarchy) and sources to Gramps without losing data, import the parents, spouses and children only in FamilySearch without duplicating anybody, list record hints and possible duplicates (compare and merge them on FamilySearch). People views with an FSID column. Gramps stays usable while it works, downloads are cached, and sign-in uses your browser (works with two-step verification). Keeps what PersonFS wrote (links, tags, citations, places). |
| [Implex](source/Implex) | Quick report | Pedigree collapse (implex) per generation. |

## Install from Gramps

1. In Gramps open *Edit → Preferences → Addons* (or the Addon Manager) and add a project:
   - Name: `antarias`
   - URL: `https://raw.githubusercontent.com/antarias/gramps-addons/master`
2. Check for updates and install the addons you want.

## Layout

- `source/<Addon>/`: source code, one folder per addon, plus `make.py` from Gramps.
- `download/`: built `<Addon>.addon.tgz` packages (`dev/build_fssync.py`
  builds FamilySearch Sync).
- `listings/`: addon index files (`addons-<lang>.json`) read by the Addon Manager.
- `dev/`: development scripts (packaging, FamilySearch capture, reports).

## FamilySearch Sync, a fork of PersonFS

FamilySearch Sync is a fork of **PersonFS**. PersonFS is written by Jean
Michault and comes from
[jmichault/gramps-kromprogramoj](https://github.com/jmichault/gramps-kromprogramoj)
(`fontoj/PersonFS`, branch `gramps60`), imported here with its history. After
fixing it here (versions 2.1.x: English menus and tags, sign-in with the
browser, an Auto-link Ancestors tool, fewer false differences), it was
rewritten as FamilySearch Sync, and PersonFS itself was removed from this
repository; its code and history remain in the git history (`source/PersonFS`
up to commit `5fb0a07`). Many thanks to Jean Michault.

FamilySearch Sync keeps PersonFS's tags and comparison history, so a tree
compared with PersonFS goes on where it was. If you installed PersonFS from
this repository, it is no longer updated from here: install FamilySearch Sync
instead. See [source/FamilySearchSync/README.md](source/FamilySearchSync/README.md)
for its tools, sign-in, cache and tests, and
[ARCHITECTURE.md](source/FamilySearchSync/ARCHITECTURE.md) for its design.

## License

GNU General Public License v3, see [LICENSE](LICENSE). FamilySearch Sync keeps
its own [LICENSE](source/FamilySearchSync/LICENSE) (GPL v3).
