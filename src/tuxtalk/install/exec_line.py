"""The program of a desktop entry's Exec= line, written (desktop_exec_program)
and read back (exec_program), by the desktop-entry spec's quoting. Apart
from the modules that use it (autostart, desktop_launcher, appimg), so none
of them has to import another for it."""

import os

# Characters the desktop-entry spec says an Exec argument must be quoted for.
_EXEC_RESERVED = set(' \t\n"\'\\><~|&;$*?#()`')


def desktop_exec_program(path: str) -> str:
    """*path* as the program of an Exec= line. GLib drops an entry whose
    program it can't find, so a path with a space must be quoted; inside the
    quotes ", `, $ and \\ are backslash-escaped, then every backslash is
    escaped again as the key file's string rule requires, which also keeps a
    newline from ending the line. % is doubled because it starts a field code."""
    path = path.replace("%", "%%")
    if not any(c in _EXEC_RESERVED for c in path):
        return path
    quoted = "".join("\\" + c if c in '"`$\\' else c for c in path)
    return '"' + quoted.replace("\\", "\\\\").replace("\n", "\\n") + '"'


def exec_program(exec_cmd):
    """(the program an Exec= value runs, whether the desktop can run it as
    written), reading back what desktop_exec_program writes. An AppImage
    path with a space that isn't quoted (written before 0.19) can't be run,
    whether or not the file is still there: the desktop looks for the part
    before the space, which is no program ("/home/Jo"). A hand-made
    "/usr/bin/env A=1 .../TuxTalk.AppImage" starts with one, and runs."""
    whole = exec_cmd.strip()
    if (" " in whole and not whole.startswith('"') and whole.lower().endswith(".appimage")
            and not os.path.isfile(whole.split()[0])):
        return whole, False
    # The key file's escaping first (\\ is one backslash), then the
    # desktop-entry quoting: inside the quotes a backslash takes the next
    # character as it is.
    text = whole.replace("\\\\", "\\").replace("%%", "%")
    if not text.startswith('"'):
        return (text.split()[0] if text.split() else ""), True
    program, i = [], 1
    while i < len(text) and text[i] != '"':
        if text[i] == "\\" and i + 1 < len(text):
            i += 1
        program.append(text[i])
        i += 1
    return "".join(program), True
