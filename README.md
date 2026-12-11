# Gramps addons

Addons for [Gramps](https://gramps-project.org/) 6.0.

| Addon | Type | Description |
|---|---|---|
| [Implex](source/Implex) | Quick report | Pedigree collapse (implex) per generation. |

> **FamilySearch Sync** (the successor of PersonFS) has moved to its own
> repository, [antarias/gramps-familysearch-sync](https://github.com/antarias/gramps-familysearch-sync).
> To install or update it, add this project in the Gramps Addon Manager:
> `https://raw.githubusercontent.com/antarias/gramps-familysearch-sync/main`.
> Its history up to the move is also in this repository's git history.

## Install from Gramps

1. In Gramps open *Edit → Preferences → Addons* (or the Addon Manager) and add a project:
   - Name: `antarias`
   - URL: `https://raw.githubusercontent.com/antarias/gramps-addons/master`
2. Check for updates and install the addons you want.

## Layout

- `source/<Addon>/`: source code, one folder per addon, plus `make.py` from Gramps.
- `download/`: built `<Addon>.addon.tgz` packages.
- `listings/`: addon index files (`addons-<lang>.json`) read by the Addon Manager.

## License

GNU General Public License v3, see [LICENSE](LICENSE).
