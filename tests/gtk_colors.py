"""The colours GTK draws a window's parts in, read from the pixels: a colour
asked of a style by name (get_property) comes back as memory already freed
with the PyGObject of Ubuntu 22.04."""
import cairo
import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, Gtk  # noqa: E402

_WIDTH, _HEIGHT, _AROUND = 60, 30, 4


def drawn(style, state, x, y):
    """The colour at *x*, *y* of a box 60 by 30 pixels drawn in *style* and
    *state*; -1 is just beside it."""
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, _WIDTH + 2 * _AROUND, _HEIGHT + 2 * _AROUND)
    context = cairo.Context(surface)
    # A style made for a CSS node, not a widget's, has the state already, and
    # save() would empty it.
    changed = style.get_state() != state
    if changed:
        style.save()
        style.set_state(state)
    for render in (Gtk.render_background, Gtk.render_frame):
        render(style, context, _AROUND, _AROUND, _WIDTH, _HEIGHT)
    if changed:
        style.restore()
    surface.flush()
    at = (_AROUND + y) * surface.get_stride() + 4 * (_AROUND + x)
    blue, green, red, alpha = bytes(surface.get_data())[at:at + 4]
    # Cairo keeps a colour multiplied by its alpha.
    return Gdk.RGBA(*(part / (alpha or 1) for part in (red, green, blue)), alpha / 255)


def background(style, state=Gtk.StateFlags.NORMAL):
    return drawn(style, state, _WIDTH // 2, _HEIGHT // 2)


def shown_on(widget):
    """The background *widget*'s text is drawn on: its own, or the nearest
    widget's around it that has one."""
    while widget is not None:
        color = background(widget.get_style_context())
        if color.alpha > 0.5:
            return color
        widget = widget.get_parent()
    raise AssertionError("nothing under it has a background")


def contrast(one, other):
    """WCAG's contrast ratio of two Gdk.RGBAs."""
    def luminance(color):
        linear = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
                  for c in (color.red, color.green, color.blue)]
        return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]
    light, dark = sorted((luminance(one), luminance(other)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


def font(widget):
    """The size and weight *widget*'s words are drawn in."""
    shown = widget.get_pango_context().get_font_description()
    return shown.get_size(), shown.get_weight()
