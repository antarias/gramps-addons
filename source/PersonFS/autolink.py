#
# Gramplet - fs (interface for FamilySearch)
#
# Copyright © 2026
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
Tool "FamilySearch: Auto-link Ancestors".

Starting from a Gramps person that is already linked to FamilySearch
(attribute _FSFTID), walk up the tree one generation at a time. For every
Gramps parent without _FSFTID, look at the corresponding FamilySearch parent,
score the match (matching.py) and propose the link. The user confirms the
proposals of each generation before anything is written; only confirmed
links are written, and only linked people are used to climb further.
Nothing is ever written to FamilySearch.
"""

from gi.repository import Gtk

from gramps.gen.db import DbTxn
from gramps.gen.display.name import displayer as name_displayer
from gramps.gen.lib import EventType, Person
from gramps.gen.plug.menu import BooleanOption, NumberOption, PersonOption

from gramps.gui.dialog import WarningDialog
from gramps.gui.plug import MenuToolOptions, PluginWindows
from gramps.gui.utils import ProgressMeter

from gramps.gen.const import GRAMPS_LOCALE as glocale
try:
  _trans = glocale.get_addon_translator(__file__)
except ValueError:
  # no translation of this addon in the user's language: fall back to
  # English instead of showing the Esperanto source strings
  _trans = glocale.get_addon_translator(__file__, languages=list(glocale.language) + ["en"])
_ = _trans.gettext

try:
  import gedcomx_v1
except ImportError:
  pass

import PersonFS
import tree
import utila
import matching

GEDCOMX_MALE = 'http://gedcomx.org/Male'
GEDCOMX_FEMALE = 'http://gedcomx.org/Female'
GEDCOMX_BIRTH_TYPES = ('http://gedcomx.org/Birth', 'http://gedcomx.org/Christening',
                       'http://gedcomx.org/Baptism')
GEDCOMX_DEATH_TYPES = ('http://gedcomx.org/Death', 'http://gedcomx.org/Burial')


#------------------------------------------------------------------------
# data extraction
#------------------------------------------------------------------------

def _gramps_year(db, person, event_types):
  for event_type in event_types:
    event = utila.get_grevent(db, person, EventType(event_type))
    if event and event.get_date_object() and event.get_date_object().get_year():
      return event.get_date_object().get_year()
  return None


def gramps_summary(db, person):
  """ Gramps Person -> matching.PersonSummary """
  name = person.get_primary_name()
  surname = ' '.join(s.get_surname() for s in name.get_surname_list() if s.get_surname())
  sex = {Person.MALE: 'M', Person.FEMALE: 'F'}.get(person.get_gender())
  return matching.PersonSummary(
      given=name.get_first_name(),
      surname=surname,
      sex=sex,
      birth_year=_gramps_year(db, person, (EventType.BIRTH, EventType.BAPTISM, EventType.CHRISTEN)),
      death_year=_gramps_year(db, person, (EventType.DEATH, EventType.BURIAL)))


def _fs_year(fs_person, fact_types):
  for fact_type in fact_types:
    fact = utila.get_fsfact(fs_person, fact_type)
    if fact and fact.date and fact.date.formal:
      formal = fact.date.formal
      for date in (formal.unuaDato, formal.finalaDato):
        if date and date.jaro:
          return int(date.jaro)
  return None


def fs_summary(fs_person):
  """ gedcomx Person -> matching.PersonSummary """
  name = fs_person.akPrefNomo()
  sex = None
  if fs_person.gender and fs_person.gender.type == GEDCOMX_MALE:
    sex = 'M'
  elif fs_person.gender and fs_person.gender.type == GEDCOMX_FEMALE:
    sex = 'F'
  return matching.PersonSummary(
      given=name.akGiven(),
      surname=name.akSurname(),
      sex=sex,
      birth_year=_fs_year(fs_person, GEDCOMX_BIRTH_TYPES),
      death_year=_fs_year(fs_person, GEDCOMX_DEATH_TYPES))


def describe(summary):
  """ short text 'Given Surname (1800-1870)' """
  years = '%s-%s' % (summary.birth_year or '?', summary.death_year or '?')
  return '%s %s (%s)' % (summary.given, summary.surname, years)


def fs_parent_ids(fs_person):
  """ ids of the FamilySearch parents of a person """
  ids = set()
  for relationship in getattr(fs_person, '_gepatroj', None) or ():
    for member in (relationship.person1, relationship.person2):
      if member and member.resourceId and member.resourceId != fs_person.id:
        ids.add(member.resourceId)
  return ids


def split_by_sex(fsids):
  fathers, mothers = [], []
  for fsid in fsids:
    fs_person = gedcomx_v1.Person._indekso.get(fsid)
    if not fs_person or not fs_person.gender:
      continue
    if fs_person.gender.type == GEDCOMX_MALE:
      fathers.append(fsid)
    elif fs_person.gender.type == GEDCOMX_FEMALE:
      mothers.append(fsid)
  return fathers, mothers


#------------------------------------------------------------------------
# options
#------------------------------------------------------------------------

class FSAutoLinkOptions(MenuToolOptions):

  def __init__(self, name, person_id=None, dbstate=None):
    self.db = dbstate.get_database()
    MenuToolOptions.__init__(self, name, person_id, dbstate)

  def add_menu_options(self, menu):
    category = _("Options")
    self.__start_person = PersonOption(_("Start person (already linked to FamilySearch)"))
    self.__start_person.set_help(_("The person to start climbing from. It must have an _FSFTID."))
    menu.add_option(category, "pid", self.__start_person)

    self.__generations = NumberOption(_("Number of generations"), 10, 1, 30)
    self.__generations.set_help(_("How many generations to climb."))
    menu.add_option(category, "generations", self.__generations)

    self.__preselect_medium = BooleanOption(_("Also preselect medium-confidence proposals"), False)
    self.__preselect_medium.set_help(_("If checked, medium-confidence proposals are preselected too."))
    menu.add_option(category, "preselect_medium", self.__preselect_medium)


#------------------------------------------------------------------------
# confirmation dialog
#------------------------------------------------------------------------

def confirm_proposals(parent, generation, proposals, preselect_medium):
  """
  show the proposals of one generation; returns the list of accepted
  proposals, or None if the user wants to stop.
  """
  dialog = Gtk.Dialog(title=_("FamilySearch: proposals for generation %d") % generation,
                      transient_for=parent, modal=True)
  dialog.add_button(_("_Stop"), Gtk.ResponseType.CANCEL)
  dialog.add_button(_("_Link selected"), Gtk.ResponseType.OK)
  dialog.set_default_size(1000, 420)

  store = Gtk.ListStore(bool, str, str, str, str, int, str, int)
  for index, proposal in enumerate(proposals):
    level = proposal['result'].level
    selected = level == 'high' or (preselect_medium and level == 'medium')
    store.append([selected, proposal['role'], proposal['gramps_text'], proposal['fs_text'],
                  proposal['fsid'], proposal['result'].score,
                  ', '.join(proposal['result'].conflicts), index])

  view = Gtk.TreeView(model=store)
  toggle = Gtk.CellRendererToggle()

  def on_toggled(_renderer, path):
    store[path][0] = not store[path][0]
  toggle.connect('toggled', on_toggled)
  view.append_column(Gtk.TreeViewColumn(_("Link"), toggle, active=0))
  for title, column in ((_("Role"), 1), ("Gramps", 2), ("FamilySearch", 3), ("FSID", 4),
                        (_("Score"), 5), (_("Conflicts"), 6)):
    view_column = Gtk.TreeViewColumn(title, Gtk.CellRendererText(), text=column)
    view_column.set_resizable(True)
    view_column.set_sort_column_id(column)
    view.append_column(view_column)

  scrolled = Gtk.ScrolledWindow()
  scrolled.set_vexpand(True)
  scrolled.add(view)
  help_label = Gtk.Label(label=_("High-confidence proposals (score ≥ %d) are preselected. "
                                 "Check the others before ticking them.") % matching.HIGH_THRESHOLD)
  help_label.set_xalign(0)
  dialog.get_content_area().pack_start(help_label, False, False, 6)
  dialog.get_content_area().pack_start(scrolled, True, True, 0)
  dialog.show_all()
  response = dialog.run()
  accepted = [proposals[row[7]] for row in store if row[0]]
  dialog.destroy()
  if response != Gtk.ResponseType.OK:
    return None
  return accepted


#------------------------------------------------------------------------
# tool
#------------------------------------------------------------------------

class FSAutoLink(PluginWindows.ToolManagedWindowBatch):

  def get_title(self):
    return _("FamilySearch: Auto-link Ancestors")

  def initial_frame(self):
    return _("Options")

  def run(self):
    self.db = self.dbstate.get_database()
    menu = self.options.menu
    pid = menu.get_option_by_name('pid').get_value()
    generations = menu.get_option_by_name('generations').get_value()
    preselect_medium = menu.get_option_by_name('preselect_medium').get_value()

    start_person = self.db.get_person_from_gramps_id(pid) if pid else None
    if not start_person:
      WarningDialog(_("Choose a start person."), parent=self.uistate.window)
      return
    start_fsid = utila.get_fsftid(start_person)
    if not start_fsid:
      WarningDialog(_("%s is not linked to FamilySearch (no _FSFTID). "
                      "Link this person first with the FS gramplet.")
                    % name_displayer.display(start_person),
                    parent=self.uistate.window)
      return
    session = PersonFS.PersonFS.aki_sesio(self)
    if not session or not session.logged:
      # aki_sesio already showed why; without a session every download fails
      # silently and the report would be meaningless
      return
    if not PersonFS.PersonFS.fs_Tree:
      PersonFS.PersonFS.fs_Tree = tree.Tree()
      PersonFS.PersonFS.fs_Tree._getsources = False
    fs_tree = PersonFS.PersonFS.fs_Tree

    # FSIDs already used in Gramps
    used_fsids = dict()
    for handle in self.db.iter_person_handles():
      fsid = utila.get_fsftid(self.db.get_person_from_handle(handle))
      if fsid:
        used_fsids[fsid] = handle

    stats = {'linked': 0, 'already_linked': 0}
    report = {'conflicts': [], 'rejected': [], 'missing_in_fs': [], 'missing_in_gramps': []}

    current = [(start_person.get_handle(), start_fsid)]
    visited = set()
    progress = ProgressMeter(self.get_title(), '', can_cancel=True, parent=self.uistate.window)
    try:
      for generation in range(1, generations + 1):
        # with pedigree collapse the same ancestor is reached through several
        # children: keep each person once (order kept for a stable report)
        current = list(dict.fromkeys((handle, fsid) for handle, fsid in current
                                     if handle not in visited))
        if not current:
          break
        visited.update(handle for handle, _fsid in current)
        progress.set_pass(_("Generation %d: loading FamilySearch") % generation, 2)
        if progress.get_cancelled():
          break
        fs_tree.add_persons([fsid for _handle, fsid in current])
        progress.step()
        parents_by_child = dict()
        for _handle, fsid in current:
          fs_person = gedcomx_v1.Person._indekso.get(fsid)
          parents_by_child[fsid] = fs_parent_ids(fs_person) if fs_person else set()
        all_parents = set().union(*parents_by_child.values()) if parents_by_child else set()
        if all_parents:
          fs_tree.add_persons(all_parents)
        progress.step()

        proposals = []
        next_generation = []
        handled_parents = set()
        for handle, fsid in current:
          child = self.db.get_person_from_handle(handle)
          child_name = name_displayer.display(child)
          fs_fathers, fs_mothers = split_by_sex(parents_by_child.get(fsid, set()))
          father = mother = None
          family_handle = child.get_main_parents_family_handle()
          if family_handle:
            family = self.db.get_family_from_handle(family_handle)
            if family.get_father_handle():
              father = self.db.get_person_from_handle(family.get_father_handle())
            if family.get_mother_handle():
              mother = self.db.get_person_from_handle(family.get_mother_handle())
          for role, gramps_parent, fs_candidates in (
              (_("father of %s") % child_name, father, fs_fathers),
              (_("mother of %s") % child_name, mother, fs_mothers)):
            # siblings in the same generation share their parents: propose
            # and report each parent only once
            if gramps_parent:
              if gramps_parent.get_handle() in handled_parents:
                continue
              handled_parents.add(gramps_parent.get_handle())
            self._handle_role(role, gramps_parent, fs_candidates, used_fsids, proposals,
                              next_generation, stats, report)

        if proposals:
          accepted = confirm_proposals(self.uistate.window, generation, proposals,
                                       preselect_medium)
          if accepted is None:
            break
          accepted_ids = {id(proposal) for proposal in accepted}
          if accepted:
            with DbTxn(_("FamilySearch: Auto-link Ancestors"), self.db):
              for proposal in accepted:
                person = self.db.get_person_from_handle(proposal['handle'])
                utila.ligi_gr_fs(self.db, person, proposal['fsid'])
                used_fsids[proposal['fsid']] = proposal['handle']
                next_generation.append((proposal['handle'], proposal['fsid']))
                stats['linked'] += 1
          for proposal in proposals:
            if id(proposal) not in accepted_ids:
              report['rejected'].append('%s: %s ↔ %s [%s] (%d)' % (
                  proposal['role'], proposal['gramps_text'], proposal['fs_text'],
                  proposal['fsid'], proposal['result'].score))
        current = next_generation
    finally:
      progress.close()

    self._write_report(stats, report)

  def _handle_role(self, role, gramps_parent, fs_candidates, used_fsids, proposals,
                   next_generation, stats, report):
    if not gramps_parent and not fs_candidates:
      return
    if gramps_parent and not fs_candidates:
      report['missing_in_fs'].append('%s: %s' % (role, name_displayer.display(gramps_parent)))
      return
    if not gramps_parent:
      for fsid in fs_candidates:
        fs_person = gedcomx_v1.Person._indekso.get(fsid)
        text = describe(fs_summary(fs_person)) if fs_person else fsid
        report['missing_in_gramps'].append('%s: %s [%s]' % (role, text, fsid))
      return
    parent_fsid = utila.get_fsftid(gramps_parent)
    if parent_fsid:
      if parent_fsid in fs_candidates:
        stats['already_linked'] += 1
        next_generation.append((gramps_parent.get_handle(), parent_fsid))
      else:
        report['conflicts'].append(_('%s: %s has %s, but FamilySearch shows %s')
                                   % (role, name_displayer.display(gramps_parent), parent_fsid,
                                      ', '.join(fs_candidates)))
      return
    gramps_parent_summary = gramps_summary(self.db, gramps_parent)
    best = None
    for fsid in fs_candidates:
      fs_person = gedcomx_v1.Person._indekso.get(fsid)
      if not fs_person:
        continue
      fs_parent_summary = fs_summary(fs_person)
      result = matching.compare(gramps_parent_summary, fs_parent_summary)
      if len(fs_candidates) > 1:
        result.conflicts.append(_('%d parents in FS') % len(fs_candidates))
      if fsid in used_fsids and used_fsids[fsid] != gramps_parent.get_handle():
        other = self.db.get_person_from_handle(used_fsids[fsid])
        result.conflicts.append(_('FSID already used by %s') % name_displayer.display(other))
        result.score = min(result.score, matching.MEDIUM_THRESHOLD - 1)
      if best is None or result.score > best['result'].score:
        best = {'role': role, 'handle': gramps_parent.get_handle(), 'fsid': fsid,
                'result': result, 'gramps_text': describe(gramps_parent_summary),
                'fs_text': describe(fs_parent_summary)}
    if best:
      proposals.append(best)

  def _write_report(self, stats, report):
    lines = [
      _("New links: %d") % stats['linked'],
      _("Parents already linked: %d") % stats['already_linked'],
      '',
    ]
    for title, key in ((_("Conflicts (check by hand)"), 'conflicts'),
                       (_("Rejected proposals"), 'rejected'),
                       (_("Parents only in Gramps (missing in FamilySearch)"), 'missing_in_fs'),
                       (_("Parents only in FamilySearch (can be imported)"), 'missing_in_gramps')):
      lines.append('%s: %d' % (title, len(report[key])))
      lines.extend('  ' + item for item in report[key])
      lines.append('')
    text = '\n'.join(lines)
    print(text)
    try:
      self.results_write(text + '\n')
    except AttributeError:
      pass
