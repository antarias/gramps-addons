#
# FamilySearch Sync - Copyright © 2026 Antonio Arias - GPL-3.0-or-later
#
"""
Dialog "Search FamilySearch": search the Family Tree for a Gramps person,
see the candidates ranked by the matching score, and pick one to link, or
link a FamilySearch id typed or pasted. The dialog never writes to the
tree: it calls on_link(fsid, linked_to) and the caller links.
"""
import re

from gi.repository import Gtk, Pango

from ..compare import GREEN, ORANGE, RED, YELLOW
from ..compare.candidates import rank
from ..fsclient import FsClient, NetworkSource, SessionExpired, search
from .. import auth
from .i18n import _
from .rows import COLOURS, relative_text
from .worker import Job

FS_PERSON_URL = 'https://www.familysearch.org/tree/person/details/'
FSID_PATTERN = re.compile(r'\b([A-Z0-9]{4}-[A-Z0-9]{2,4})\b')

# query fields: (attribute, label, is a year)
FIELDS = (
    ('given', 'Given name', False), ('surname', 'Surname', False),
    ('birth_year', 'Birth year', True), ('birth_place', 'Birth place', False),
    ('death_year', 'Death year', True), ('death_place', 'Death place', False),
    ('father_given', "Father's given name", False), ('father_surname', "Father's surname", False),
    ('mother_given', "Mother's given name", False), ('mother_surname', "Mother's surname", False),
    ('spouse_given', "Spouse's given name", False), ('spouse_surname', "Spouse's surname", False),
)

(COL_COLOUR, COL_SCORE, COL_NAME, COL_BIRTH, COL_DEATH, COL_PARENTS, COL_SPOUSES,
 COL_FSID, COL_LINKED) = range(9)


def fsid_from_text(text):
  """ a FamilySearch id typed or inside a pasted URL, or None """
  match = FSID_PATTERN.search((text or '').strip().upper())
  return match.group(1) if match else None


def candidate_colour(candidate):
  if candidate.linked_to:
    return None
  if candidate.match.conflicts and candidate.match.score < 60:
    return COLOURS[RED]
  return COLOURS[{'high': GREEN, 'medium': YELLOW}.get(candidate.match.level, ORANGE)]


class SearchDialog:

  def __init__(self, parent, gramps_view, query, linked, on_link):
    self.gramps_view = gramps_view
    self.linked = linked                # FSID -> (handle, Gramps id)
    self.on_link = on_link
    self.request = 0
    self.candidates = []
    dialog = self.dialog = Gtk.Dialog(title=_('Search FamilySearch'), transient_for=parent)
    dialog.set_default_size(980, 560)
    dialog.add_button(_('Open in FamilySearch'), 1)
    dialog.add_button(_('_Close'), Gtk.ResponseType.CLOSE)
    self.link_button = dialog.add_button(_('Link'), Gtk.ResponseType.OK)
    self.link_button.set_sensitive(False)
    dialog.set_default_response(Gtk.ResponseType.OK)
    dialog.connect('response', self._response)
    box = dialog.get_content_area()
    box.set_spacing(6)
    box.set_border_width(6)

    grid = Gtk.Grid(column_spacing=6, row_spacing=4)
    self.entries = {}
    for index, (name, label, is_year) in enumerate(FIELDS):
      row, column = divmod(index, 2)
      grid.attach(Gtk.Label(label=_(label), xalign=1), column * 2, row, 1, 1)
      entry = Gtk.Entry()
      entry.set_hexpand(True)
      value = getattr(query, name)
      entry.set_text('' if value is None else str(value))
      if is_year:
        entry.set_width_chars(6)
      entry.connect('activate', lambda _e: self.search())
      grid.attach(entry, column * 2 + 1, row, 1, 1)
      self.entries[name] = entry
    self.query = query
    box.pack_start(grid, False, False, 0)

    actions = Gtk.Box(spacing=6)
    search_button = Gtk.Button(label=_('Search'))
    search_button.connect('clicked', lambda _b: self.search())
    actions.pack_start(search_button, False, False, 0)
    self.spinner = Gtk.Spinner()
    actions.pack_start(self.spinner, False, False, 0)
    self.status = Gtk.Label(xalign=0)
    self.status.set_line_wrap(True)
    actions.pack_start(self.status, True, True, 0)
    box.pack_start(actions, False, False, 0)

    self.model = Gtk.ListStore(str, str, str, str, str, str, str, str, str)
    view = self.view = Gtk.TreeView(model=self.model)
    swatch = Gtk.CellRendererText()
    column = Gtk.TreeViewColumn('', swatch, background=COL_COLOUR)
    column.set_sizing(Gtk.TreeViewColumnSizing.FIXED)
    column.set_fixed_width(16)
    view.append_column(column)
    for title, index, expand in ((_('Score'), COL_SCORE, False), (_('Name'), COL_NAME, True),
                                 (_('Birth'), COL_BIRTH, True), (_('Death'), COL_DEATH, True),
                                 (_('Parents'), COL_PARENTS, True),
                                 (_('Spouses'), COL_SPOUSES, True),
                                 ('FamilySearch', COL_FSID, False),
                                 (_('Linked to'), COL_LINKED, False)):
      renderer = Gtk.CellRendererText()
      if expand:
        renderer.set_property('ellipsize', Pango.EllipsizeMode.END)
      column = Gtk.TreeViewColumn(title, renderer, text=index)
      column.set_resizable(True)
      column.set_expand(expand)
      view.append_column(column)
    view.get_selection().connect('changed', lambda _s: self._selection_changed())
    view.connect('row-activated', lambda *_a: self._link_selected())
    scrolled = Gtk.ScrolledWindow()
    scrolled.set_vexpand(True)
    scrolled.add(view)
    box.pack_start(scrolled, True, True, 0)

    by_id = Gtk.Box(spacing=6)
    by_id.pack_start(Gtk.Label(label=_('Or link this FamilySearch ID (or URL):')),
                     False, False, 0)
    self.id_entry = Gtk.Entry()
    self.id_entry.set_placeholder_text('XXXX-XXX')
    self.id_entry.connect('activate', lambda _e: self.link_id())
    by_id.pack_start(self.id_entry, True, True, 0)
    id_button = Gtk.Button(label=_('Link this ID'))
    id_button.connect('clicked', lambda _b: self.link_id())
    by_id.pack_start(id_button, False, False, 0)
    box.pack_start(by_id, False, False, 0)

    dialog.show_all()
    if not query.is_empty():
      self.search()

  # -- searching --------------------------------------------------------

  def _read_query(self):
    for name, _label, is_year in FIELDS:
      text = self.entries[name].get_text().strip()
      if is_year:
        match = re.search(r'\d{3,4}', text)
        setattr(self.query, name, int(match.group(0)) if match else None)
      else:
        setattr(self.query, name, text)
    return self.query

  def _busy(self, text):
    self.spinner.start()
    self.status.set_text(text)

  def _idle(self, text):
    self.spinner.stop()
    self.status.set_text(text)

  def search(self):
    session = auth.SignIn.current()
    if session is None:
      self._idle(_('Sign in to FamilySearch first.'))
      return
    query = self._read_query()
    if query.is_empty():
      self._idle(_('Type a name, a year or a place to search.'))
      return
    self.request += 1
    request = self.request
    self.model.clear()
    self.candidates = []
    self._busy(_('Searching FamilySearch…'))
    job = Job(on_finish=lambda hits: self._found(request, hits),
              on_error=lambda error: self._failed(request, error))
    job.start(lambda _job: search(session, query))

  def _found(self, request, hits):
    if request != self.request:
      return
    self.candidates = rank(self.gramps_view, hits, self.linked, self.gramps_view.handle)
    for candidate in self.candidates:
      hit = candidate.hit
      self.model.append([
          candidate_colour(candidate), str(candidate.match.score),
          str(hit.person.name or '') or hit.fsid, hit.birth, hit.death,
          '; '.join(relative_text(p) for p in hit.parents),
          '; '.join(relative_text(s) for s in hit.spouses),
          hit.fsid, candidate.linked_to or ''])
    if self.candidates:
      self.view.get_selection().select_path(Gtk.TreePath.new_first())
      self._selection_changed()
      self._idle(_('%d candidates, best first. Double-click one to link it.')
                 % len(self.candidates))
    else:
      self._idle(_('FamilySearch found nobody. Try with fewer data.'))

  def _failed(self, request, error):
    if request != self.request:
      return
    if isinstance(error, SessionExpired):
      auth.SignIn.forget()
      self._idle(_('The FamilySearch session expired. Sign in again.'))
    else:
      self._idle(_('FamilySearch could not be searched: %s') % error)

  # -- linking ----------------------------------------------------------

  def _selected(self):
    model, tree_iter = self.view.get_selection().get_selected()
    if tree_iter is None:
      return None
    return self.candidates[model.get_path(tree_iter).get_indices()[0]]

  def _selection_changed(self):
    self.link_button.set_sensitive(self._selected() is not None)

  def _link_selected(self):
    candidate = self._selected()
    if candidate is not None:
      self._link(candidate.fsid, candidate.linked_to)

  def _link(self, fsid, linked_to):
    if self.on_link(fsid, linked_to):
      self.request += 1
      self.dialog.destroy()

  def link_id(self):
    fsid = fsid_from_text(self.id_entry.get_text())
    if not fsid:
      self._idle(_('That is not a FamilySearch ID (like ABCD-123).'))
      return
    session = auth.SignIn.current()
    if session is None:
      self._idle(_('Sign in to FamilySearch first.'))
      return
    self.request += 1
    request = self.request
    self._busy(_('Checking %s in FamilySearch…') % fsid)

    def work(_job):
      return FsClient(NetworkSource(session)).person_view(fsid, relatives=False, hints=False)

    job = Job(on_finish=lambda view: self._checked(request, fsid, view),
              on_error=lambda error: self._failed(request, error))
    job.start(work)

  def _checked(self, request, fsid, view):
    if request != self.request:
      return
    fsid = view.id or fsid              # FamilySearch may have merged it into another
    owner = self.linked.get(fsid)
    linked_to = owner[1] if owner and owner[0] != self.gramps_view.handle else None
    self._idle(_('%s is %s.') % (fsid, view.name or '?'))
    self._link(fsid, linked_to)

  def _response(self, dialog, response):
    if response == Gtk.ResponseType.OK:
      self._link_selected()
    elif response == 1:
      candidate = self._selected()
      fsid = candidate.fsid if candidate else fsid_from_text(self.id_entry.get_text())
      if fsid:
        Gtk.show_uri_on_window(self.dialog, FS_PERSON_URL + fsid, Gtk.get_current_event_time())
    else:
      self.request += 1
      dialog.destroy()
