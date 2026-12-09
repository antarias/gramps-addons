#
# FamilySearch Sync - Copyright © 2026 Antonio Arias - GPL-3.0-or-later
#
"""
A background job: network work in a thread, Gramps work in the GTK thread.

  job = Job(on_finish=..., on_error=...)
  job.start(work)          # work(job) runs in a thread

Inside work, job.main(func, *args) runs func in the GTK main thread (where
the Gramps database may be used) and returns its result to the thread;
job.cancelled tells whether the user pressed Cancel; job.progress(...)
updates the progress window. on_finish(result) / on_error(exception) are
called in the GTK thread.
"""
import sys
import threading
import traceback

from gi.repository import GLib


class Job:

  def __init__(self, on_finish=None, on_error=None, on_progress=None):
    self.on_finish = on_finish
    self.on_error = on_error
    self.on_progress = on_progress
    self._cancel = threading.Event()
    self.thread = None

  @property
  def cancelled(self):
    return self._cancel.is_set()

  def cancel(self):
    self._cancel.set()

  def start(self, work):
    def target():
      try:
        result = work(self)
      except BaseException as error:          # reported in the GTK thread
        if not getattr(error, 'quiet', False):
          traceback.print_exc(file=sys.stderr)
        GLib.idle_add(self._call, self.on_error, error)
        return
      GLib.idle_add(self._call, self.on_finish, result)
    self.thread = threading.Thread(target=target, name='FamilySearchSync', daemon=True)
    self.thread.start()

  @staticmethod
  def _call(func, *args):
    if func is not None:
      func(*args)
    return False

  def main(self, func, *args):
    """ run func(*args) in the GTK thread and return its result here """
    done = threading.Event()
    box = {}

    def call():
      try:
        box['result'] = func(*args)
      except BaseException as error:
        box['error'] = error
      done.set()
      return False
    GLib.idle_add(call)
    done.wait()
    if 'error' in box:
      raise box['error']
    return box.get('result')

  def progress(self, text=None, fraction=None):
    if self.on_progress is not None:
      GLib.idle_add(self._call, self.on_progress, text, fraction)
