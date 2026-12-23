/* shellIndicator.js
 *
 * TuxTalk's recording indicator, drawn inside GNOME Shell.
 *
 * The app's own indicator is an X11 window, because only XWayland lets an
 * app place a window. Mutter scales that window from XWayland's resolution,
 * which blurs it on a fractionally scaled monitor. Drawn here it renders at
 * the monitor's own scale, and the Shell knows the focused window, so it
 * follows the focused window when requested. Fixed positions use the primary
 * monitor, matching the X11 indicator and live text.
 * The dictation service drives it over D-Bus (indicator/shell_indicator.py); the
 * drawing mirrors indicator/recording_indicator.py and indicator/styles.py. Shown with
 * the style "working", it draws the local AI working instead: the look for
 * the chosen style ("look"), in the color it was sent.
 */

import Cairo from 'cairo';
import GLib from 'gi://GLib';
import Gio from 'gi://Gio';
import St from 'gi://St';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';

const OBJECT_PATH = '/io/github/ronb1964/TuxTalk/Indicator';

const IndicatorIface = `
<node>
  <interface name="io.github.ronb1964.TuxTalk.Indicator">
    <method name="Show">
      <arg type="a{sv}" direction="in" name="settings"/>
    </method>
    <method name="SetRecording">
      <arg type="b" direction="in" name="recording"/>
    </method>
    <method name="Update">
      <arg type="d" direction="in" name="level"/>
      <arg type="ad" direction="in" name="values"/>
    </method>
    <method name="Hide"/>
    <signal name="GeometryChanged">
      <arg type="(iiii)" name="bounds"/>
      <arg type="(iiii)" name="primary"/>
    </signal>
  </interface>
</node>`;

const BASE_WIDTH = 200;
const BASE_HEIGHT = 180;
const EDGE_MARGIN = 20;
const FOLLOW_MARGIN = 40;
// Above the bottom edge, as a share of the window's height: clears a message
// box or status bar and keeps the indicator off the screen's lower edge.
const FOLLOW_BOTTOM_SHARE = 0.2;
const FOLLOW_TOP = 50;
const FOLLOW_SIDE = 20;
const UPDATE_TIMEOUT_US = 3_000_000;
const MAX_VALUES = 256;

const CYAN = [0.30, 0.70, 1.0];
const BACKING_CORE = 0.50;
const RADIAL_MAX_R = 0.42;
const RADIAL_BASE = 0.42;
const LOOKS = ['orb', 'waveform', 'bars', 'radial'];
const ORB_RADIUS = 15;      // indicator_styles.ORB_RADIUS
// The AI working (indicator_styles): its fade in, the radial arc's turn, the
// orbs' dots going round, each of the three dots' turn, and the waveform or
// bars becoming the dots, in seconds.
const WORKING_FADE_S = 0.25;
const ARC_PERIOD_S = 2.0;
const WHEEL_PERIOD_S = 1.15;
const DOTS_PERIOD_S = 1.1;
const MORPH_S = 0.3;
const WORKING_STILL_S = 0.5;    // indicator_styles.WORKING_STILL_S

function clamp(value, low, high) {
    return Math.max(low, Math.min(value, high));
}

function horizontal(position, left, right, centre) {
    if (position.includes('left'))
        return left;
    if (position.includes('right'))
        return right;
    return centre;
}

function vertical(position, top, bottom, centre) {
    if (position.startsWith('top'))
        return top;
    if (position.startsWith('bottom'))
        return bottom;
    return centre;
}

// The part of the window on its monitor, so a window partly off the screen, or
// bigger than it, gets the indicator over what can be seen. Ubuntu's desktop
// icons layer is one: it keeps the screen's unscaled size under fractional
// scaling. A window wholly off the monitor stays as it is.
function shownPart(win, monitor) {
    const left = Math.max(win.x, monitor.x);
    const top = Math.max(win.y, monitor.y);
    const right = Math.min(win.x + win.width, monitor.x + monitor.width);
    const bottom = Math.min(win.y + win.height, monitor.y + monitor.height);
    if (right <= left || bottom <= top)
        return win;
    return {x: left, y: top, width: right - left, height: bottom - top};
}

function followPosition(frame, width, height, monitor, position) {
    const win = shownPart(frame, monitor);
    const x = horizontal(position, win.x + FOLLOW_SIDE, win.x + win.width - width - FOLLOW_SIDE,
        win.x + (win.width - width) / 2);
    const bottomGap = Math.max(FOLLOW_MARGIN, win.height * FOLLOW_BOTTOM_SHARE);
    const y = vertical(position, win.y + FOLLOW_TOP, win.y + win.height - height - bottomGap,
        win.y + (win.height - height) / 2);
    return [
        clamp(x, monitor.x, monitor.x + monitor.width - width),
        clamp(y, monitor.y, monitor.y + monitor.height - height),
    ];
}

function fixedPosition(position, width, height, monitor, offsetX, offsetY) {
    const x = monitor.x + offsetX + horizontal(position, EDGE_MARGIN,
        monitor.width - width - EDGE_MARGIN, (monitor.width - width) / 2);
    const y = monitor.y + offsetY + vertical(position, EDGE_MARGIN,
        monitor.height - height - EDGE_MARGIN, (monitor.height - height) / 2);
    return [
        clamp(x, monitor.x, monitor.x + monitor.width - width),
        clamp(y, monitor.y, monitor.y + monitor.height - height),
    ];
}

function mix(a, b, t) {
    return a.map((v, i) => v + (b[i] - v) * t);
}

// The classic cyan crisp orb's own colors (indicator_styles.CLASSIC_CRISP_ORB).
const CLASSIC_CRISP_ORB = {
    outer: CYAN, inner: [0.5, 0.9, 1.0], near: [0.7, 0.95, 1.0], far: [0.4, 0.6, 1.0],
};

// indicator_styles.orb_palette_for: the glowing orb keeps its hand-tuned
// gradient for the classic cyan (null), the crisp one its classic colors.
function orbPalette(rgb, crisp) {
    const cyan = rgb.every((v, i) => Math.abs(v - CYAN[i]) <= 0.03);
    const white = [1, 1, 1];
    if (crisp)
        return cyan ? CLASSIC_CRISP_ORB
            : {outer: rgb, inner: mix(rgb, white, 0.55), near: mix(rgb, white, 0.5), far: rgb};
    if (cyan)
        return null;
    const edge = mix(rgb, [0, 0, 0], 0.15);
    return {
        glow: rgb,
        core: [[0.0, white, 1.0], [0.4, mix(rgb, white, 0.55), 0.9], [0.7, rgb, 0.6],
            [0.9, edge, 0.3], [1.0, edge, 0.0]],
        near: mix(rgb, white, 0.5),
        far: rgb,
    };
}

function foreground(rgb, intensity, alpha = null) {
    const t = 0.35 * intensity;
    const [r, g, b] = rgb.map(v => v + (1 - v) * t);
    return [r, g, b, alpha ?? 0.82 + 0.18 * intensity];
}

function backingAlpha(r) {
    const plateau = 0.42;
    if (r <= plateau)
        return BACKING_CORE;
    return BACKING_CORE * (0.5 + 0.5 * Math.cos(Math.PI * (r - plateau) / (1 - plateau)));
}

function drawBacking(cr, cx, cy, rx, ry) {
    cr.save();
    cr.translate(cx, cy);
    cr.scale(rx, ry);
    const gradient = new Cairo.RadialGradient(0, 0, 0, 0, 0, 1);
    const stops = 96;
    for (let k = 0; k <= stops; k++)
        gradient.addColorStopRGBA(k / stops, 0.05, 0.06, 0.09, backingAlpha(k / stops));
    cr.setSource(gradient);
    cr.arc(0, 0, 1, 0, 2 * Math.PI);
    cr.fill();
    cr.restore();
}

// indicator_styles._ease.
function ease(x) {
    return 0.5 - 0.5 * Math.cos(Math.PI * clamp(x, 0, 1));
}

// indicator_styles._bar_layout: left edge, bar width, gap and baseline.
function barLayout(w, h, n) {
    const iw = w * 0.52;
    // At most 4 pixels, and a share of the width below Medium's, so 20
    // bands keep a positive width at Small.
    const gap = Math.min(4, w * 0.02);
    return [(w - iw) / 2, (iw - gap * (n - 1)) / n, gap, h / 2 + h * 0.40 / 2];
}

// indicator_styles._draw_glow_core.
function glowCore(cr, x, y, size, palette) {
    const core = new Cairo.RadialGradient(x, y, 0, x, y, size * 1.3);
    const stops = palette ? palette.core : [[0, [1, 1, 1], 1], [0.4, [0.5, 0.9, 1], 0.9],
        [0.7, [0.2, 0.6, 0.9], 0.6], [0.9, [0.2, 0.5, 0.8], 0.3], [1, [0.2, 0.5, 0.8], 0]];
    for (const [stop, color, alpha] of stops)
        core.addColorStopRGBA(stop, ...color, alpha);
    cr.setSource(core);
    cr.arc(x, y, size * 1.3, 0, 2 * Math.PI);
    cr.fill();
}

// indicator_styles._draw_crisp_core.
function crispCore(cr, x, y, size, palette) {
    cr.setSourceRGBA(...palette.outer, 1);
    cr.arc(x, y, size * 0.85, 0, 2 * Math.PI);
    cr.fill();
    cr.setSourceRGBA(...palette.inner, 1);
    cr.arc(x, y, size * 0.45, 0, 2 * Math.PI);
    cr.fill();
}

// indicator_styles._spinner_arc: a faint ring with a bright arc chasing
// round it clockwise from the top, its tail thinning as it fades.
function spinnerArc(cr, cx, cy, radius, width, rgb, t) {
    cr.setSourceRGBA(...rgb, 0.22);
    cr.setLineWidth(width);
    cr.arc(cx, cy, radius, 0, 2 * Math.PI);
    cr.stroke();
    const head = t / ARC_PERIOD_S * 2 * Math.PI - Math.PI / 2;
    const steps = 48;
    const tail = 2.0;
    cr.setLineCap(Cairo.LineCap.ROUND);
    for (let k = 0; k < steps; k++) {
        const fade = (1 - k / steps) ** 1.7;
        const [r, g, b] = foreground(rgb, fade);
        cr.setSourceRGBA(r, g, b, fade);
        cr.setLineWidth(width * (1.7 - 0.7 * k / steps));
        cr.arc(cx, cy, radius, head - tail * (k + 1) / steps, head - tail * k / steps);
        cr.stroke();
    }
    cr.setLineCap(Cairo.LineCap.BUTT);
}

// indicator_styles._typing_dots.
function typingDots(cr, x, y, radius, rgb, t, appear = 1) {
    for (let k = 0; k < 3; k++) {
        const phase = (((t / DOTS_PERIOD_S - k * 0.18) % 1) + 1) % 1;
        const lift = phase < 0.5 ? Math.sin(phase * 2 * Math.PI) : 0;
        const [r, g, b] = foreground(rgb, lift);
        cr.setSourceRGBA(r, g, b, (0.45 + 0.55 * lift) * appear);
        cr.arc(x + (k - 1) * radius * 3.6, y - radius * 1.3 * lift,
            radius * (0.6 + 0.4 * appear), 0, 2 * Math.PI);
        cr.fill();
    }
}

function pillPath(cr, x, y, width, height) {
    const r = height / 2;
    cr.newSubPath();
    cr.arc(x + r, y + r, r, Math.PI, 3 * Math.PI / 2);
    cr.arc(x + width - r, y + r, r, 3 * Math.PI / 2, 0);
    cr.arc(x + width - r, y + height - r, r, 0, Math.PI / 2);
    cr.arc(x + r, y + height - r, r, Math.PI / 2, Math.PI);
    cr.closePath();
}

export class ShellIndicator {
    constructor() {
        this._settings = null;
        this._recording = false;
        this._level = 0;
        this._values = [];
        this._pulse = 0;
        this._particlePulse = 0;
        this._startTime = 0;
        this._tickId = 0;
        this._focusId = 0;
        this._window = null;
        this._windowPositionId = 0;
        this._windowSizeId = 0;

        this._area = new St.DrawingArea({
            reactive: false, visible: false, accessible_name: 'TuxTalk Recording',
        });
        this._monitorsId = Main.layoutManager.connect('monitors-changed', () => {
            if (this._tickId)
                this._place();
        });
        this._area.connect('repaint', area => this._repaint(area));
        // Above the windows; not reactive, so clicks go through to them.
        Main.layoutManager.uiGroup.add_child(this._area);

        this._dbus = Gio.DBusExportedObject.wrapJSObject(IndicatorIface, this);
        this._dbus.export(Gio.DBus.session, OBJECT_PATH);
    }

    Show(settings) {
        const value = key => settings[key]?.deep_unpack();
        const rgb = value('rgb') ?? CYAN;
        const scale = value('scale') ?? 1.0;
        const position = value('position') ?? 'center';
        const style = value('style') ?? 'orb';
        const look = value('look') ?? (style === 'working' ? 'orb' : style);
        const crisp = value('crisp') ?? false;
        const follow = value('follow') ?? false;
        const offsetX = value('offset_x') ?? 0;
        const offsetY = value('offset_y') ?? 0;
        if (!Array.isArray(rgb) || rgb.length !== 3 ||
            rgb.some(v => !Number.isFinite(v) || v < 0 || v > 1) ||
            !Number.isFinite(scale) || scale < 0.5 || scale > 2 ||
            typeof position !== 'string' || position.length > 32 ||
            ![...LOOKS, 'working'].includes(style) || !LOOKS.includes(look) ||
            typeof follow !== 'boolean' ||
            typeof crisp !== 'boolean' ||
            !Number.isInteger(offsetX) || Math.abs(offsetX) > 10000 ||
            !Number.isInteger(offsetY) || Math.abs(offsetY) > 10000)
            throw new Error('Invalid indicator settings');
        this._settings = {
            style,
            look,
            crisp,
            rgb,
            scale,
            position: position.toLowerCase(),
            follow,
            offsetX,
            offsetY,
        };
        this._palette = orbPalette(this._settings.rgb, crisp);
        this._area.accessible_name = style === 'working' ? 'TuxTalk Working' : 'TuxTalk Recording';
        this._recording = false;
        this._level = 0;
        this._values = [];
        this._startTime = GLib.get_monotonic_time();
        this._lastUpdate = this._startTime;
        this._area.set_size(BASE_WIDTH * this._settings.scale, BASE_HEIGHT * this._settings.scale);
        this._focusChanged();
        if (!this._focusId)
            this._focusId = global.display.connect('notify::focus-window',
                () => this._focusChanged());
        if (!this._tickId)
            this._tickId = GLib.timeout_add(GLib.PRIORITY_DEFAULT, 16, () => this._tick());
    }

    SetRecording(recording) {
        this._recording = recording;
        this._startTime = GLib.get_monotonic_time();
    }

    Update(level, values) {
        if (!this._settings)
            return;
        if (!Number.isFinite(level) || level < 0 || level > 1 || !Array.isArray(values) ||
            values.length > MAX_VALUES || values.some(v => !Number.isFinite(v) || v < -1 || v > 1))
            throw new Error('Invalid indicator audio');
        this._level = level;
        this._values = values;
        this._lastUpdate = GLib.get_monotonic_time();
        if (!this._tickId) {
            this._focusChanged();
            this._focusId = global.display.connect('notify::focus-window',
                () => this._focusChanged());
            this._tickId = GLib.timeout_add(GLib.PRIORITY_DEFAULT, 16, () => this._tick());
        }
    }

    Hide() {
        this._area.hide();
        this._stop();
        this._recording = false;
        this._values = [];
        this._settings = null;
    }

    destroy() {
        this._stop();
        Main.layoutManager.disconnect(this._monitorsId);
        this._dbus.unexport();
        this._area.destroy();
    }

    _stop() {
        if (this._tickId) {
            GLib.source_remove(this._tickId);
            this._tickId = 0;
        }
        if (this._focusId) {
            global.display.disconnect(this._focusId);
            this._focusId = 0;
        }
        this._disconnectWindow();
    }

    _disconnectWindow() {
        if (this._window) {
            this._window.disconnect(this._windowPositionId);
            this._window.disconnect(this._windowSizeId);
            this._window = null;
        }
    }

    _focusChanged() {
        this._disconnectWindow();
        if (this._settings.follow && global.display.focus_window) {
            this._window = global.display.focus_window;
            this._windowPositionId = this._window.connect('position-changed', () => this._place());
            this._windowSizeId = this._window.connect('size-changed', () => this._place());
        }
        this._place();
    }

    _place() {
        const {position, follow, offsetX, offsetY} = this._settings;
        const [width, height] = this._area.get_size();
        const display = global.display;
        const win = display.focus_window;
        // Mutter can lose the frame or monitor while it reconfigures the displays.
        try {
            const monitor = display.get_monitor_geometry(follow && win
                ? win.get_monitor() : display.get_primary_monitor());
            const primary = display.get_monitor_geometry(display.get_primary_monitor());
            if (monitor.width <= 0 || monitor.height <= 0 ||
                primary.width <= 0 || primary.height <= 0) {
                this._area.hide();
                return;
            }
            const [x, y] = follow && win
                ? followPosition(win.get_frame_rect(), width, height, monitor, position)
                : fixedPosition(position, width, height, monitor, offsetX, offsetY);
            const left = Math.round(x);
            const top = Math.round(y);
            this._area.set_position(left, top);
            this._dbus.emit_signal('GeometryChanged', new GLib.Variant('((iiii)(iiii))', [
                [left, top, width, height], [primary.x, primary.y, primary.width, primary.height],
            ]));
            this._area.show();
        } catch (error) {
            this._area.hide();
            console.warn('TuxTalk could not place the recording indicator:', error);
        }
    }

    _tick() {
        if (GLib.get_monotonic_time() - this._lastUpdate > UPDATE_TIMEOUT_US) {
            this._area.hide();
            this._stop();
            return GLib.SOURCE_REMOVE;
        }
        if (!this._recording) {
            this._pulse = (this._pulse + 0.05) % (2 * Math.PI);
            this._particlePulse = (this._particlePulse + 0.03) % (2 * Math.PI);
        }
        this._area.queue_repaint();
        return GLib.SOURCE_CONTINUE;
    }

    _repaint(area) {
        const cr = area.get_context();
        try {
            cr.setOperator(Cairo.Operator.CLEAR);
            cr.paint();
            cr.setOperator(Cairo.Operator.OVER);
            // Hide clears the settings, and a repaint queued before it can follow.
            if (!this._settings)
                return;
            const [width, height] = area.get_surface_size();
            const {style, rgb} = this._settings;
            if (style === 'working')
                this._drawWorking(cr, width, height, rgb);
            else if (style === 'waveform')
                this._drawWaveform(cr, width, height, rgb);
            else if (style === 'bars')
                this._drawBars(cr, width, height, rgb);
            else if (style === 'radial')
                this._drawRadial(cr, width, height, rgb);
            else
                this._drawOrb(cr, width, height);
        } finally {
            cr.$dispose();
        }
    }

    // values: the waveform's points, already scaled to -1..1 by the service.
    _drawWaveform(cr, w, h, rgb) {
        drawBacking(cr, w / 2, h / 2, w * 0.48, h * 0.44);
        const points = this._values;
        if (points.length === 0)
            return;
        const iw = w * 0.60;
        const x0 = (w - iw) / 2;
        const amp = (h * 0.46 / 2) * 0.9;
        cr.newPath();
        points.forEach((v, i) => cr.lineTo(x0 + i * iw / points.length, h / 2 - v * amp));
        cr.setSourceRGBA(...foreground(rgb, Math.min(1, this._level + 0.3)));
        cr.setLineWidth(2.6);
        cr.stroke();
    }

    // values: one magnitude (0..1) per spectrum band.
    _drawBars(cr, w, h, rgb) {
        drawBacking(cr, w / 2, h / 2, w * 0.49, h * 0.46);
        const bands = this._values;
        if (bands.length === 0)
            return;
        const iw = w * 0.52;
        const x0 = (w - iw) / 2;
        // As indicator_styles.draw_bars: at most 4 pixels, and a share of
        // the width below Medium's, so 20 bands keep a positive width at Small.
        const gap = Math.min(4, w * 0.02);
        const bw = (iw - gap * (bands.length - 1)) / bands.length;
        const ch = h * 0.40;
        const baseline = h / 2 + ch / 2;
        bands.forEach((mag, i) => {
            const bh = Math.max(2, mag * ch);
            cr.setSourceRGBA(...foreground(rgb, mag, 0.64 + 0.36 * mag));
            cr.rectangle(x0 + i * (bw + gap), baseline - bh, bw, bh);
            cr.fill();
        });
    }

    // values: how far (0..1) each point around the ring pushes outward.
    _drawRadial(cr, w, h, rgb) {
        const cx = w / 2;
        const cy = h / 2;
        const maxR = Math.min(w, h) * RADIAL_MAX_R;
        drawBacking(cr, cx, cy, maxR * 1.15, maxR * 1.15);
        const offsets = this._values;
        if (offsets.length === 0)
            return;
        const base = maxR * RADIAL_BASE;
        const level = this._level;
        cr.newPath();
        offsets.forEach((d, i) => {
            const angle = (i / offsets.length) * 2 * Math.PI - Math.PI / 2;
            const r = base + d * (maxR - base);
            cr.lineTo(cx + Math.cos(angle) * r, cy + Math.sin(angle) * r);
        });
        cr.closePath();
        cr.setSourceRGBA(...foreground(rgb, level, 0.18 + 0.12 * level));
        cr.fillPreserve();
        cr.setSourceRGBA(...foreground(rgb, Math.min(1, level + 0.3)));
        cr.setLineWidth(2.2 + maxR * 0.015);
        cr.stroke();
        cr.setSourceRGBA(...foreground(rgb, level, 0.8));
        cr.arc(cx, cy, base * (0.6 + 0.15 * level), 0, 2 * Math.PI);
        cr.fill();
    }

    _drawOrb(cr, w, h) {
        const scale = this._settings.scale;
        const x = w * 0.3;
        const y = h * 0.5;
        const pillHeight = 55 * scale;
        pillPath(cr, x - 32 * scale, y - pillHeight / 2, 130 * scale, pillHeight);
        cr.setSourceRGBA(0.1, 0.1, 0.15, 0.85);
        if (this._recording) {
            cr.fillPreserve();
            cr.setSourceRGBA(1.0, 0.2, 0.2, 0.9);
            cr.setLineWidth(2.5 * scale);
            cr.stroke();
        } else {
            cr.fill();
        }
        if (this._settings.crisp) {
            this._drawCrispOrbCore(cr, x, y, ORB_RADIUS * scale);
            this._drawCrispParticles(cr, x, y, ORB_RADIUS * scale * 1.8);
        } else {
            this._drawGlowOrbCore(cr, x, y, ORB_RADIUS * scale);
            this._drawGlowParticles(cr, x, y, ORB_RADIUS * scale * 1.8);
        }
        const elapsed = Math.floor((GLib.get_monotonic_time() - this._startTime) / 1e6);
        this._drawTimer(cr, x + 32 * scale, y, elapsed);
    }

    // indicator_styles.draw_working, faded in as recording_indicator's.
    _drawWorking(cr, w, h, rgb) {
        // Held still with the desktop's animations off (reduced motion).
        const t = St.Settings.get().enable_animations
            ? (GLib.get_monotonic_time() - this._startTime) / 1e6 : WORKING_STILL_S;
        cr.pushGroup();
        const look = this._settings.look;
        if (look === 'orb')
            this._drawOrbWorking(cr, w, h, rgb, t);
        else if (look === 'waveform')
            this._drawLineWorking(cr, w, h, rgb, t);
        else if (look === 'bars')
            this._drawBarsWorking(cr, w, h, rgb, t);
        else
            this._drawRadialWorking(cr, w, h, rgb, t);
        cr.popGroupToSource();
        cr.paintWithAlpha(Math.min(1, t / WORKING_FADE_S));
    }

    // indicator_styles._draw_radial_working.
    _drawRadialWorking(cr, w, h, rgb, t) {
        const cx = w / 2;
        const cy = h / 2;
        const maxR = Math.min(w, h) * RADIAL_MAX_R;
        const base = maxR * RADIAL_BASE;
        drawBacking(cr, cx, cy, maxR * 1.15, maxR * 1.15);
        spinnerArc(cr, cx, cy, base + 0.38 * (maxR - base), 2.2 + maxR * 0.015, rgb, t);
        typingDots(cr, cx, cy, h * 0.03, rgb, t);
    }

    // indicator_styles._draw_line_working.
    _drawLineWorking(cr, w, h, rgb, t) {
        drawBacking(cr, w / 2, h / 2, w * 0.48, h * 0.44);
        const grown = ease(t / MORPH_S);
        const radius = h * 0.03;
        if (grown < 1) {
            const half = w * 0.30 * (1 - grown) + radius * 3.6 * grown;
            cr.setSourceRGBA(...rgb, 0.45 * (1 - grown));
            cr.setLineWidth(2.6);
            cr.setLineCap(Cairo.LineCap.ROUND);
            cr.moveTo(w / 2 - half, h / 2);
            cr.lineTo(w / 2 + half, h / 2);
            cr.stroke();
            cr.setLineCap(Cairo.LineCap.BUTT);
        }
        typingDots(cr, w / 2, h / 2, radius, rgb, t, grown);
    }

    // indicator_styles._draw_bars_working.
    _drawBarsWorking(cr, w, h, rgb, t) {
        const n = 20;
        drawBacking(cr, w / 2, h / 2, w * 0.49, h * 0.46);
        const grown = ease(t / MORPH_S);
        const radius = h * 0.03;
        if (grown < 1) {
            const [x0, bw, gap, baseline] = barLayout(w, h, n);
            const y = baseline + (h / 2 - baseline) * grown;
            const width = bw * (1 - 0.6 * grown);
            cr.setSourceRGBA(...rgb, 0.6 * (1 - grown));
            for (let i = 0; i < n; i++) {
                const x = x0 + i * (bw + gap) + bw / 2;
                const dot = w / 2 + (Math.floor(i * 3 / n) - 1) * radius * 3.6;
                cr.rectangle(x + (dot - x) * grown - width / 2, y - 2, width, 2);
            }
            cr.fill();
        }
        typingDots(cr, w / 2, h / 2, radius, rgb, t, grown);
    }

    // indicator_styles._draw_orb_working: the orb, its 16 dots lighting up
    // one after another round it, and three dots where the timer was.
    _drawOrbWorking(cr, w, h, rgb, t) {
        const {scale, crisp} = this._settings;
        const x = w * 0.3;
        const y = h * 0.5;
        const pillHeight = 55 * scale;
        pillPath(cr, x - 32 * scale, y - pillHeight / 2, 130 * scale, pillHeight);
        cr.setSourceRGBA(0.1, 0.1, 0.15, 0.85);
        cr.fillPreserve();
        cr.setSourceRGBA(...rgb, 0.75);
        cr.setLineWidth(2.5 * scale);
        cr.stroke();
        const size = ORB_RADIUS * scale * (1 + 0.08 * Math.sin(2 * Math.PI * t / 1.4));
        if (crisp)
            crispCore(cr, x, y, size, this._palette);
        else
            glowCore(cr, x, y, size, this._palette);
        const distance = ORB_RADIUS * scale * 1.8 * (crisp ? 0.76 : 0.78);
        const head = t / WHEEL_PERIOD_S * 16;
        const light = mix(rgb, [1, 1, 1], 0.5);
        for (let i = 0; i < 16; i++) {
            const lit = Math.max(0, 1 - (((head - i) % 16) + 16) % 16 / 7) ** 1.6;
            const angle = i * 2 * Math.PI / 16 - Math.PI / 2;
            const px = x + distance * Math.cos(angle);
            const py = y + distance * Math.sin(angle);
            const radius = (crisp ? 1.9 : 2.3) * scale * (1 + 0.6 * lit);
            if (crisp) {
                cr.setSourceRGBA(...mix(rgb, [1, 1, 1], 0.5 * lit), 0.3 + 0.7 * lit);
                cr.arc(px, py, radius, 0, 2 * Math.PI);
            } else {
                const glow = new Cairo.RadialGradient(px, py, 0, px, py, radius * 2.2);
                glow.addColorStopRGBA(0, ...light, 0.35 + 0.65 * lit);
                glow.addColorStopRGBA(1, ...rgb, 0);
                cr.setSource(glow);
                cr.arc(px, py, radius * 2.2, 0, 2 * Math.PI);
            }
            cr.fill();
        }
        typingDots(cr, x + 49 * scale, y, 3.6 * scale, rgb, t);
    }

    // indicator_styles._draw_glow_orb.
    _drawGlowOrbCore(cr, x, y, baseSize) {
        const palette = this._palette;
        const size = this._recording ? baseSize : baseSize * (1 + 0.1 * Math.sin(this._pulse));
        const glow = palette ? palette.glow : CYAN;
        for (let i = 0; i < 3; i++) {
            const radius = size * (1.5 - i * 0.15);
            const strength = this._recording ? this._level : 1;
            const gradient = new Cairo.RadialGradient(x, y, size * 0.5, x, y, radius);
            gradient.addColorStopRGBA(0, ...glow, 0.4 * strength * (1 - i * 0.3));
            gradient.addColorStopRGBA(1, ...glow, 0);
            cr.setSource(gradient);
            cr.arc(x, y, radius, 0, 2 * Math.PI);
            cr.fill();
        }
        glowCore(cr, x, y, size, palette);
    }

    // indicator_styles._draw_glow_particles.
    _drawGlowParticles(cr, cx, cy, baseRadius) {
        const palette = this._palette;
        const extend = this._recording ? this._level : 0;
        const distance = 0.7 + 0.7 * extend;
        const [r, g, b] = palette
            ? mix(palette.near, palette.far, extend)
            : mix([0.7, 0.95, 1.0], [0.4, 0.6, 1.0], extend);
        const alpha = this._recording ? 0.6 + this._level * 0.3 : 0.6;
        for (let i = 0; i < 16; i++) {
            const angle = i * 2 * Math.PI / 16;
            const px = cx + baseRadius * distance * Math.cos(angle);
            const py = cy + baseRadius * distance * Math.sin(angle);
            const size = this._recording
                ? 4 + this._level * 2
                : 4 * (1 + 0.15 * Math.sin(this._particlePulse + i * 0.4));
            const gradient = new Cairo.RadialGradient(px, py, 0, px, py, size * 1.5);
            gradient.addColorStopRGBA(0, r, g, b, alpha);
            gradient.addColorStopRGBA(1, r * 0.7, g * 0.7, b * 0.7, 0);
            cr.setSource(gradient);
            cr.arc(px, py, size * 1.5, 0, 2 * Math.PI);
            cr.fill();
        }
    }

    // indicator_styles._draw_crisp_orb: solid shapes only, since a gradient
    // that fades to transparent reads as out of focus on a scaled monitor.
    _drawCrispOrbCore(cr, x, y, baseSize) {
        const palette = this._palette;
        const level = this._recording ? this._level : 0;
        const size = this._recording ? baseSize : baseSize * (1 + 0.1 * Math.sin(this._pulse));
        cr.setSourceRGBA(...palette.outer, 0.35 + 0.5 * level);
        cr.setLineWidth(1.5 * this._settings.scale);
        cr.arc(x, y, size * (1.05 + 0.3 * level), 0, 2 * Math.PI);
        cr.stroke();
        crispCore(cr, x, y, size, palette);
    }

    // indicator_styles._draw_crisp_particles.
    _drawCrispParticles(cr, cx, cy, baseRadius) {
        const palette = this._palette;
        const scale = this._settings.scale;
        const level = this._recording ? this._level : 0;
        const distance = baseRadius * (0.7 + 0.18 * level);
        cr.setSourceRGBA(...mix(palette.near, palette.far, level), 0.7 + 0.3 * level);
        for (let i = 0; i < 16; i++) {
            const angle = i * 2 * Math.PI / 16;
            const radius = this._recording
                ? (1.6 + 0.8 * level) * scale
                : 1.6 * scale * (1 + 0.15 * Math.sin(this._particlePulse + i * 0.4));
            cr.newSubPath();
            cr.arc(cx + distance * Math.cos(angle), cy + distance * Math.sin(angle),
                radius, 0, 2 * Math.PI);
        }
        cr.fill();
    }

    _drawTimer(cr, x, y, seconds) {
        const scale = this._settings.scale;
        const text = `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`;
        cr.selectFontFace('Sans', Cairo.FontSlant.NORMAL, Cairo.FontWeight.BOLD);
        cr.setFontSize(22 * scale);
        const textY = y + cr.textExtents(text).height / 2;
        cr.setSourceRGBA(0, 0, 0, 0.5);
        cr.moveTo(x + 2 * scale, textY + 2 * scale);
        cr.showText(text);
        cr.setSourceRGBA(0.9, 0.9, 0.9, 1);
        cr.moveTo(x, textY);
        cr.showText(text);
    }
}
