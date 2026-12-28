"""The recording indicator: shows the recording, drawn in the chosen style,
at a fixed place on the screen or near the window being dictated into, while
it records (held, toggled or hands-free), and the local AI working on a
request (ai_working) once the recording is over.
"""

import gi
gi.require_version('Gtk', '3.0')
try:
    # Try to use Cairo from GObject Introspection (needed for AppImage)
    gi.require_foreign('cairo')
except (ValueError, ImportError):
    pass  # Already available or not needed

from gi.repository import Gtk, GLib
import cairo
import math
import os
import threading
import time

from tuxtalk.desktop import (
    detect as desktop_detect,
    extension_helper,
    gnome_extensions,
    x11_desktop,
)
from tuxtalk.ui import style as ui_style
from tuxtalk.indicator import styles as indicator_styles
from tuxtalk.desktop.window_geometry import main_monitor_rect, monitor_rect_at
from tuxtalk.indicator.styles import LevelGain
from tuxtalk.logger import setup_logger

logger = setup_logger(__name__)


# Unscaled window size. show_at_position() positions the window as
# BASE_WIDTH * scale, so the window itself must be created at that size or
# right- and bottom-anchored positions land off by the difference.
BASE_WIDTH = 200
BASE_HEIGHT = 180

SIZE_SCALES = {"small": 0.6, "medium": 1.0, "large": 1.4}

# How long the AI working look takes to fade in.
WORKING_FADE_S = 0.25


def _scale_for_size(size):
    """Scale factor for a configured size name, defaulting to medium."""
    return SIZE_SCALES.get(str(size).lower(), 1.0)


# The first TuxTalk extension that draws the indicator in GNOME Shell.
SHELL_INDICATOR_VERSION = 32


def positioning_available():
    """Whether the indicator can honour indicator_position, which decides
    whether Preferences offers it. Its own window is placed with
    gtk_window_move(), honoured by XWayland and ignored on native Wayland;
    the dictation service gets XWayland whenever an X display exists, KDE
    Plasma Wayland included. Without one, only GNOME with the extension
    running, at SHELL_INDICATOR_VERSION or newer, places it (shell_indicator)."""
    if os.environ.get("DISPLAY"):
        return True
    if not desktop_detect.is_gnome():
        return False
    info = gnome_extensions.extension_info(extension_helper.EXTENSION_UUID) or {}
    return (gnome_extensions.is_running(info)
            and info.get("version", 0) >= SHELL_INDICATOR_VERSION)


# The top gap clears the title bar. The 20% bottom gap clears a message box
# or status bar and keeps the indicator off the screen's lower edge. Short
# windows still need at least 40 px.
FOLLOW_MARGIN = 40
FOLLOW_BOTTOM_SHARE = 0.2
FOLLOW_TOP = 50         # below the top edge
FOLLOW_SIDE = 20        # in from the left and right edges


def follow_position(window, width, height, monitor, position="bottom-center"):
    """Top-left corner for a *width* x *height* indicator at *position* (the
    Sound tab's choice: "bottom-center", "top-left", "center"...) within
    *window*, kept on *monitor* (window_geometry.Rect values). The Sound
    tab's offset is for the whole screen, so it doesn't apply here."""
    position = (position or "").lower()
    if "left" in position:
        x = window.x + FOLLOW_SIDE
    elif "right" in position:
        x = window.x + window.w - width - FOLLOW_SIDE
    else:
        x = window.x + (window.w - width) // 2
    if position.startswith("top"):
        y = window.y + FOLLOW_TOP
    elif position.startswith("bottom"):
        y = window.y + window.h - height - max(FOLLOW_MARGIN, int(window.h * FOLLOW_BOTTOM_SHARE))
    else:
        y = window.y + (window.h - height) // 2
    x = max(monitor.x, min(x, monitor.x + monitor.w - width))
    y = max(monitor.y, min(y, monitor.y + monitor.h - height))
    return x, y


# How far the fixed positions (top-left, bottom-center...) keep from the
# monitor's edges.
EDGE_MARGIN = 20


def fixed_position(position, width, height, monitor, offset_x=0, offset_y=0):
    """Top-left corner for a *width* x *height* indicator at *position*
    ("center", "top-left", "bottom-center", "right-center"...) on *monitor*
    (a window_geometry.Rect), moved by the Sound tab's offset and kept on that
    monitor. Unknown names mean the centre."""
    position = (position or "").lower()
    if "left" in position:
        x = EDGE_MARGIN
    elif "right" in position:
        x = monitor.w - width - EDGE_MARGIN
    else:
        x = (monitor.w - width) // 2
    if position.startswith("top"):
        y = EDGE_MARGIN
    elif position.startswith("bottom"):
        y = monitor.h - height - EDGE_MARGIN
    else:
        y = (monitor.h - height) // 2
    x = monitor.x + x + offset_x
    y = monitor.y + y + offset_y
    x = max(monitor.x, min(x, monitor.x + monitor.w - width))
    y = max(monitor.y, min(y, monitor.y + monitor.h - height))
    return x, y


def settings_in(cfg) -> dict:
    """The indicator's settings in *cfg* (config.Settings), as
    RecordingIndicator and its apply_settings take them."""
    return {"position": cfg.indicator_position, "size": cfg.indicator_size,
            "offset_x": cfg.indicator_offset_x, "offset_y": cfg.indicator_offset_y,
            "style": cfg.indicator_style, "color_mode": cfg.indicator_color_mode,
            "custom_color": cfg.indicator_color, "sensitivity": cfg.indicator_sensitivity,
            "follow_window": cfg.indicator_follows_window}


class RecordingIndicator(Gtk.Window):
    """Floating recording indicator window with configurable position"""

    def __init__(self, position="center", offset_x=0, offset_y=0, size="medium",
                 style="orb", color_mode="custom", custom_color="#4db3ff",
                 sensitivity=1.0, follow_window=False):
        """Build the indicator window, not shown yet: transparent, above
        everything and never taking the focus, drawn in *style* at *size*,
        placed at *position* plus the offsets, or near the window being
        dictated into with *follow_window*."""
        # A popup (override-redirect) window: no window manager manages it,
        # so it never takes the focus. A managed one did: COSMIC focused it,
        # and the app being dictated into lost the keyboard for the whole
        # recording; and with the desktop shown, KWin took its appearing as
        # the end of "show desktop", so "show desktop" said again hid the
        # windows once more. Cinnamon ends it for a popup too, so there it
        # isn't shown at all then (show_at_position). The floating labels in
        # screen_message are popups for the same reason.
        super().__init__(title="TuxTalk Recording", type=Gtk.WindowType.POPUP)
        # Shown in the window being dictated into, at the chosen position,
        # instead of on the main monitor (_follow_target).
        self.follow_window = follow_window

        # Style + appearance. The orb keeps its own draw path; the other styles
        # are drawn by indicator_styles from the data fed below. color_mode
        # (system/custom) governs every style, including the orb.
        self.style = style
        self.color_mode = color_mode
        self.custom_color = custom_color
        self.sensitivity = sensitivity
        self.waveform = None   # rolling recent samples for waveform/radial
        self._wave_history = []          # accumulated rolling window (see set_waveform)
        self._wave_history_max = 1024    # ~23 ms at 44.1 kHz; spans the display
        self.spectrum = None   # band magnitudes for bars
        # The audio thread publishes the sound above; the hide clears it on
        # GTK's thread. Once hidden, a block still arriving is dropped
        # (_ended), or the next recording would start with this one's wave;
        # so is one from an earlier recording (_generation, which each start
        # counts up) that its audio thread hands over late.
        self._sound_lock = threading.Lock()
        self._ended = False
        self._generation = 0
        self._radial_gain = LevelGain()   # learns this mic's range for the radial
        # And for the orb, from its levels: public, since a GNOME Shell
        # indicator falling back to this window hands over what it learned.
        self.orb_gain = LevelGain()
        # ((color_mode, custom_color, style), rgb, orb palette), worked out once
        # rather than on every frame; cleared at each show so a theme
        # accent change is picked up by the next dictation.
        self._color_cache = None

        self.position = position.lower()
        self.offset_x = offset_x
        self.offset_y = offset_y

        self.scale = _scale_for_size(size)

        # Unmanaged, it is in no taskbar and needs no hints for a window
        # manager; click_through gives it a tooltip's type, which also has
        # the compositor draw it with no window shadow or animation.
        self.set_can_focus(False)
        # Room for the orb, its satellites at full extension and the timer
        self.set_default_size(int(BASE_WIDTH * self.scale), int(BASE_HEIGHT * self.scale))

        # Try to allow positioning (may not work on all compositors)
        self.set_position(Gtk.WindowPosition.NONE)

        ui_style.click_through(self)

        self.start_time = time.monotonic()
        self.pulse_phase = 0.0  # For pulsing animation
        self.base_size = int(indicator_styles.ORB_RADIUS * self.scale)
        self.particle_pulse_phase = 0.0  # For individual particle pulsing
        self.is_recording = False
        self.audio_level = 0.0  # Real-time audio level (0-1)
        # On GTK's thread: shown for a recording, from its show to its hide,
        # and the AI working (show_working to hide_working). The recording
        # has the window while both are; the AI working look follows it.
        self._recording_shown = False
        self.working = False
        self._working_since = 0.0

        self.drawing_area = Gtk.DrawingArea()
        self.drawing_area.connect('draw', self.on_draw)
        self.add(self.drawing_area)

        # Animation timer (60 FPS)
        self.animation_timeout_id = None

        # Stop the animation timer if the window is ever destroyed directly
        # (not via hide_indicator) — otherwise the 60fps callback keeps firing
        # queue_draw() on a destroyed widget, spamming GLib-GObject-CRITICALs.
        self.connect('destroy', self._on_destroy)

    def _on_destroy(self, _widget):
        if self.animation_timeout_id is not None:
            GLib.source_remove(self.animation_timeout_id)
            self.animation_timeout_id = None

    def show_at_position(self):
        """Show the indicator at the configured position. Safe from any
        thread: the work is queued on GTK's."""
        def _do_show():
            if self._place_and_show():
                self._recording_shown = True
                self.start_time = time.monotonic()
            return False  # Don't repeat

        # Asked on the caller's thread (the recording's), so an X server
        # slow to answer never holds up GTK's.
        if x11_desktop.popup_ends_show_desktop():
            logger.info("Recording indicator not shown: it would end show desktop")
            return
        GLib.idle_add(_do_show)

    def _place_and_show(self) -> bool:
        """Place the window, show it without taking the focus and start the
        animation, on GTK's thread; False, logged, if it couldn't be shown."""
        try:
            # Window dimensions — same expression used to size the window,
            # so the maths and the real window cannot disagree.
            window_width = int(BASE_WIDTH * self.scale)
            window_height = int(BASE_HEIGHT * self.scale)

            follow = self._follow_target(window_width, window_height)
            if follow:
                # In the window being dictated into, at the chosen
                # position; the screen offsets don't apply there.
                window_x, window_y = follow
            else:
                window_x, window_y = fixed_position(
                    self.position, window_width, window_height,
                    main_monitor_rect(), self.offset_x, self.offset_y)

            # Moved before it's shown: no window manager places a popup,
            # so it appears exactly there. Shown first, it appeared in
            # the screen's top-left corner and jumped a frame later.
            self.move(window_x, window_y)
            self.show_all()
            # Again once shown, which costs nothing when it's already
            # there: with the computer busy, a popup made again for a new
            # size (_apply_settings) was mapped at 0,0 and never moved.
            self.move(window_x, window_y)
        except Exception:
            logger.exception("Error showing indicator")
            return False

        self._color_cache = None
        if self.animation_timeout_id is None:
            self.animation_timeout_id = GLib.timeout_add(16, self.update_animation)
        return True

    def show_working(self):
        """Show the local AI working on a request: now, or once the
        recording showing ends. Safe from any thread."""
        if x11_desktop.popup_ends_show_desktop():
            return
        GLib.idle_add(self._do_show_working)

    def _do_show_working(self):
        if not self.working:
            self.working = True
            self._working_since = time.monotonic()
            if not self._recording_shown:
                self._place_and_show()
        return False

    def hide_working(self):
        """The AI answered: take its look down, leaving a recording showing."""
        GLib.idle_add(self._do_hide_working)

    def _do_hide_working(self):
        self.working = False
        if not self._recording_shown:
            self._hide_window()
        return False

    def _hide_window(self):
        """Hide the window and stop its animation, on GTK's thread."""
        self.hide()
        if self.animation_timeout_id is not None:
            GLib.source_remove(self.animation_timeout_id)
            self.animation_timeout_id = None

    def _follow_target(self, width, height):
        """Where to show when following the active window, or None to use the
        configured position (following is off, or nothing said where the
        window is)."""
        if not self.follow_window:
            return None
        from tuxtalk.desktop import window_geometry
        rect = window_geometry.active_window_rect()
        if not rect:
            return None
        monitor = monitor_rect_at(rect.x + rect.w // 2, rect.y + rect.h // 2)
        return follow_position(rect, width, height, monitor, self.position)

    def hide_indicator(self):
        """The recording ended: hide the indicator, or show the AI working
        if it is."""
        with self._sound_lock:
            self._ended = True

        def _do_hide():
            """Hide the window, or turn it to the AI working while that goes
            on, and clear the recording's sound, on GTK's thread."""
            self._recording_shown = False
            if self.working:
                self._working_since = time.monotonic()
            else:
                self._hide_window()
            # The app calls only hide_indicator(), so clear the recording state
            # and buffers here, or the last dictation's sound could flash up
            # when the next one begins.
            self.stop_recording()
            # One line per dictation of what this mic delivered, for tuning
            # the radial.
            if self.style == "radial":
                line = self._radial_gain.summary()
                if line:
                    logger.info(line)
            return False

        GLib.idle_add(_do_hide)

    def start_recording(self) -> int:
        """Start recording mode; returns this recording's generation, for
        its audio to hand set_waveform and set_spectrum.

        Queued on the GTK loop like show and hide: set straight away from the
        recording thread, a hide still pending from the previous dictation
        would run after it and clear it again."""
        def _do_start():
            self.is_recording = True
            self.start_time = time.monotonic()
            return False

        with self._sound_lock:
            self._ended = False
            self._generation += 1
            generation = self._generation
        GLib.idle_add(_do_start)
        return generation

    def _stale(self, generation) -> bool:
        """Whether a block of sound is too late to show: the indicator is
        hidden, or it is from an earlier recording than *generation* says
        (None: from whatever recording is under way). Under _sound_lock."""
        return self._ended or generation not in (None, self._generation)

    def stop_recording(self):
        """Stop recording mode"""
        self.is_recording = False
        # Clear the reactive buffers so nothing lingers on screen after the key
        # is released — draw_waveform/draw_bars early-out on empty data, where
        # a bright dash of the last block would otherwise stay for seconds.
        with self._sound_lock:
            self.audio_level = 0.0
            self._wave_history = []
            self.waveform = None
            self.spectrum = None

    def apply_settings(self, position, size, offset_x, offset_y,
                       style=None, color_mode=None, custom_color=None,
                       sensitivity=None, follow_window=None):
        """Adopt new appearance settings without rebuilding the indicator.

        show_at_position() reads position, scale and the offsets at show time,
        so updating them is enough: the change takes effect the next time the
        indicator is shown. A visible indicator is never moved: the orb
        should not jump mid-dictation. Keyword arguments left as None keep
        their current value.

        Called from the service's config watcher on the input thread, so
        Preferences can change these without a service restart. The change
        is made on GTK's thread, all of it at once: a frame drawn there
        between a new scale and the old orb size or window would mix them.
        """
        GLib.idle_add(lambda: self._apply_settings(
            position, size, offset_x, offset_y, style, color_mode, custom_color,
            sensitivity, follow_window))

    def _apply_settings(self, position, size, offset_x, offset_y, style, color_mode,
                        custom_color, sensitivity, follow_window):
        """apply_settings' change, on GTK's thread."""
        self.position = str(position).lower()
        self.offset_x = offset_x
        self.offset_y = offset_y
        if follow_window is not None:
            self.follow_window = follow_window
        new_scale = _scale_for_size(size)
        if new_scale != self.scale:
            # A late X configure event can restore the hidden popup's old position on the next map.
            if not self.get_visible():
                self.unrealize()
            self.scale = new_scale
            self.base_size = int(indicator_styles.ORB_RADIUS * new_scale)  # with its window
            # The window must match the size the positioning maths assumes.
            width, height = int(BASE_WIDTH * new_scale), int(BASE_HEIGHT * new_scale)
            self.set_default_size(width, height)
            self.resize(width, height)
        if style is not None:
            self.style = style
        if color_mode is not None:
            self.color_mode = color_mode
        if custom_color is not None:
            self.custom_color = custom_color
        if sensitivity is not None:
            self.sensitivity = sensitivity
        return False

    @property
    def _orb_level(self):
        """The audio level as the orb shows it (indicator_styles.orb_level)."""
        return indicator_styles.orb_level(self.orb_gain, self.audio_level, self.sensitivity)

    def set_audio_level(self, level: float, generation=None):
        """The audio level (0.0 - 1.0) the orb and its satellites show, which
        the orb's gain learns this mic's range from; *generation* as
        set_waveform's."""
        with self._sound_lock:
            if self._stale(generation):
                return
            self.audio_level = max(0.0, min(1.0, level))
            self.orb_gain.follow(self.audio_level, time.monotonic())

    def set_waveform(self, samples, generation=None):
        """Append the latest audio block to a rolling window and expose that as
        the waveform, so the display is independent of the driver's block size.
        *generation*: the recording's, as start_recording gave it.

        The Flatpak's bundled PortAudio delivers uniform 384-frame blocks
        ~115x/sec and the system PortAudio smaller, varied blocks ~193x/sec, so
        drawing only the latest block would look different on each."""
        with self._sound_lock:
            if self._stale(generation):
                return
            if self.style == "radial":
                self._radial_gain.update(samples, time.monotonic())
            self._wave_history.extend(samples)
            excess = len(self._wave_history) - self._wave_history_max
            if excess > 0:
                del self._wave_history[:excess]
            self.waveform = self._wave_history

    def set_spectrum(self, bands, generation=None):
        """Latest band magnitudes (0..1), for the bars style; *generation*
        as set_waveform's."""
        with self._sound_lock:
            if not self._stale(generation):
                self.spectrum = bands

    def _resolved_colors(self):
        """(rgb, orb palette) for the current color settings, cached: the
        accent lookup builds a widget, and this runs on every frame."""
        key = (self.color_mode, self.custom_color, self.style)
        cache = self._color_cache
        if cache is None or cache[0] != key:
            accent = ui_style.desktop_accent_rgb() if self.color_mode == "system" else None
            rgb = indicator_styles.resolve_color(self.color_mode, self.custom_color, accent)
            cache = (key, rgb, indicator_styles.orb_palette_for(self.style, rgb))
            self._color_cache = cache
        return cache[1], cache[2]

    def _resolved_color(self):
        return self._resolved_colors()[0]

    def update_animation(self):
        """Update animation state"""
        if self.is_recording:
            # When recording: orb is frozen, satellites move with audio
            pass  # audio_level is updated externally
        else:
            # At rest mode: orb pulsates, particles stay stationary
            self.pulse_phase = (self.pulse_phase + 0.05) % (2 * math.pi)
            self.particle_pulse_phase = (self.particle_pulse_phase + 0.03) % (2 * math.pi)

        self.drawing_area.queue_draw()
        return True

    def on_draw(self, widget, cr):
        """Draw the indicator"""
        width = widget.get_allocated_width()
        height = widget.get_allocated_height()

        cr.set_source_rgba(0, 0, 0, 0)
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)

        if self.working and not self._recording_shown:
            since = time.monotonic() - self._working_since
            if not ui_style.animations_on():
                since = indicator_styles.WORKING_STILL_S    # reduced motion: shown still
            cr.push_group()
            indicator_styles.draw_working(cr, width, height, self.style,
                                          self._resolved_color(), since, self.scale)
            cr.pop_group_to_source()
            cr.paint_with_alpha(min(1.0, since / WORKING_FADE_S))
            return

        # Non-orb styles are drawn by indicator_styles from the fed data. The
        # orb keeps its own draw path below.
        if self.style not in indicator_styles.ORB_STYLES:
            st = indicator_styles
            color = self._resolved_color()
            # Copies taken together: the audio thread extends and trims the
            # live list while this draws, and a level from one block beside
            # the samples of another would jitter.
            with self._sound_lock:
                wave = list(self.waveform) if self.waveform is not None else []
                spectrum = list(self.spectrum) if self.spectrum is not None else []
                level = self.audio_level
            if self.style == "waveform":
                st.draw_waveform(cr, width, height, wave, level, color, self.sensitivity)
            elif self.style == "bars":
                st.draw_bars(cr, width, height, spectrum, color, self.sensitivity)
            elif self.style == "radial":
                st.draw_radial(cr, width, height, wave, level, color, self.sensitivity,
                               gain=self._radial_gain)
            return

        # Calculate orb position (center-left area)
        orb_x = width * 0.3
        orb_y = height * 0.5

        # Red edged while it records.
        indicator_styles.draw_pill(cr, orb_x, orb_y, self.scale,
                                   (1.0, 0.2, 0.2, 0.9) if self.is_recording else None)

        frame = indicator_styles.OrbFrame(
            self.base_size, self.scale, self._orb_level if self.is_recording else 0.0,
            self.is_recording, self.pulse_phase, self.particle_pulse_phase)
        indicator_styles.draw_orb(cr, self.style, orb_x, orb_y, self._resolved_colors()[1],
                                  frame)

        # Draw timer aligned with orb center (scaled position)
        self.draw_timer(cr, orb_x + 32 * self.scale, orb_y, self.elapsed_s())

    def elapsed_s(self) -> int:
        """Whole seconds since the recording started, on a clock that the
        computer's clock being set (an internet time update) doesn't move."""
        return int(time.monotonic() - self.start_time)

    def draw_timer(self, cr, x, y, seconds):
        """Draw the timer text centered vertically with orb"""
        minutes = seconds // 60
        secs = seconds % 60
        time_text = f"{minutes}:{secs:02d}"

        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(22 * self.scale)

        # Get text extents for vertical centering
        extents = cr.text_extents(time_text)
        text_height = extents.height
        text_y = y + text_height / 2

        # Draw shadow for readability (scaled offset)
        cr.set_source_rgba(0, 0, 0, 0.5)
        cr.move_to(x + 2 * self.scale, text_y + 2 * self.scale)
        cr.show_text(time_text)

        cr.set_source_rgb(0.9, 0.9, 0.9)
        cr.move_to(x, text_y)
        cr.show_text(time_text)
