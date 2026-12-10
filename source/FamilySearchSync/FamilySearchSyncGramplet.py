#
# FamilySearch Sync - a Gramps addon for the FamilySearch Family Tree
#
# Copyright © 2026 Antonio Arias
# Based on PersonFS, Copyright © 2022 Jean Michault
# License «GPL-3.0-or-later»
#
# This program is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation; either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# GNU General Public License for more details.
#
"""
Gramplet "FamilySearch": the active person side by side with its
FamilySearch person, with the colours of the Compare tool.

It reads FamilySearch through the tree's cache: a person already compared
shows at once, even without signing in. Downloads run in a worker thread.
Looking at a person never writes to the tree; Refresh, an explicit action,
also updates the person's tags as the Compare tool does. Search… finds the
FamilySearch person to link (or a better one); Unlink removes the link.
Copy to Gramps copies the selected rows (names, sex, events, dates, places)
without losing Gramps data, and imports the relatives only in FamilySearch
(linking a Gramps person that looks the same instead of duplicating it);
right-click a row for the other choices.
"""
import time

from gi.repository import Gdk, GLib, Gtk, Pango

from gramps.gen.db import DbTxn
from gramps.gen.plug import Gramplet
from gramps.gui.dialog import QuestionDialog2
from gramps.gui.display import display_url

from fssync import auth
from fssync.compare import DARK_YELLOW, GREEN, ORANGE, compare
from fssync.model import RecordHint, Relative
from fssync.fsclient import (FsClient, FsError, NetworkSource, NotCached, PersonDeleted,
                             PersonNotFound, ResponseStore, SessionExpired, source_for)
from fssync.gramps_adapter import get_fsid, read_person
from fssync.services import CompareItem, CompareService
from fssync.services import relatives, sources
from fssync.gramps_adapter.sources import citation_index
from fssync.services.copy import CopyAction, actions_for, apply_action, default_actions
from fssync.services.search import link, linked_index, query_for, unlink
from fssync.ui.cache import CACHE_DAYS, cache_path
from fssync.ui.i18n import _
from fssync.ui.rows import COLOURS, group, hint_text, differing_sections
from fssync.ui.search import SearchDialog
from fssync.ui.signin import SignInDialog
from fssync.ui.worker import Job

FS_PERSON_URL = 'https://www.familysearch.org/tree/person/details/'
# the FamilySearch page that compares two persons and lets the user merge them
FS_MERGE_URL = 'https://www.familysearch.org/tree/person/merge/verify/%(survivor)s/%(duplicate)s'

# columns of the tree store
(COL_COLOUR, COL_FIELD, COL_GRAMPS, COL_FS, COL_WEIGHT, COL_COPY, COL_INDEX,
 COL_HANDLE, COL_FSID, COL_DUPLICATE) = range(10)
COPY_MARK = '←'            # the row has something to copy to Gramps


def _row_person(difference):
  """ (Gramps handle, FamilySearch id) of the relative a row is about, '' if none """
  handle = fsid = ''
  for ref in (difference.gramps_ref, difference.fs_ref):
    if isinstance(ref, Relative):
      handle = handle or ref.handle or ''
      fsid = fsid or ref.fsid or ''
  return handle, fsid


class FamilySearchSyncGramplet(Gramplet):

  def init(self):
    self.request = 0          # number of the last request: older answers are dropped
    self.writing = False      # True while the gramplet writes tags (ignore its own signal)
    # handles to compare and tag with the next download that finishes for them:
    # after a link Gramps may reload the view and drop the first download
    self.to_tag = set()
    self.store = None         # ResponseStore of the open tree
    self.store_path = None
    self.gui.WIDGET = self.build()
    container = self.gui.get_container_widget()
    container.remove(self.gui.textview)
    container.add(self.gui.WIDGET)
    self.gui.WIDGET.show_all()
    self.fs_link.hide()
    self.gramps_view = None   # PersonView of the person shown
    self.differences = []     # comparison rows shown (COL_INDEX points here)
    self.fs_view = None       # FamilySearch PersonView shown
    self.note = (None, '')    # (handle, line) shown under the status of that person

  # -- widgets ----------------------------------------------------------

  def build(self):
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
    box.set_border_width(4)

    header = Gtk.Box(spacing=6)
    self.title = Gtk.Label(xalign=0)
    self.title.set_ellipsize(Pango.EllipsizeMode.END)
    header.pack_start(self.title, True, True, 0)
    self.fs_link = Gtk.LinkButton(uri='https://www.familysearch.org/', label='')
    self.fs_link.set_tooltip_text(_('Open the person on FamilySearch'))
    header.pack_start(self.fs_link, False, False, 0)
    self.refresh_button = Gtk.Button(label=_('Refresh'))
    self.refresh_button.set_tooltip_text(_('Download this person again from FamilySearch'))
    self.refresh_button.connect('clicked', lambda _b: self.refresh())
    header.pack_start(self.refresh_button, False, False, 0)
    self.copy_button = Gtk.Button(label=_('Copy to Gramps'))
    self.copy_button.set_tooltip_text(_('Copy the selected FamilySearch data (rows with %s) '
                                        'to Gramps, keeping the old data. Right-click a row '
                                        'for the other choices.') % COPY_MARK)
    self.copy_button.connect('clicked', lambda _b: self.copy_selected())
    self.copy_button.set_sensitive(False)
    header.pack_start(self.copy_button, False, False, 0)
    self.search_button = Gtk.Button(label=_('Search…'))
    self.search_button.set_tooltip_text(_('Search FamilySearch for this person and link it'))
    self.search_button.connect('clicked', lambda _b: self.open_search())
    header.pack_start(self.search_button, False, False, 0)
    self.unlink_button = Gtk.Button(label=_('Unlink'))
    self.unlink_button.set_tooltip_text(_('Remove the link to FamilySearch and its tags'))
    self.unlink_button.connect('clicked', lambda _b: self.unlink())
    header.pack_start(self.unlink_button, False, False, 0)
    self.sign_in_button = Gtk.Button(label=_('Sign in'))
    self.sign_in_button.set_tooltip_text(_('Sign in to FamilySearch with your browser'))
    self.sign_in_button.connect('clicked', lambda _b: self.sign_in(self.show_person))
    header.pack_start(self.sign_in_button, False, False, 0)
    box.pack_start(header, False, False, 0)

    status = Gtk.Box(spacing=6)
    self.spinner = Gtk.Spinner()
    status.pack_start(self.spinner, False, False, 0)
    self.status = Gtk.Label(xalign=0)
    self.status.set_line_wrap(True)
    status.pack_start(self.status, True, True, 0)
    box.pack_start(status, False, False, 0)

    # handle: the Gramps person of the row; fsid: its FamilySearch person;
    # duplicate: True on the rows of the possible duplicates
    self.model = Gtk.TreeStore(str, str, str, str, int, str, int, str, str, bool)
    view = self.view = Gtk.TreeView(model=self.model)
    view.set_enable_search(False)
    view.get_selection().set_mode(Gtk.SelectionMode.MULTIPLE)
    view.get_selection().connect('changed', lambda _s: self._selection_changed())
    view.connect('button-press-event', self._button_pressed)
    view.connect('key-press-event', self._key_pressed)
    swatch = Gtk.CellRendererText()
    swatch.set_fixed_size(14, -1)
    column = Gtk.TreeViewColumn('', swatch, background=COL_COLOUR)
    column.set_sizing(Gtk.TreeViewColumnSizing.FIXED)
    column.set_fixed_width(16)
    view.append_column(column)
    for title, index, expand in ((_('Field'), COL_FIELD, False),
                                 ('Gramps', COL_GRAMPS, True),
                                 ('', COL_COPY, False),
                                 ('FamilySearch', COL_FS, True)):
      renderer = Gtk.CellRendererText()
      renderer.set_property('ellipsize', Pango.EllipsizeMode.END)
      column = Gtk.TreeViewColumn(title, renderer, text=index, weight=COL_WEIGHT)
      column.set_resizable(True)
      column.set_expand(expand)
      view.append_column(column)
      if index == COL_FIELD:
        # the expander arrow goes in the first column by default and would
        # hide the narrow colour column
        view.set_expander_column(column)
        # wide enough for the usual field names next to the expander arrow
        width = max(view.create_pango_layout(_(text)).get_pixel_size()[0]
                    for text in ('Marriage', 'Christening', 'Baptism', 'Residence'))
        column.set_min_width(width + 48)
    view.set_tooltip_column(COL_FS)
    scrolled = Gtk.ScrolledWindow()
    scrolled.set_vexpand(True)
    scrolled.add(view)
    box.pack_start(scrolled, True, True, 0)

    legend = Gtk.Label(xalign=0)
    legend.set_line_wrap(True)
    legend.set_markup(' '.join(
        '<span background="%s">  </span> %s' % (COLOURS[key], text)
        for key, text in (('green', _('same')), ('yellow', _('variant or only in Gramps')),
                          ('yellow3', _('only in FamilySearch')), ('orange', _('different')),
                          ('red', _('contradiction')))))
    box.pack_start(legend, False, False, 0)
    return box

  # -- Gramps signals ---------------------------------------------------

  def db_changed(self):
    self._close_store()
    self.connect(self.dbstate.db, 'person-update', self._person_updated)
    self.connect(self.dbstate.db, 'family-update', lambda *_a: self.update())

  def active_changed(self, handle):
    self.update()

  def _person_updated(self, handles):
    if self.writing:                    # our own tags after a Refresh
      return
    if self.get_active('Person') in handles:
      self.update()

  def on_unload(self):
    self.request += 1
    self._close_store()

  def main(self):
    self.show_person()

  # -- showing a person -------------------------------------------------

  def _open_store(self):
    path = cache_path(self.dbstate.db)
    if self.store is None or self.store_path != path:
      self._close_store()
      self.store = ResponseStore(path)
      self.store_path = path
    return self.store

  def _close_store(self):
    if self.store is not None:
      self.store.close()
    self.store = None
    self.store_path = None

  def _clear(self, title='', message=''):
    self.gramps_view = None
    self.search_button.set_sensitive(False)
    self.unlink_button.hide()
    self.model.clear()
    self.title.set_markup(title)
    self.status.set_text(message)
    self.spinner.stop()
    self.fs_link.hide()

  def show_person(self, refresh=False):
    self.request += 1
    request = self.request
    db = self.dbstate.db
    if self.note[0] != self.get_active('Person'):
      self.note = (None, '')
    self.sign_in_button.set_visible(auth.SignIn.current() is None)
    if db is None or not db.is_open():
      self._clear(message=_('No family tree is open.'))
      return
    handle = self.get_active('Person')
    person = db.get_person_from_handle(handle) if handle else None
    if person is None:
      self._clear(message=_('No active person.'))
      return
    gramps_view = read_person(db, person)
    self.gramps_view = gramps_view
    self.search_button.set_sensitive(True)
    name = str(gramps_view.name) if gramps_view.name else ''
    title = '<b>%s</b>  %s' % (GLib.markup_escape_text(name),
                               GLib.markup_escape_text(person.get_gramps_id()))
    fsid = get_fsid(person)
    if not fsid:
      self.model.clear()
      self.spinner.stop()
      self.fs_link.hide()
      self.unlink_button.hide()
      self.title.set_markup(title)
      self.status.set_text(_('Not linked to FamilySearch. Use Search… to find it.'))
      self.refresh_button.set_sensitive(False)
      return
    self.unlink_button.show()
    if refresh:
      self.to_tag.add(gramps_view.handle)
    self.title.set_markup(title)
    self.fs_link.set_uri(FS_PERSON_URL + fsid)
    self.fs_link.set_label(fsid)
    self.fs_link.show()
    self.refresh_button.set_sensitive(True)
    session = auth.SignIn.current()
    try:
      store = self._open_store()
    except Exception as error:          # the cache is optional
      print('FamilySearch Sync: cache not available (%s)' % error)
      store = None
    if store is None and session is None:
      self.model.clear()
      self.status.set_text(_('Sign in to load this person from FamilySearch.'))
      return
    inner = NetworkSource(session) if session else None
    if store is not None:
      source = source_for(store, inner, days=CACHE_DAYS, refresh=refresh)
    else:
      source = inner
    self.model.clear()
    self.spinner.start()
    self.status.set_text(_('Downloading from FamilySearch…') if session
                         else _('Reading the FamilySearch cache…'))
    started = time.time()

    def work(_job):
      return FsClient(source).person_view(fsid, sources=True)

    job = Job(on_finish=lambda view: self._loaded(request, gramps_view, view, started,
                                                  refresh),
              on_error=lambda error: self._failed(request, error))
    job.start(work)

  def _loaded(self, request, gramps_view, fs_view, started, refresh=False):
    if request != self.request:
      return                            # the user moved on to another person
    self.spinner.stop()
    groups = group(compare(gramps_view, fs_view), _)
    self.model.clear()
    self.differences = []
    self.fs_view = fs_view
    for section in groups:
      parent = self.model.append(None, [COLOURS[section.colour], section.label, '', '',
                                        Pango.Weight.BOLD, '', -1, '', '', False])
      for row in section.rows:
        copyable = (relatives.is_relative_row(row.difference)
                    or bool(actions_for(row.difference, gramps_view)))
        handle, fsid = _row_person(row.difference)
        self.model.append(parent, [COLOURS.get(row.colour, None), _(row.field) if row.field
                                   else '', row.gramps, row.fs, Pango.Weight.NORMAL,
                                   COPY_MARK if copyable else '', len(self.differences),
                                   handle, fsid, False])
        self.differences.append(row.difference)
    if fs_view.duplicates:
      parent = self.model.append(None, [COLOURS[ORANGE], _('Possible duplicates'), '', '',
                                        Pango.Weight.BOLD, '', -1, '', '', False])
      for duplicate in fs_view.duplicates:
        self.model.append(parent, [COLOURS[ORANGE], duplicate.fsid, '', str(duplicate),
                                   Pango.Weight.NORMAL, '', -1, '', duplicate.fsid, True])
    self._add_sources(gramps_view, fs_view)
    if fs_view.record_hints:
      parent = self.model.append(None, [COLOURS[DARK_YELLOW], _('Record hints'), '', '',
                                        Pango.Weight.BOLD, '', -1, '', '', False])
      for hint in fs_view.record_hints:
        self.model.append(parent, [COLOURS[DARK_YELLOW], '★' * hint.confidence, '',
                                   hint.collection_title, Pango.Weight.NORMAL, '',
                                   len(self.differences), '', '', False])
        self.differences.append(hint)
    self.view.expand_all()
    self._selection_changed()
    lines = []
    bad = differing_sections(groups)
    lines.append(_('Differs from FamilySearch in: %s') % ', '.join(bad) if bad
                 else _('Nothing contradicts FamilySearch.'))
    merged = bool(fs_view.forwarded_from
                  or (gramps_view.id and fs_view.id and fs_view.id != gramps_view.id))
    if merged:
      lines.append(_('FamilySearch merged this person into %s: the link was updated.')
                   % fs_view.id)
      self.fs_link.set_uri(FS_PERSON_URL + fs_view.id)
      self.fs_link.set_label(fs_view.id)
      others = [person.get_gramps_id() for person in self.dbstate.db.iter_people()
                if get_fsid(person) == fs_view.id and person.get_handle() != gramps_view.handle]
      if others:
        lines.append(_('%s is linked to %s too: they are the same person, merge them in '
                       'Gramps.') % (', '.join(others), fs_view.id))
    duplicates = (_('FamilySearch suggests possible duplicates: right-click one to compare '
                    'them in FamilySearch.') if fs_view.duplicates
                  else _('FamilySearch suggests possible duplicates.'))
    records = (_('FamilySearch suggests records: right-click one to open it.')
               if fs_view.record_hints else _('FamilySearch suggests records.'))
    for value, text in ((fs_view.has_duplicates, duplicates),
                        (fs_view.has_record_hints, records)):
      if hint_text(value, text, None):
        lines.append(text)
    if refresh or merged or gramps_view.handle in self.to_tag:
      self.to_tag.discard(gramps_view.handle)
      lines.append(self._tag(gramps_view, fs_view))
    if self.note[0] == gramps_view.handle:
      lines.append(self.note[1])        # the relatives compared after an import
    self.status.set_text('\n'.join(lines))

  def _tag(self, gramps_view, fs_view):
    """ after a Refresh: write the tags and status of the person, as Compare does """
    db = self.dbstate.db
    item = CompareItem(gramps_view.handle, gramps_view.id, gramps_view.gramps_id or '',
                       view=fs_view)
    service = CompareService(db, None)
    self.writing = True
    try:
      service.prepare()
      with DbTxn(_('FamilySearch Sync: Compare'), db) as txn:
        outcome = service.apply(item, txn)
    except Exception as error:
      return _('The tags could not be updated: %s') % error
    finally:
      # the signals of the commit may come later: stop ignoring them afterwards
      GLib.idle_add(self._stop_writing)
    if outcome.error:
      return _('The tags could not be updated: %s') % outcome.error
    return _('Tags: %s') % (', '.join(outcome.tags) or '-')

  def _stop_writing(self):
    self.writing = False
    return False

  def _failed(self, request, error):
    if request != self.request:
      return
    self.spinner.stop()
    self.model.clear()
    if isinstance(error, NotCached):
      self.status.set_text(_('This person has not been downloaded yet. Sign in to load '
                             'it from FamilySearch.'))
    elif isinstance(error, SessionExpired):
      auth.SignIn.forget()
      self.sign_in_button.show()
      self.status.set_text(_('The FamilySearch session expired. Sign in again.'))
    elif isinstance(error, PersonDeleted):
      self.status.set_text(_('This person was deleted in FamilySearch.'))
    elif isinstance(error, PersonNotFound):
      self.status.set_text(_('There is no FamilySearch person with this id.'))
    elif isinstance(error, FsError):
      self.status.set_text(_('FamilySearch could not be read: %s') % error)
    else:
      self.status.set_text(_('Error: %s') % error)

  # -- buttons ----------------------------------------------------------

  def sign_in(self, then):
    SignInDialog(self.uistate.window, lambda _session: then())

  def open_search(self):
    view = self.gramps_view
    if view is None:
      return
    if auth.SignIn.current() is None:
      self.sign_in(self.open_search)
      return
    SearchDialog(self.uistate.window, view, query_for(view), linked_index(self.dbstate.db),
                 lambda fsid, linked_to: self._link(view, fsid, linked_to))

  def _link(self, view, fsid, linked_to):
    """ link the person searched (True), after asking when it is not obvious """
    if fsid == view.id:
      return True
    if view.handle != self.get_active('Person'):
      return False
    if linked_to and not QuestionDialog2(
        _('%s is already linked to %s') % (fsid, linked_to),
        _('Two Gramps persons linked to the same FamilySearch person are usually '
          'duplicates. Link this one too?'),
        _('Link'), _('Cancel'), parent=self.uistate.window).run():
      return False
    if view.id and not QuestionDialog2(
        _('Change the link of %s?') % view.gramps_id,
        _('It is linked to %(old)s; it will be linked to %(new)s.') % {'old': view.id,
                                                                     'new': fsid},
        _('Change'), _('Cancel'), parent=self.uistate.window).run():
      return False
    db = self.dbstate.db
    self.writing = True
    try:
      with DbTxn(_('FamilySearch Sync: link %s') % fsid, db) as txn:
        link(db, view.handle, fsid, txn)
    finally:
      GLib.idle_add(self._stop_writing)
    self.show_person(refresh=True)    # download, compare and tag
    return True

  def unlink(self):
    view = self.gramps_view
    if view is None or not view.id:
      return
    if not QuestionDialog2(
        _('Unlink %(person)s from %(fsid)s?') % {'person': view.gramps_id, 'fsid': view.id},
        _('The _FSFTID attribute, the FamilySearch tags and the comparison status of this '
          'person are removed. Nothing changes in FamilySearch.'),
        _('Unlink'), _('Cancel'), parent=self.uistate.window).run():
      return
    self.to_tag.discard(view.handle)
    db = self.dbstate.db
    self.writing = True
    try:
      with DbTxn(_('FamilySearch Sync: unlink %s') % view.id, db) as txn:
        unlink(db, view.handle, txn)
    finally:
      GLib.idle_add(self._stop_writing)
    self.show_person()

  # -- copy from FamilySearch -------------------------------------------

  def _row_actions(self, paths, defaults_only=True):
    """ [(difference, actions)] of the rows at paths """
    result = []
    for path in paths:
      index = self.model[path][COL_INDEX]
      if index < 0 or index >= len(self.differences) or self.gramps_view is None:
        continue
      difference = self.differences[index]
      if isinstance(difference, RecordHint):
        continue                        # nothing to copy: open it in FamilySearch
      if isinstance(difference, sources.SourceRow):
        actions = sources.actions_for(difference)
      elif relatives.is_relative_row(difference):
        actions = relatives.plan(self.dbstate.db, self.gramps_view, self.fs_view, difference)
      else:
        actions = actions_for(difference, self.gramps_view)
      if defaults_only:
        actions = [a for a in actions if not a.alternative]
      if actions:
        result.append((self.differences[index], actions))
    return result

  def _selection_changed(self):
    model, paths = self.view.get_selection().get_selected_rows()
    # cheap: the mark of the rows (the relatives are planned only on click)
    self.copy_button.set_sensitive(any(model[p][COL_COPY] for p in paths))

  def _button_pressed(self, view, event):
    if event.button != 3:
      return False
    hit = view.get_path_at_pos(int(event.x), int(event.y))
    if hit is None:
      return False
    selection = view.get_selection()
    if not selection.path_is_selected(hit[0]):
      selection.unselect_all()
      selection.select_path(hit[0])
    rows = self._row_actions([hit[0]], defaults_only=False)
    menu = Gtk.Menu()
    for action in rows[0][1] if rows else ():
      item = Gtk.MenuItem(label=_(action.text))
      item.connect('activate', lambda _i, a=action: self.copy([a]))
      menu.append(item)
    if rows:
      menu.append(Gtk.SeparatorMenuItem())
    person_items = self._person_items(self.model[hit[0]])
    for label, callback in person_items:
      item = Gtk.MenuItem(label=label)
      item.connect('activate', lambda _i, c=callback: c())
      menu.append(item)
    if person_items:
      menu.append(Gtk.SeparatorMenuItem())
    for label, everything in ((_('Copy the selected rows as text'), False),
                              (_('Copy everything as text'), True)):
      item = Gtk.MenuItem(label=label)
      item.connect('activate', lambda _i, e=everything: self.copy_text(e))
      menu.append(item)
    menu.show_all()
    menu.attach_to_widget(view, None)
    menu.popup_at_pointer(event)
    return True

  def _add_sources(self, gramps_view, fs_view):
    """ the Sources section: the FamilySearch sources, green when Gramps cites them """
    db = self.dbstate.db
    person = db.get_person_from_handle(gramps_view.handle)
    rows = sources.source_rows(db, person, fs_view.sources) if person else []
    if not rows:
      return
    colour = GREEN if all(r.in_gramps for r in rows) else DARK_YELLOW
    parent = self.model.append(None, [COLOURS[colour], _('Sources'), '', '',
                                      Pango.Weight.BOLD, '', -1, '', '', False])
    for row in rows:
      year = row.source.date.year
      self.model.append(parent, [COLOURS[GREEN if row.in_gramps else DARK_YELLOW],
                                 str(year) if year else '',
                                 _('cited') if row.in_gramps else '',
                                 row.source.title or row.source.collection_title,
                                 Pango.Weight.NORMAL, '' if row.in_gramps else COPY_MARK,
                                 len(self.differences), '', '', False])
      self.differences.append(row)

  def _person_items(self, row):
    """ [(label, callback)]: go to the Gramps person of the row, open it in FamilySearch """
    items = []
    fsid = row[COL_FSID]
    handle = row[COL_HANDLE] or (self._linked(fsid) if fsid else '')
    own = self.gramps_view.handle if self.gramps_view else None
    if handle and handle != own:
      items.append((_('Go to this person in Gramps'),
                    lambda: self.uistate.set_active(handle, 'Person')))
    if fsid:
      items.append((_('Open %s in FamilySearch') % fsid,
                    lambda: display_url(FS_PERSON_URL + fsid)))
    if row[COL_DUPLICATE] and self.fs_view is not None and self.fs_view.id:
      survivor = self.fs_view.id
      items.append((_('Compare (and merge) in FamilySearch'),
                    lambda: self._open_merge(survivor, fsid)))
    index = row[COL_INDEX]
    if 0 <= index < len(self.differences):
      item = self.differences[index]
      url = (item.source.url if isinstance(item, sources.SourceRow)
             else item.url if isinstance(item, RecordHint) else '')
      if url:
        items.append((_('Open the record in FamilySearch'), lambda: display_url(url)))
    return items

  def _open_merge(self, survivor, duplicate):
    """
    open the FamilySearch merge page; both persons are dropped from the cache
    so that, merged or not, the next look at them downloads them again
    """
    try:
      store = self._open_store()
      store.forget(survivor)
      store.forget(duplicate)
    except Exception:
      pass
    display_url(FS_MERGE_URL % {'survivor': survivor, 'duplicate': duplicate})

  def _linked(self, fsid):
    """ handle of the Gramps person linked to fsid, '' if none """
    db = self.dbstate.db
    for person in db.iter_people():
      if get_fsid(person) == fsid:
        return person.get_handle()
    return ''

  def _key_pressed(self, view, event):
    """ Ctrl+C: the selected rows as text """
    if (event.state & Gdk.ModifierType.CONTROL_MASK
        and Gdk.keyval_to_lower(event.keyval) == Gdk.KEY_c):
      self.copy_text(False)
      return True
    return False

  def copy_text(self, everything):
    """ the rows (selected, or all with the person and status) to the clipboard """
    selected = set()
    if not everything:
      _model, paths = self.view.get_selection().get_selected_rows()
      selected = {str(p) for p in paths}
    lines = []
    if everything:
      lines.append(' '.join(t for t in (self.title.get_text(), self.fs_link.get_label()
                                        if self.fs_link.get_visible() else '') if t))
    for section in self.model:
      section_selected = str(section.path) in selected
      rows = [row for row in section.iterchildren()
              if everything or section_selected or str(row.path) in selected]
      if not rows and not section_selected:
        continue
      lines.append('[%s]' % section[COL_FIELD])
      for row in rows:
        lines.append('\t'.join((row[COL_FIELD], 'Gramps: ' + row[COL_GRAMPS],
                                'FamilySearch: ' + row[COL_FS])))
    if everything and self.status.get_text():
      lines.append(self.status.get_text())
    text = '\n'.join(lines)
    Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text(text, -1)

  def copy_selected(self):
    _model, paths = self.view.get_selection().get_selected_rows()
    actions = [a for _d, row in self._row_actions(paths) for a in row]
    if actions:
      self.copy(actions)

  def copy(self, actions):
    """
    apply copy and relative actions to the person shown, in one transaction
    (one Undo); the relatives to create are downloaded first
    """
    view = self.gramps_view
    if view is None or view.handle != self.get_active('Person'):
      return
    db = self.dbstate.db
    # spouses before children: a child joins the family of a spouse added now
    order = {'father': 0, 'mother': 0, 'spouse': 1, 'child': 2}
    actions = sorted(actions, key=lambda a: order.get(getattr(a, 'role', None), -1))
    family = [a for a in actions if isinstance(a, relatives.RelativeAction)]
    new_spouses = {a.fs.fsid for a in family if a.role == 'spouse'}
    try:
      for action in family:
        if action.role == 'child' and action.other_parent in new_spouses:
          continue
        relatives.check(db, view.handle, action)
    except relatives.CannotJoin as error:
      self.status.set_text(_('Cannot import: %s.') % error)
      return
    text = '\n'.join('• ' + _(a.text) for a in actions)
    if not QuestionDialog2(_('Copy from FamilySearch to %s?') % view.gramps_id, text,
                           _('Copy'), _('Cancel'), parent=self.uistate.window).run():
      return
    if not any(relatives.needs_download(a) for a in family):
      self._write(view, actions)
      return
    session = auth.SignIn.current()
    if session is None:
      self.sign_in(lambda: self.copy(actions))
      return
    try:
      store = self._open_store()
    except Exception:
      store = None
    inner = NetworkSource(session)
    source = source_for(store, inner, days=CACHE_DAYS) if store is not None else inner
    self.spinner.start()
    self.status.set_text(_('Downloading the relatives from FamilySearch…'))
    job = Job(on_finish=lambda _done: self._write(view, actions),
              on_error=self._copy_failed)
    job.start(lambda _job: relatives.fetch(FsClient(source), family))

  def _copy_failed(self, error):
    self.spinner.stop()
    if isinstance(error, SessionExpired):
      auth.SignIn.forget()
      self.sign_in_button.show()
    self.status.set_text(_('The copy failed and nothing was changed: %s') % error)

  def _write(self, view, actions):
    self.spinner.stop()
    if view.handle != self.get_active('Person'):
      self.status.set_text(_('The active person changed: nothing was copied.'))
      return
    db = self.dbstate.db
    self.writing = True
    try:
      with DbTxn(_('FamilySearch Sync: copy to %s') % view.gramps_id, db) as txn:
        done = []
        index = None
        for action in actions:
          if isinstance(action, sources.SourceAction):
            if index is None:
              index = citation_index(db)
            changed = sources.apply(db, view, action, txn, index)
          elif isinstance(action, relatives.RelativeAction):
            changed = relatives.apply(db, view.handle, action, txn)
          else:
            changed = apply_action(db, view.handle, action, txn)
          if changed:
            done.append(action)
    except Exception as error:
      self.status.set_text(_('The copy failed and nothing was changed: %s') % error)
      return
    finally:
      GLib.idle_add(self._stop_writing)
    self.to_tag.add(view.handle)        # compare and tag again (from the cache)
    self.show_person()
    if not done:
      self.status.set_text(_('Nothing to copy: Gramps already has these data.'))
    joined = [a.result for a in actions
              if isinstance(a, relatives.RelativeAction) and a.result]
    if joined:
      self._tag_relatives(list(dict.fromkeys(joined)))

  def _tag_relatives(self, handles):
    """
    after an import: compare and tag the relatives connected, linked or
    created, as Compare does (FamilySearch read through the cache)
    """
    db = self.dbstate.db
    session = auth.SignIn.current()
    try:
      store = self._open_store()
    except Exception:
      store = None
    if session is None and store is None:
      return
    inner = NetworkSource(session) if session else None
    source = source_for(store, inner, days=CACHE_DAYS) if store is not None else inner
    service = CompareService(db, FsClient(source))
    items = service.plan(handles, 0, True)
    if not items:
      return

    def work(_job):
      for item in items:
        item.view, item.error = service.fetch(item)
      return items

    def finished(_items):
      if db is not self.dbstate.db:
        return
      self.writing = True
      try:
        service.prepare()
        with DbTxn(_('FamilySearch Sync: Compare'), db) as txn:
          outcomes = [service.apply(item, txn) for item in items]
      except Exception as error:
        self._relatives_line(_('The tags of the relatives could not be updated: %s') % error)
        return
      finally:
        GLib.idle_add(self._stop_writing)
      tagged = [o for o in outcomes if not o.error]
      text = _('Relatives compared and tagged: %d') % len(tagged)
      if len(tagged) < len(outcomes):
        text += ' ' + _('(%d could not be read from FamilySearch; run Compare later)') % (
            len(outcomes) - len(tagged))
      self._relatives_line(text)

    def failed(error):
      if isinstance(error, SessionExpired):
        auth.SignIn.forget()
      self._relatives_line(_('The relatives could not be compared: %s') % error)

    Job(on_finish=finished, on_error=failed).start(work)

  def _relatives_line(self, text):
    """ a line under the status of the person shown, kept when the view reloads """
    handle = self.gramps_view.handle if self.gramps_view else None
    self.note = (handle, text)
    if not self.spinner.get_property('active'):
      self.status.set_text((self.status.get_text() + '\n' + text).strip())

  def refresh(self):
    if auth.SignIn.current() is None:
      self.sign_in(lambda: self.show_person(refresh=True))
    else:
      self.show_person(refresh=True)
