#
# FamilySearch Sync - Copyright © 2026 Antonio Arias - GPL-3.0-or-later
#
"""
Copy FamilySearch data to a Gramps person, without losing Gramps data:
apply the CopyActions planned by compare.copy (Gramps thread, inside the
caller's transaction, so that one Undo reverts the whole copy).
"""
from ..compare.copy import (ADD_EVENT, ADD_NAME, EVENT_DATE, EVENT_PLACE, PRIMARY_NAME, SEX,
                            CopyAction, actions_for, default_actions)
from ..gramps_adapter import writer

__all__ = ['CopyAction', 'actions_for', 'default_actions', 'apply_action', 'apply_actions']


def apply_action(db, handle, action, txn):
  """ apply one action -> True if Gramps changed """
  if action.kind == PRIMARY_NAME:
    return writer.set_primary_name(db, handle, action.value, txn)
  if action.kind == ADD_NAME:
    return writer.add_alternate_name(db, handle, action.value, txn)
  if action.kind == SEX:
    return writer.set_gender(db, handle, action.value, txn)
  if action.kind == ADD_EVENT:
    writer.add_event(db, handle, action.value, txn)
    return True
  if action.kind in (EVENT_DATE, EVENT_PLACE):
    if action.kind == EVENT_DATE:
      changed = writer.set_event_date(db, action.target, action.value, replace=True, txn=txn)
    else:
      changed = writer.set_event_place(db, action.target, action.value, replace=True,
                                       txn=txn, place_id=action.place_id)
    if action.fact_id:
      # remember which FamilySearch fact it is: later comparisons pair them by id
      changed |= writer.link_event(db, action.target, action.fact_id, txn)
    return changed
  raise ValueError('unknown copy action %r' % action.kind)


def apply_actions(db, handle, actions, txn):
  """ apply several actions in order -> list of the actions that changed Gramps """
  return [action for action in actions if apply_action(db, handle, action, txn)]
