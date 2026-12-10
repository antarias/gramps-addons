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
Tools "FamilySearch Sync: Compare", "FamilySearch Sync: Auto-link
Ancestors" and "FamilySearch Sync: Import Ancestors". They only collect options and show progress and results; the
work is done by fssync.services, with the network in a worker thread.
"""
from gi.repository import Gtk

from gramps.gen.db import DbTxn
from gramps.gen import filters as gramps_filters
from gramps.gen.filters import GenericFilterFactory, rules
from gramps.gen.plug.menu import BooleanOption, FilterOption, NumberOption, PersonOption
from gramps.gui.dialog import WarningDialog
from gramps.gui.plug import MenuToolOptions, PluginWindows

from fssync import auth
from fssync.fsclient import SessionExpired
from fssync.services import AutoLinkService, Cache, Cancelled, CompareService
from fssync.services.compare import summary
from fssync.services.importer import ImportService
from fssync.ui.i18n import _
from fssync.ui.cache import CACHE_DAYS, cached_client, cache_text
from fssync.ui.progress import ProgressWindow
from fssync.ui.signin import with_client
from fssync.ui.worker import Job

RESULTS = 'Results'   # tab name; Gramps translates it ("Resultados")
BATCH = 20        # persons downloaded before they are written in one transaction


def add_cache_option(menu, category):
  days = NumberOption(_('Reuse FamilySearch data downloaded in the last days'),
                      CACHE_DAYS, 0, 365)
  days.set_help(_('Persons downloaded from FamilySearch less than this many days ago '
                  'are read from the local cache instead. 0 downloads everything again '
                  '(refreshes the cache).'))
  menu.add_option(category, 'cache_days', days)


def compare_items(tool, job, service, items):
  """ download and compare items (CompareItem) in batches -> outcomes """
  outcomes = []
  total = len(items)

  def apply(chunk):
    tool.check(job)
    with DbTxn(_('FamilySearch Sync: Compare'), tool.db) as txn:
      return [service.apply(item, txn) for item in chunk]

  for start in range(0, total, BATCH):
    if job.cancelled:
      break
    chunk = items[start:start + BATCH]
    for index, item in enumerate(chunk, start):
      if job.cancelled:
        break
      job.progress(_('Comparing %(id)s [%(fsid)s] (%(n)d of %(total)d)')
                   % {'id': item.gramps_id, 'fsid': item.fsid, 'n': index + 1,
                      'total': total}, index / total)
      item.view, item.error = service.fetch(item)
    chunk = [item for item in chunk if item.view is not None or item.error]
    outcomes += job.main(apply, chunk)
  return outcomes


class _AsyncTool(PluginWindows.ToolManagedWindowBatch):
  """ a batch tool whose run() starts a background job and returns at once """

  job = None
  progress_window = None
  cache_days = CACHE_DAYS
  cached_source = None

  def initial_frame(self):
    return _('Options')

  def pre_run(self):          # no blocking ProgressMeter: see ProgressWindow
    pass

  def post_run(self):
    pass

  def run(self):
    if self.job is not None:
      WarningDialog(_('The tool is already running.'), parent=self.window)
      return
    self.db = self.dbstate.get_database()
    self.results_clear()
    try:
      self.prepare_options()
    except ValueError as error:
      WarningDialog(str(error), parent=self.window)
      return
    with_client(self.window, self._start)

  def _start(self, client):
    try:
      client, self.cached_source = cached_client(client, self.db, self.cache_days)
    except Exception as error:          # an unusable cache file must not stop the tool
      print('FamilySearch Sync: cache not available (%s)' % error)
      self.cached_source = None
    self.progress_window = ProgressWindow(self.window, self.get_title(), self._cancel)
    self.job = Job(on_finish=self._finished, on_error=self._failed,
                   on_progress=self.progress_window.update)
    self._db_signal = self.dbstate.connect('database-changed', lambda *_a: self._cancel())
    self.job.start(lambda job: self.work(job, Cache(client)))

  def _cancel(self):
    if self.job is not None:
      self.job.cancel()

  def check(self, job):
    """ in the GTK thread: stop if cancelled or if another tree was opened """
    if job.cancelled or self.dbstate.get_database() is not self.db:
      raise Cancelled()

  def _end(self):
    if self.progress_window is not None:
      self.progress_window.close()
      self.progress_window = None
    try:
      self.dbstate.disconnect(self._db_signal)
    except Exception:
      pass
    self.job = None
    self._cache_line = cache_text(self.cached_source)
    if self.cached_source is not None:
      self.cached_source.store.close()
      self.cached_source = None

  def _finished(self, text):
    cancelled = self.job is not None and self.job.cancelled
    self._end()
    if cancelled:
      text = _('Cancelled. What was done before cancelling is kept.') + '\n\n' + text
    if self._cache_line:
      text = text.rstrip('\n') + '\n\n' + self._cache_line
    self.show_results(text)

  def show_results(self, text):
    """ write the summary in a Results tab (created on first use) and show it """
    self.add_results_frame(RESULTS)          # clears the text if the tab exists
    self.results_text.set_editable(False)
    self.results_text.set_wrap_mode(Gtk.WrapMode.WORD)
    self.results_write(text.rstrip('\n') + '\n')
    self.set_current_frame(RESULTS)

  def _failed(self, error):
    partial = getattr(self, 'partial_text', lambda: '')()
    self._end()
    if isinstance(error, Cancelled):
      self.show_results(_('Cancelled. What was done before cancelling is kept.')
                        + '\n\n' + partial)
      return
    if isinstance(error, SessionExpired):
      auth.SignIn.forget()
      message = _('The FamilySearch session expired. Run the tool again to sign in; '
                  'what was done so far is kept.')
    else:
      message = _('The tool stopped: %s') % error
    WarningDialog(message, parent=self.window)
    self.show_results(message + '\n\n' + partial)

  def close(self, *args):
    self._cancel()
    super().close(*args)

  # subclasses
  def prepare_options(self):
    raise NotImplementedError

  def work(self, job, cache):
    raise NotImplementedError


# ----------------------------------------------------------------------
# Compare
# ----------------------------------------------------------------------

class CompareOptions(MenuToolOptions):

  def __init__(self, name, person_id=None, dbstate=None):
    self.db = dbstate.get_database()
    MenuToolOptions.__init__(self, name, person_id, dbstate)

  def add_menu_options(self, menu):
    category = _('Options')
    persons = FilterOption(_('Person Filter'), 0)
    # read at call time (Gramps replaces the list when custom filters are edited)
    # and copied: get_filters returns the shared list that the filter editor saves
    custom = gramps_filters.CustomFilters
    filters = list(custom.get_filters('Person')) if custom else []
    every = GenericFilterFactory('Person')()
    every.set_name(_('All persons'))
    every.add_rule(rules.person.Everyone([]))
    if not any(f.get_name() == every.get_name() for f in filters):
      filters.insert(0, every)
    persons.set_filters(filters)
    menu.add_option(category, 'person_filter', persons)
    days = NumberOption(_('Skip persons compared in the last days'), 0, 0, 365)
    days.set_help(_('0 compares everyone. Ignored when "Compare everyone" is ticked.'))
    menu.add_option(category, 'days', days)
    force = BooleanOption(_('Compare everyone'), True)
    force.set_help(_('Compare every linked person, however recently it was compared.'))
    menu.add_option(category, 'force', force)
    add_cache_option(menu, category)


class CompareTool(_AsyncTool):

  def get_title(self):
    return _('FamilySearch Sync: Compare')

  def prepare_options(self):
    menu = self.options.menu
    person_filter = menu.get_option_by_name('person_filter').get_filter()
    self.handles = list(person_filter.apply(self.db, self.db.iter_person_handles(),
                                            user=self._user))
    self.days = menu.get_option_by_name('days').get_value()
    self.force = menu.get_option_by_name('force').get_value()
    self.cache_days = menu.get_option_by_name('cache_days').get_value()
    self.outcomes = []

  def partial_text(self):
    return summary(self.outcomes) if self.outcomes else ''

  def work(self, job, cache):
    service = CompareService(self.db, cache)

    def plan():
      self.check(job)
      items = service.plan(self.handles, self.days, self.force)
      service.prepare()
      return items
    items = job.main(plan)
    if not items:
      return _('No person linked to FamilySearch in the filter.')
    self.outcomes = compare_items(self, job, service, items)
    return summary(self.outcomes)


# ----------------------------------------------------------------------
# Auto-link Ancestors
# ----------------------------------------------------------------------

class AutoLinkOptions(MenuToolOptions):

  def __init__(self, name, person_id=None, dbstate=None):
    self.db = dbstate.get_database()
    MenuToolOptions.__init__(self, name, person_id, dbstate)

  def add_menu_options(self, menu):
    category = _('Options')
    start = PersonOption(_('Start person (already linked to FamilySearch)'))
    start.set_help(_('The person to start climbing from. It must be linked (_FSFTID).'))
    menu.add_option(category, 'pid', start)
    generations = NumberOption(_('Number of generations'), 10, 1, 30)
    generations.set_help(_('How many generations to climb.'))
    menu.add_option(category, 'generations', generations)
    medium = BooleanOption(_('Also tick medium-confidence proposals'), False)
    medium.set_help(_('If ticked, medium-confidence proposals come ticked too.'))
    menu.add_option(category, 'preselect_medium', medium)
    tag = BooleanOption(_('Compare and tag the persons linked'), True)
    tag.set_help(_('After linking, compare the new links with FamilySearch and set '
                   'their tags, as the Compare tool does, reusing the downloaded data.'))
    menu.add_option(category, 'tag', tag)
    add_cache_option(menu, category)


class AutoLinkTool(_AsyncTool):

  def get_title(self):
    return _('FamilySearch Sync: Auto-link Ancestors')

  def prepare_options(self):
    menu = self.options.menu
    pid = menu.get_option_by_name('pid').get_value()
    person = self.db.get_person_from_gramps_id(pid) if pid else None
    if person is None:
      raise ValueError(_('Choose a start person.'))
    self.start_handle = person.get_handle()
    self.generations = menu.get_option_by_name('generations').get_value()
    self.preselect_medium = menu.get_option_by_name('preselect_medium').get_value()
    self.tag = menu.get_option_by_name('tag').get_value()
    self.cache_days = menu.get_option_by_name('cache_days').get_value()
    self.service = None
    self.outcomes = []

  def partial_text(self):
    text = self.service.report.text() if self.service else ''
    if self.outcomes:
      text += '\n' + _('Tags of the persons linked:') + '\n' + summary(self.outcomes)
    return text

  def work(self, job, cache):
    service = self.service = AutoLinkService(self.db, cache)

    def start():
      self.check(job)
      return service.start(self.start_handle)
    try:
      current = job.main(start)
    except ValueError:
      return _('The start person is not linked to FamilySearch. Link it first.')
    for number in range(1, self.generations + 1):
      if not current or job.cancelled:
        break
      job.progress(_('Generation %(n)d: downloading %(count)d persons')
                   % {'n': number, 'count': len(current)}, (number - 1) / self.generations)
      views = service.fetch(current, lambda: job.cancelled)
      if job.cancelled:
        break

      def build():
        self.check(job)
        return service.build(current, views)
      generation = job.main(build)
      accepted = []
      if generation.proposals:
        accepted = job.main(self.confirm, generation)
        if accepted is None:
          job.cancel()
          break

      def accept():
        self.check(job)
        return service.accept(generation, accepted)
      current = job.main(accept)
    linked = service.report.linked_handles
    if self.tag and linked and not job.cancelled:
      compare_service = CompareService(self.db, cache)

      def plan():
        self.check(job)
        items = compare_service.plan(linked, 0, True)
        compare_service.prepare()
        return items
      self.outcomes = compare_items(self, job, compare_service, job.main(plan))
    return self.partial_text()

  def confirm(self, generation):
    """ the proposals of one generation; the accepted ones, or None to stop """
    dialog = Gtk.Dialog(title=_('FamilySearch: proposals for generation %d') % generation.number,
                        transient_for=self.window, modal=True)
    dialog.add_button(_('_Stop'), Gtk.ResponseType.CANCEL)
    dialog.add_button(_('_Link ticked'), Gtk.ResponseType.OK)
    dialog.set_default_size(1000, 420)
    store = Gtk.ListStore(bool, str, str, str, str, int, str, int)
    for index, proposal in enumerate(generation.proposals):
      store.append([AutoLinkService.preselected(proposal, self.preselect_medium),
                    '%s of %s' % (_(proposal.role), proposal.child), proposal.gramps_text,
                    proposal.fs_text, proposal.fsid, proposal.score,
                    proposal.why or ', '.join(proposal.conflicts), index])
    view = Gtk.TreeView(model=store)
    toggle = Gtk.CellRendererToggle()

    def toggled(_renderer, path):
      store[path][0] = not store[path][0]
    toggle.connect('toggled', toggled)
    view.append_column(Gtk.TreeViewColumn(_('Link'), toggle, active=0))
    for title, column in ((_('Role'), 1), ('Gramps', 2), ('FamilySearch', 3), ('ID', 4),
                          (_('Score'), 5), (_('Why'), 6)):
      view_column = Gtk.TreeViewColumn(title, Gtk.CellRendererText(), text=column)
      view_column.set_resizable(True)
      view_column.set_sort_column_id(column)
      view.append_column(view_column)
    scrolled = Gtk.ScrolledWindow()
    scrolled.set_vexpand(True)
    scrolled.add(view)
    label = Gtk.Label(label=_('Proposals with a high score, a year that agrees and no '
                              'conflict come ticked. Check the others before ticking them.'))
    label.set_xalign(0)
    dialog.get_content_area().pack_start(label, False, False, 6)
    dialog.get_content_area().pack_start(scrolled, True, True, 0)
    dialog.show_all()
    response = dialog.run()
    accepted = [generation.proposals[row[7]] for row in store if row[0]]
    dialog.destroy()
    return accepted if response == Gtk.ResponseType.OK else None



# ----------------------------------------------------------------------
# Import Ancestors
# ----------------------------------------------------------------------

class ImportOptions(MenuToolOptions):

  def __init__(self, name, person_id=None, dbstate=None):
    self.db = dbstate.get_database()
    MenuToolOptions.__init__(self, name, person_id, dbstate)

  def add_menu_options(self, menu):
    category = _('Options')
    start = PersonOption(_('Start person (already linked to FamilySearch)'))
    start.set_help(_('The person whose FamilySearch ancestors are imported. It must be '
                     'linked (_FSFTID).'))
    menu.add_option(category, 'pid', start)
    generations = NumberOption(_('Number of generations'), 5, 1, 20)
    generations.set_help(_('How many generations to climb.'))
    menu.add_option(category, 'generations', generations)
    sources = BooleanOption(_('Add the FamilySearch sources of the persons imported'), False)
    sources.set_help(_('Each source becomes a citation on the person and its events, '
                       'as Copy to Gramps does in the gramplet.'))
    menu.add_option(category, 'sources', sources)
    tag = BooleanOption(_('Compare and tag the persons imported'), True)
    tag.set_help(_('Afterwards, compare the persons created, linked or joined with '
                   'FamilySearch and set their tags, reusing the downloaded data.'))
    menu.add_option(category, 'tag', tag)
    add_cache_option(menu, category)


class ImportTool(_AsyncTool):

  def get_title(self):
    return _('FamilySearch Sync: Import Ancestors')

  def prepare_options(self):
    menu = self.options.menu
    pid = menu.get_option_by_name('pid').get_value()
    person = self.db.get_person_from_gramps_id(pid) if pid else None
    if person is None:
      raise ValueError(_('Choose a start person.'))
    self.start_handle = person.get_handle()
    self.generations = menu.get_option_by_name('generations').get_value()
    self.sources = menu.get_option_by_name('sources').get_value()
    self.tag = menu.get_option_by_name('tag').get_value()
    self.cache_days = menu.get_option_by_name('cache_days').get_value()
    self.service = None
    self.outcomes = []

  def partial_text(self):
    text = self.service.report.text() if self.service else ''
    if self.outcomes:
      text += '\n' + _('Tags of the persons imported:') + '\n' + summary(self.outcomes)
    return text

  def work(self, job, cache):
    service = self.service = ImportService(self.db, cache)

    def start():
      self.check(job)
      return service.start(self.start_handle)
    try:
      current = job.main(start)
    except ValueError:
      return _('The start person is not linked to FamilySearch. Link it first.')
    for number in range(1, self.generations + 1):
      if not current or job.cancelled:
        break
      job.progress(_('Generation %(n)d: downloading %(count)d persons')
                   % {'n': number, 'count': len(current)}, (number - 1) / self.generations)
      views = service.fetch(current, lambda: job.cancelled)
      if job.cancelled:
        break

      def build():
        self.check(job)
        return service.build(current, views)
      generation = job.main(build)
      service.download(generation, lambda: job.cancelled)
      if job.cancelled:
        break
      ticked = []
      if generation.proposals:
        ticked = job.main(self.confirm, generation)
        if ticked is None:
          job.cancel()
          break
      before = len(service.report.handles)

      def accept():
        self.check(job)
        return service.accept(generation, ticked)
      current = job.main(accept)
      if self.sources:
        new = set(service.report.handles[before:])
        imported = [(h, f) for h, f in current if h in new]
        if imported:
          job.progress(_('Generation %d: downloading the sources') % number,
                       (number - 0.5) / self.generations)
          found = service.sources_of(imported, lambda: job.cancelled)

          def add_sources():
            self.check(job)
            service.add_sources([h for h, _f in imported], found)
          job.main(add_sources)
    handles = list(dict.fromkeys(service.report.handles))
    if self.tag and handles and not job.cancelled:
      compare_service = CompareService(self.db, cache)

      def plan():
        self.check(job)
        items = compare_service.plan(handles, 0, True)
        compare_service.prepare()
        return items
      self.outcomes = compare_items(self, job, compare_service, job.main(plan))
    return self.partial_text()

  def confirm(self, generation):
    """ the proposals of one generation; the ticked ones, or None to stop """
    dialog = Gtk.Dialog(title=_('FamilySearch: import generation %d') % generation.number,
                        transient_for=self.window, modal=True)
    dialog.add_button(_('_Stop'), Gtk.ResponseType.CANCEL)
    dialog.add_button(_('_Import ticked'), Gtk.ResponseType.OK)
    dialog.set_default_size(1150, 460)
    store = Gtk.ListStore(bool, str, str, str, str, str, int)
    for index, proposal in enumerate(generation.proposals):
      notes = '; '.join(t for t in (proposal.why, proposal.notes) if t)
      store.append([proposal.ticked, '%s of %s' % (_(proposal.action.role),
                                                   proposal.child_text),
                    _(proposal.what), proposal.gramps_text, proposal.fs_text, notes, index])
    view = Gtk.TreeView(model=store)
    toggle = Gtk.CellRendererToggle()

    def toggled(_renderer, path):
      store[path][0] = not store[path][0]
    toggle.connect('toggled', toggled)
    view.append_column(Gtk.TreeViewColumn(_('Import'), toggle, active=0))
    for title, column in ((_('Role'), 1), (_('Action'), 2), ('Gramps', 3),
                          ('FamilySearch', 4), (_('Why'), 5)):
      view_column = Gtk.TreeViewColumn(title, Gtk.CellRendererText(), text=column)
      view_column.set_resizable(True)
      view_column.set_sort_column_id(column)
      view.append_column(view_column)
    view.set_tooltip_column(5)
    scrolled = Gtk.ScrolledWindow()
    scrolled.set_vexpand(True)
    scrolled.add(view)
    label = Gtk.Label(label=_('Ticked: what will be written. A Gramps person is linked only '
                              'when it is certainly the same (name, a year that agrees, '
                              'family); otherwise the ancestor is created and the possible '
                              'matches are listed under Why. An unticked ancestor stops '
                              'that line.'))
    label.set_xalign(0)
    label.set_line_wrap(True)
    buttons = Gtk.Box(spacing=6)
    for text, value in ((_('Tick all'), True), (_('Untick all'), False)):
      button = Gtk.Button(label=text)
      button.connect('clicked', lambda _b, v=value: [row.__setitem__(0, v) for row in store])
      buttons.pack_start(button, False, False, 0)
    area = dialog.get_content_area()
    area.pack_start(label, False, False, 6)
    area.pack_start(buttons, False, False, 0)
    area.pack_start(scrolled, True, True, 0)
    dialog.show_all()
    response = dialog.run()
    ticked = [generation.proposals[row[6]] for row in store if row[0]]
    dialog.destroy()
    return ticked if response == Gtk.ResponseType.OK else None
