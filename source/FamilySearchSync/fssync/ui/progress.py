#
# FamilySearch Sync - Copyright © 2026 Antonio Arias - GPL-3.0-or-later
#
""" a small non-modal window with a progress bar and a Cancel button """
from gi.repository import Gtk

from .i18n import _


class ProgressWindow:

  def __init__(self, parent, title, on_cancel):
    self.window = Gtk.Window(title=title)
    if parent is not None:
      self.window.set_transient_for(parent)
      self.window.set_position(Gtk.WindowPosition.CENTER_ON_PARENT)
    self.window.set_default_size(420, -1)
    self.window.connect('delete-event', lambda *_a: self._cancel() or True)
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
    box.set_border_width(12)
    self.label = Gtk.Label(label=_('Starting…'))
    self.label.set_xalign(0)
    self.label.set_ellipsize(3)            # Pango.EllipsizeMode.END
    box.pack_start(self.label, False, False, 0)
    self.bar = Gtk.ProgressBar()
    self.bar.set_show_text(True)
    box.pack_start(self.bar, False, False, 0)
    buttons = Gtk.ButtonBox(orientation=Gtk.Orientation.HORIZONTAL)
    buttons.set_layout(Gtk.ButtonBoxStyle.END)
    self.cancel_button = Gtk.Button.new_with_mnemonic(_('_Cancel'))
    self.cancel_button.connect('clicked', lambda _b: self._cancel())
    buttons.add(self.cancel_button)
    box.pack_start(buttons, False, False, 0)
    self.window.add(box)
    self._on_cancel = on_cancel
    self.window.show_all()

  def _cancel(self):
    self.cancel_button.set_sensitive(False)
    self.label.set_text(_('Cancelling…'))
    self._on_cancel()

  def update(self, text=None, fraction=None):
    if text is not None:
      self.label.set_text(text)
    if fraction is None:
      self.bar.pulse()
    else:
      self.bar.set_fraction(max(0.0, min(1.0, fraction)))
      self.bar.set_text('%d%%' % int(100 * fraction))

  def close(self):
    self.window.destroy()
