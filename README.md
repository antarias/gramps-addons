# Gramps addons

Addons for [Gramps](https://gramps-project.org/) 6.0.

| Addon | Type | Description |
|---|---|---|
| [PersonFS](source/PersonFS) | Gramplet + tools | FamilySearch integration: compare, import and link persons with the FamilySearch Family Tree, including an **auto-link ancestors** tool and sign-in with the system browser (works with two-step verification). |
| [Implex](source/Implex) | Quick report | Pedigree collapse (implex) per generation. |

## Install from Gramps

1. In Gramps open *Edit → Preferences → Addons* (or the Addon Manager) and add a project:
   - Name: `antarias`
   - URL: `https://raw.githubusercontent.com/antarias/gramps-addons/master`
2. Check for updates and install the addons you want.

## Layout

- `source/<Addon>/`: source code, one folder per addon, plus `make.py` from Gramps.
- `download/`: built `<Addon>.addon.tgz` packages.
- `listings/`: addon index files (`addons-<lang>.json`) read by the Addon Manager.

## PersonFS

PersonFS is written by Jean Michault and comes from
[jmichault/gramps-kromprogramoj](https://github.com/jmichault/gramps-kromprogramoj)
(`fontoj/PersonFS`, branch `gramps60`), imported here with its history.
See [source/PersonFS/README.md](source/PersonFS/README.md) for its tools,
installation and use. Local changes on top of upstream:

- English fallback when the addon has no translation in the user's language
  (instead of the Esperanto source strings).
- Sign-in with the system browser, for accounts with two-step verification.
- New tool *FamilySearch: Auto-link Ancestors*; English tool names in the menus.
- *FamilySearch: Compare*: English tag names (FS_Same, FS_Essentials…) and
  fewer false differences (both surnames, spelling variants, years); the
  red tags mark only contradictions.

Unit tests that do not need Gramps:

```
cd source/PersonFS
python -m unittest discover tests
```

## License

GNU General Public License v3, see [LICENSE](LICENSE). PersonFS keeps its own
[LICENSE](source/PersonFS/LICENSE) (GPL v3).
