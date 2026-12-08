"""Application-wide zoom controls for the Windows Tk interface."""

import tkinter
import weakref

import customtkinter as ctk
from PIL import Image, ImageTk

from electrocalc.core.zoom import (
    DEFAULT_ZOOM,
    ZOOM_STEP,
    clamp_zoom,
    zoom_percent,
)

_current_image_zoom = DEFAULT_ZOOM
_photo_sources = weakref.WeakKeyDictionary()


def _resize_photo(photo, source, scale):
    width = max(1, round(source.width * scale))
    height = max(1, round(source.height * scale))
    photo._PhotoImage__photo.configure(width=width, height=height)
    if (width, height) == source.size:
        photo.paste(source)
    else:
        photo.paste(source.resize((width, height), Image.Resampling.LANCZOS))


def _photo_inner(photo):
    return getattr(photo, "_PhotoImage__photo", None)


def photo_image(image, master=None):
    """Create a Tk photo image that can be resized with global zoom."""
    source = image.copy()
    photo = ImageTk.PhotoImage(source, master=master)
    _photo_sources[photo] = source
    _resize_photo(photo, source, _current_image_zoom)
    return photo


def set_photo_zoom(value, root=None):
    """Resize registered photos that belong to the current Tk interpreter.

    Photos created under a destroyed Tk root keep their Python objects alive
    (for example the login window object is still referenced while the main
    window starts), but their Tcl image commands are gone. Touching them
    raises TclError (the reported pyimage2 crash), so entries whose
    interpreter or Tcl image command no longer exists are dropped here.
    """
    global _current_image_zoom
    _current_image_zoom = clamp_zoom(value)
    if not _photo_sources:
        return
    if root is None:
        root = tkinter._default_root
    interp = getattr(root, "tk", None)
    live_names = None
    if interp is not None:
        try:
            live_names = set(interp.call("image", "names"))
        except tkinter.TclError:
            interp = None
    stale = []
    for photo, source in list(_photo_sources.items()):
        inner = _photo_inner(photo)
        name = getattr(inner, "name", None)
        photo_interp = getattr(inner, "tk", None)
        if interp is None or photo_interp is not interp or not name \
                or name not in live_names:
            stale.append(photo)
            continue
        _resize_photo(photo, source, _current_image_zoom)
    for photo in stale:
        del _photo_sources[photo]


class TkZoomController:
    def __init__(self, root, username, initial=DEFAULT_ZOOM, on_change=None,
                 on_input=None):
        self.root = root
        self.username = str(username or "").strip()
        self.on_change = on_change
        self.on_input = on_input
        self.scale = DEFAULT_ZOOM
        self._base_tk_scaling = float(root.tk.call("tk", "scaling"))
        self.set_zoom(initial, persist=False)
        self._bind_controls()

    def _bind(self, sequence, callback):
        self.root.bind_all(sequence, callback, add="+")

    def _bind_controls(self):
        for sequence in ("<Control-plus>", "<Control-equal>",
                         "<Control-KP_Add>"):
            self._bind(sequence, lambda _event: self._adjust(ZOOM_STEP))
        for sequence in ("<Control-minus>", "<Control-KP_Subtract>"):
            self._bind(sequence, lambda _event: self._adjust(-ZOOM_STEP))
        for sequence in ("<Control-0>", "<Control-KP_0>"):
            self._bind(sequence, lambda _event: self._reset())
        self._bind("<Control-MouseWheel>", self._on_mouse_wheel)
        self._bind("<Control-Button-4>",
                   lambda _event: self._adjust(ZOOM_STEP))
        self._bind("<Control-Button-5>",
                   lambda _event: self._adjust(-ZOOM_STEP))

    def _mark_input(self):
        if self.on_input is not None:
            self.on_input()

    def _adjust(self, amount):
        self._mark_input()
        self.set_zoom(self.scale + amount)
        return "break"

    def _reset(self):
        self._mark_input()
        self.set_zoom(DEFAULT_ZOOM)
        return "break"

    def _on_mouse_wheel(self, event):
        delta = getattr(event, "delta", 0)
        if not delta:
            return "break"
        return self._adjust(ZOOM_STEP if delta > 0 else -ZOOM_STEP)

    def zoom_in(self):
        self.set_zoom(self.scale + ZOOM_STEP)

    def zoom_out(self):
        self.set_zoom(self.scale - ZOOM_STEP)

    def reset(self):
        self.set_zoom(DEFAULT_ZOOM)

    def set_zoom(self, value, persist=True):
        self.scale = clamp_zoom(value)
        ctk.set_widget_scaling(self.scale)
        self.root.tk.call(
            "tk", "scaling", self._base_tk_scaling * self.scale
        )
        set_photo_zoom(self.scale, self.root)
        if persist and self.username:
            from electrocalc.core.settings import set_user_zoom
            set_user_zoom(self.username, self.scale)
        if self.on_change is not None:
            self.on_change(self.scale)
        return self.scale

    @property
    def percent(self):
        return zoom_percent(self.scale)
