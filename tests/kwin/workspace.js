// Stand-ins for what KWin gives TuxTalk's scripts (desktop/kwin_focus.py,
// desktop/kwin_activate.py), and the controls a test drives them with: windows,
// focus moving between them, drags and resizes. Each callDBus a script makes
// is kept in dbusCalls.
// Only as much of KWin's scripting API as the script uses, as Plasma 6 has it;
// plasma5() turns it into Plasma 5's.
// gnome_extension_js.run_kwin_script puts the script and the test after this.

/** connect, disconnect and emit, as a KWin signal. */
class Signal {
    constructor() {
        this.handlers = [];
    }

    connect(handler) {
        this.handlers.push(handler);
    }

    disconnect(handler) {
        const at = this.handlers.indexOf(handler);
        if (at < 0) {
            throw new Error('disconnect of a handler that was never connected');
        }
        this.handlers.splice(at, 1);
    }

    emit(...args) {
        for (const handler of [...this.handlers]) {
            handler(...args);
        }
    }
}

/** [service, path, interface, method, ...args] for each call. */
const dbusCalls = [];

function callDBus(...call) {
    dbusCalls.push(call);
}

/** A window of *resourceClass* at x, y, width, height on a 1920x1080 screen. */
function makeWindow(resourceClass, internalId, x, y, width, height) {
    return {
        resourceClass, internalId,
        desktopFileName: '',
        normalWindow: true,
        dialog: false,
        desktopWindow: false,
        deleted: false,
        minimized: false,
        closed: false,
        maximized: [false, false],
        closeWindow() {
            this.closed = true;
        },
        setMaximize(vertically, horizontally) {
            this.maximized = [vertically, horizontally];
        },
        frameGeometry: {x, y, width, height},
        output: {name: 'DP-1', geometry: {x: 0, y: 0, width: 1920, height: 1080}},
        move: false,
        resize: false,
        frameGeometryChanged: new Signal(),
        interactiveMoveResizeFinished: new Signal(),
    };
}

// stackingOrder: every window, the bottom one first.
const workspace = {activeWindow: null, windowActivated: new Signal(), stackingOrder: [],
                   screens: [{name: 'DP-1'}]};

/** The workspace and *windows* (the bottom of the stack first) as Plasma 5's
 * KWin has them: its older names, clientList() in an order unlike the stack's,
 * each window's place in the stack its own, and no output on a window. */
function plasma5(windows, screens = 1) {
    for (const name of ['activeWindow', 'stackingOrder', 'screens', 'windowActivated']) {
        delete workspace[name];
    }
    Object.assign(workspace, {
        activeClient: null, clientActivated: new Signal(), numScreens: screens,
        clientList: () => [...windows].reverse(),
        clientArea(area, w) {
            if (area !== KWin.FullScreenArea || !windows.includes(w)) {
                throw new Error('clientArea asked for the wrong area or window');
            }
            return {x: 0, y: 0, width: 1920, height: 1080};
        },
    });
    windows.forEach((w, i) => {
        w.stackingOrder = i;
        w.clientFinishUserMovedResized = w.interactiveMoveResizeFinished;
        delete w.interactiveMoveResizeFinished;
        delete w.output;
    });
}

const KWin = {FullScreenArea: 4};    // as KWin 5.27 numbers it

/** The user clicks into *window*. */
function activate(window) {
    if ('activeClient' in workspace) {
        workspace.activeClient = window;
        workspace.clientActivated.emit(window);
    } else {
        workspace.activeWindow = window;
        workspace.windowActivated.emit(window);
    }
}

/** KWin loads the script, with whatever window is active now. */
function load() {
    (0, eval)(KWIN_SCRIPT);
}

/** Hand *value* back to the test. */
function report(value) {
    console.log(JSON.stringify(value));
}
