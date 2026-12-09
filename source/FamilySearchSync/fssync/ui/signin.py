#
# FamilySearch Sync - Copyright © 2026 Antonio Arias
# Dialog from PersonFS, Copyright © 2022 Jean Michault
# License «GPL-3.0-or-later»
#
"""
Sign-in dialog (system browser + pasted "User Info (JWT)") and the choice of
where FamilySearch data comes from.

with_client(parent, callback) calls callback(FsClient) once a session is
available, asking to sign in if needed. The check of what the user pasted
runs in a worker thread, so Gramps never freezes.

For development only: if the environment variable FSSYNC_CAPTURE names a
folder made by dev/fs_capture.py, the data is read from it and no sign-in
is asked.
"""
import os
import webbrowser

from gi.repository import GLib, Gtk

from .. import auth
from ..fsclient import FsClient, NetworkSource, CaptureSource, SessionExpired, FsError
from .i18n import _
from .worker import Job

CAPTURE_VARIABLE = 'FSSYNC_CAPTURE'


def capture_folder():
  folder = os.environ.get(CAPTURE_VARIABLE)
  return folder if folder and os.path.isdir(folder) else None


def client_now():
  """ an FsClient if one can be made without asking the user, else None """
  folder = capture_folder()
  if folder:
    return FsClient(CaptureSource(folder))
  session = auth.SignIn.current()
  return FsClient(NetworkSource(session)) if session else None


def with_client(parent, callback):
  """ callback(FsClient) now if signed in, else after the user signs in """
  client = client_now()
  if client is not None:
    callback(client)
    return
  SignInDialog(parent, lambda session: callback(FsClient(NetworkSource(session))))


class SignInDialog:

  def __init__(self, parent, on_signed_in):
    self.on_signed_in = on_signed_in
    self.url = auth.authorization_url()
    self.job = None
    dialog = self.dialog = Gtk.Dialog(title=_('FamilySearch: sign in with your browser'),
                                      transient_for=parent, modal=True)
    dialog.add_button(_('_Cancel'), Gtk.ResponseType.CANCEL)
    self.connect_button = dialog.add_button(_('_Connect'), Gtk.ResponseType.OK)
    dialog.set_default_size(620, 380)
    box = dialog.get_content_area()
    box.set_spacing(8)
    box.set_border_width(10)
    text = Gtk.Label(label=_(
        '1. Click "Open FamilySearch" and sign in in your browser '
        '(two-step verification included).\n'
        '2. You will land on a page titled "FamilySearch Authenticator". '
        'Copy the whole block under "User Info (JWT)".\n'
        '3. Paste it below and click "Connect".\n\n'
        'Your password is typed only on the FamilySearch page. The sign-in '
        'lasts until Gramps is closed and is not saved.'))
    text.set_line_wrap(True)
    text.set_xalign(0)
    box.pack_start(text, False, False, 0)
    open_button = Gtk.Button(label=_('Open FamilySearch'))
    open_button.connect('clicked', lambda _b: webbrowser.open(self.url))
    box.pack_start(open_button, False, False, 0)
    self.text_view = Gtk.TextView()
    self.text_view.set_wrap_mode(Gtk.WrapMode.CHAR)
    scrolled = Gtk.ScrolledWindow()
    scrolled.set_vexpand(True)
    scrolled.add(self.text_view)
    box.pack_start(scrolled, True, True, 0)
    status = Gtk.Box(spacing=6)
    self.spinner = Gtk.Spinner()
    status.pack_start(self.spinner, False, False, 0)
    self.status = Gtk.Label(label='')
    self.status.set_xalign(0)
    self.status.set_line_wrap(True)
    status.pack_start(self.status, True, True, 0)
    box.pack_start(status, False, False, 0)
    dialog.connect('response', self._response)
    dialog.show_all()
    # open the browser once the dialog is drawn
    GLib.idle_add(lambda: webbrowser.open(self.url) and False)

  def _pasted(self):
    buffer = self.text_view.get_buffer()
    return buffer.get_text(buffer.get_start_iter(), buffer.get_end_iter(), False)

  def _response(self, dialog, response):
    if response != Gtk.ResponseType.OK:
      if self.job is not None:
        self.job.cancel()
      dialog.destroy()
      return
    pasted = self._pasted()
    token, code = auth.parse_pasted(pasted)
    if not token and not code:
      self.status.set_text(_('Paste the whole block under "User Info (JWT)".'))
      return
    self.connect_button.set_sensitive(False)
    self.spinner.start()
    self.status.set_text(_('Checking the sign-in with FamilySearch…'))
    self.job = Job(on_finish=self._done, on_error=self._failed)
    self.job.start(lambda job: auth.sign_in(pasted))

  def _done(self, result):
    if self.job is not None and self.job.cancelled:
      return
    session, user = result
    auth.SignIn.set(session, user)
    self.dialog.destroy()
    self.on_signed_in(session)

  def _failed(self, error):
    if self.job is not None and self.job.cancelled:
      return
    self.spinner.stop()
    self.connect_button.set_sensitive(True)
    if isinstance(error, SessionExpired):
      self.status.set_text(_('FamilySearch did not accept what was pasted. '
                             'Sign in again and copy the whole block.'))
    elif isinstance(error, FsError):
      self.status.set_text(_('FamilySearch cannot be reached. Check the connection '
                             'and try again.'))
    else:
      self.status.set_text(_('Nothing usable was pasted.'))
