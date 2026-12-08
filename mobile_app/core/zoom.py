"""Root viewport scaling and modal scaling for the Android UI."""

import math

from kivy.core.window import Window
from kivy.graphics import Color, PopMatrix, PushMatrix, Rectangle, Scale, Translate
from kivy.metrics import dp
from kivy.utils import platform
from kivy.uix.scrollview import ScrollView
from kivy.uix.widget import Widget
from kivymd.uix.dialog import MDDialog

from electrocalc.core.zoom import (
    DEFAULT_ZOOM,
    MAX_ZOOM,
    MIN_ZOOM,
    clamp_zoom,
)


def zoomed_viewport_size(width, height, scale):
    scale = clamp_zoom(scale)
    return max(width, width * scale), max(height, height * scale)


def unscale_point(point, origin, scale):
    scale = clamp_zoom(scale)
    return (
        origin[0] + (point[0] - origin[0]) / scale,
        origin[1] + (point[1] - origin[1]) / scale,
    )


class ZoomContent(Widget):
    def __init__(self, screen_manager, viewport_size, zoom=DEFAULT_ZOOM,
                 **kwargs):
        super().__init__(size_hint=(None, None), **kwargs)
        self.screen_manager = screen_manager
        self.viewport_size = tuple(viewport_size)
        self.zoom = clamp_zoom(zoom)
        self.screen_manager.size_hint = (None, None)
        self.add_widget(self.screen_manager)

        with self.canvas.before:
            PushMatrix()
            self._to_origin = Translate()
            self._scale = Scale()
            self._from_origin = Translate()
        with self.canvas.after:
            PopMatrix()

        self.bind(pos=self._layout_content, size=self._layout_content)
        self.bind(pos=self._sync_transform, size=self._sync_transform)
        self._layout_content()
        self._sync_transform()

    def set_viewport_size(self, size):
        self.viewport_size = (max(1.0, size[0]), max(1.0, size[1]))
        self._layout_content()

    def set_zoom(self, value):
        self.zoom = clamp_zoom(value)
        self._layout_content()
        self._sync_transform()

    def _layout_content(self, *_args):
        width, height = self.viewport_size
        self.size = zoomed_viewport_size(width, height, self.zoom)
        scaled_width = width * self.zoom
        scaled_height = height * self.zoom
        offset_x = max(0.0, (self.width - scaled_width) / 2.0)
        offset_y = max(0.0, (self.height - scaled_height) / 2.0)
        self.screen_manager.size = (width, height)
        self.screen_manager.pos = (
            self.x + offset_x / self.zoom,
            self.y + offset_y / self.zoom,
        )

    def _sync_transform(self, *_args):
        self._to_origin.x = self.x
        self._to_origin.y = self.y
        self._scale.x = self.zoom
        self._scale.y = self.zoom
        self._scale.z = 1.0
        self._from_origin.x = -self.x
        self._from_origin.y = -self.y

    def _dispatch_scaled_touch(self, method_name, touch):
        if self.zoom == 1.0:
            return getattr(super(), method_name)(touch)
        touch.push()
        try:
            touch.apply_transform_2d(
                lambda x, y: unscale_point(
                    (x, y), self.pos, self.zoom
                )
            )
            return getattr(super(), method_name)(touch)
        finally:
            touch.pop()

    def on_touch_down(self, touch):
        return self._dispatch_scaled_touch("on_touch_down", touch)

    def on_touch_move(self, touch):
        return self._dispatch_scaled_touch("on_touch_move", touch)

    def on_touch_up(self, touch):
        return self._dispatch_scaled_touch("on_touch_up", touch)


class ZoomViewport(ScrollView):
    def __init__(self, screen_manager, on_zoom=None, background_color=None,
                 **kwargs):
        kwargs.setdefault("do_scroll_x", True)
        kwargs.setdefault("do_scroll_y", True)
        kwargs.setdefault("bar_width", dp(3))
        super().__init__(**kwargs)
        self.on_zoom = on_zoom
        self.zoom = DEFAULT_ZOOM
        self.allow_pinch = platform == "android"
        self._pinch_touches = {}
        self._pinch_start_distance = 0.0
        self._pinch_start_zoom = DEFAULT_ZOOM
        self._pinch_changed = False
        self._background_color = background_color or (1, 1, 1, 1)
        with self.canvas.before:
            self._background = Color(*self._background_color)
            self._background_rect = Rectangle()
        self.content = ZoomContent(screen_manager, self.size, self.zoom)
        self.add_widget(self.content)
        self.bind(size=self._on_viewport_size)
        self.bind(pos=self._update_background, size=self._update_background)
        self._on_viewport_size()
        self._update_background()

    def set_background_color(self, color):
        self._background_color = tuple(color)
        self._background.rgba = self._background_color

    def _update_background(self, *_args):
        self._background_rect.pos = self.pos
        self._background_rect.size = self.size

    def _on_viewport_size(self, *_args):
        self.content.set_viewport_size(self.size)
        self.do_scroll_x = self.content.width > self.width + 1
        self.do_scroll_y = self.content.height > self.height + 1

    def set_zoom(self, value):
        self.zoom = clamp_zoom(value)
        self.content.set_zoom(self.zoom)
        self.do_scroll_x = self.content.width > self.width + 1
        self.do_scroll_y = self.content.height > self.height + 1
        return self.zoom

    @staticmethod
    def _distance(first, second):
        return math.hypot(first[0] - second[0], first[1] - second[1])

    def on_touch_down(self, touch):
        if self.allow_pinch:
            self._pinch_touches[touch.uid] = tuple(touch.pos)
            if len(self._pinch_touches) == 2:
                first, second = self._pinch_touches.values()
                self._pinch_start_distance = self._distance(first, second)
                self._pinch_start_zoom = self.zoom
                self._pinch_changed = False
        return super().on_touch_down(touch)

    def on_touch_move(self, touch):
        if self.allow_pinch and touch.uid in self._pinch_touches:
            self._pinch_touches[touch.uid] = tuple(touch.pos)
            if len(self._pinch_touches) == 2 and self._pinch_start_distance > 0:
                first, second = self._pinch_touches.values()
                distance = self._distance(first, second)
                scale = self._pinch_start_zoom * (
                    distance / self._pinch_start_distance
                )
                scale = max(MIN_ZOOM, min(MAX_ZOOM, scale))
                if abs(scale - self.zoom) >= 0.01:
                    self._pinch_changed = True
                    if self.on_zoom is not None:
                        self.on_zoom(scale, False)
        return super().on_touch_move(touch)

    def on_touch_up(self, touch):
        result = super().on_touch_up(touch)
        if self.allow_pinch:
            self._pinch_touches.pop(touch.uid, None)
            if len(self._pinch_touches) < 2:
                if self._pinch_changed and self.on_zoom is not None:
                    self.on_zoom(self.zoom, True)
                self._pinch_changed = False
                self._pinch_start_distance = 0.0
        return result


class ZoomDialog(MDDialog):
    """Dialog whose content, icons, and touch targets share app zoom."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.zoom = DEFAULT_ZOOM
        self._base_width = self.width
        with self.canvas.before:
            PushMatrix()
            self._to_center = Translate()
            self._scale = Scale()
            self._from_center = Translate()
        with self.canvas.after:
            PopMatrix()
        self.bind(pos=self._sync_transform, size=self._sync_transform)
        self.set_zoom_scale(self._app_zoom())

    @staticmethod
    def _app_zoom():
        from kivy.app import App
        app = App.get_running_app()
        return getattr(app, "zoom_scale", DEFAULT_ZOOM)

    def set_zoom_scale(self, value):
        self.zoom = clamp_zoom(value)
        self._fit_width()
        self._sync_transform()

    def update_width(self, *args):
        super().update_width(*args)
        self._base_width = self.width
        self._fit_width()

    def _fit_width(self):
        if self._base_width <= 0:
            return
        zoom = getattr(self, "zoom", DEFAULT_ZOOM)
        max_width = max(dp(80), (Window.width - dp(32)) / zoom)
        self.width = min(self._base_width, max_width)

    def _sync_transform(self, *_args):
        center_x, center_y = self.center
        self._to_center.x = center_x
        self._to_center.y = center_y
        self._scale.x = self.zoom
        self._scale.y = self.zoom
        self._scale.z = 1.0
        self._from_center.x = -center_x
        self._from_center.y = -center_y

    def _dispatch_scaled_touch(self, method_name, touch):
        if self.zoom == 1.0:
            return getattr(super(), method_name)(touch)
        touch.push()
        try:
            touch.apply_transform_2d(
                lambda x, y: unscale_point(
                    (x, y), self.center, self.zoom
                )
            )
            return getattr(super(), method_name)(touch)
        finally:
            touch.pop()

    def on_touch_down(self, touch):
        return self._dispatch_scaled_touch("on_touch_down", touch)

    def on_touch_move(self, touch):
        return self._dispatch_scaled_touch("on_touch_move", touch)

    def on_touch_up(self, touch):
        return self._dispatch_scaled_touch("on_touch_up", touch)
