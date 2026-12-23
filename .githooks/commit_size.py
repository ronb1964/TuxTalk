"""Warn about a commit of more than 20 files, and check one that says it
only moves files. A commit stays small enough to review (CLAUDE.md); six of
0.29's went past 20, one to 89. Moving modules into folders can't stay that
small, since every file that loads a moved module changes with it, so such
a commit may pass 20 when its message has the line

    Moves-only: yes

and it holds nothing else: files renamed, a new folder's __init__.py or
__main__.py with only a docstring and a call to main, imports that load the same modules as before
under their new names, and in every other changed line only the moved
files' names. A marked commit that does more is refused; an unmarked one
past 20 files gets a warning.

docs_in_commit.py runs this check with its own: every copy of the hook
runs that file, and a worktree runs the main checkout's copy.
"""
import ast
import collections
import difflib
import os
import re
import subprocess

LIMIT = 20
_MARK = re.compile(r"^moves-only:", re.IGNORECASE | re.MULTILINE)
# A new folder's own files: a docstring, and for `python -m` a call to main.
_SCAFFOLD = ("__init__.py", "__main__.py")


def git(*args) -> str:
    """What git prints; a stray byte that isn't UTF-8 in a file it shows
    doesn't stop the check."""
    return subprocess.run(["git", *args], capture_output=True,
                          check=True).stdout.decode("utf-8", "replace")


def parent() -> str:
    """What the commit is measured against: HEAD, or for an --amend the
    commit before it, since an amend's commit is everything since then."""
    amending = os.environ.get("GIT_REFLOG_ACTION", "").startswith("commit (amend)")
    return "HEAD~1" if amending else "HEAD"


def changes(base: str) -> list:
    """(status, old path, new path) for each file the commit changes, the
    status as git gives it (M, A, D, R100 for a rename with nothing changed).
    Renames are found down to 30% alike: a short module whose imports all
    change is still a rename, not a deletion and a new file."""
    fields = git("diff", "--cached", "--find-renames=30%", "--name-status", "-z",
                 base).split("\0")
    found, i = [], 0
    while i < len(fields) - 1:
        status = fields[i]
        paths = 2 if status[0] in "RC" else 1
        found.append((status, fields[i + 1], fields[i + paths]))
        i += 1 + paths
    return found


def module_name(path: str) -> str:
    """src/tuxtalk/garden/beds.py -> tuxtalk.garden.beds."""
    name = path.removeprefix("src/").removesuffix(".py").removesuffix("/__init__")
    return name.replace("/", ".")


def new_names(renames: list) -> dict:
    """Each moved file's old names -> new: its path from the folder the two
    share (src/tuxtalk/garden_beds.py -> garden/beds.py), from that
    folder's own name (tuxtalk/garden_beds.py) and from the top, and for a
    module its dotted and plain names (tuxtalk.garden_beds ->
    tuxtalk.garden.beds, garden_beds -> beds)."""
    names = {}
    for old, new in renames:
        shared = os.path.commonpath([os.path.dirname(old), os.path.dirname(new)]) or "."
        top = os.path.dirname(shared) or "."
        for start in (shared, top, "."):
            names[os.path.relpath(old, start)] = os.path.relpath(new, start)
        if all(path.startswith("src/") and path.endswith(".py") for path in (old, new)):
            old_module, new_module = module_name(old), module_name(new)
            names[old_module] = new_module
            names[old_module.rpartition(".")[2]] = new_module.rpartition(".")[2]
    return {old: new for old, new in names.items() if old != new}


def written(names: dict) -> dict:
    """The dotted names and paths among *names*: renamed wherever they are
    written. A plain name may stay in code, imported "as" it."""
    return {old: new for old, new in names.items() if "." in old}


def namesake(old: str, new: str) -> bool:
    """Whether *old* becomes its own folder's namesake (tuxtalk.garden ->
    tuxtalk.garden.garden). Its bare name then means the folder, which
    `python -m tuxtalk.garden` still runs, so only names of its insides
    (tuxtalk.garden.Gtk, tuxtalk.garden:main) follow it."""
    return new.startswith(old + ".")


def name_pattern(names: dict) -> re.Pattern:
    """A pattern finding the old names of *names* ({old: new}, at least
    one) as whole names, a namesake's only naming its insides. A file's
    bare name after a slash is another folder's file (ai/cleanup.py is not
    text/cleanup.py): its longer paths are names of their own."""
    def alternative(old):
        bare_file = "/" not in old and not old.startswith("tuxtalk.")
        return ((r"(?<![\w-]/)" if bare_file else "") + re.escape(old)
                + (r"(?=[.:][A-Za-z_])" if namesake(old, names[old]) else r"(?!\w)"))
    # Longest first, so tuxtalk.garden_beds is taken whole before garden_beds.
    ordered = sorted(names, key=len, reverse=True)
    return re.compile(r"(?<!\w)(?:" + "|".join(map(alternative, ordered)) + ")")


def renamer(names: dict):
    """A function that writes the moved files' new names into a line."""
    if not names:
        return lambda text: text
    pattern = name_pattern(names)
    return lambda text: pattern.sub(lambda found: names[found.group(0)], text)


def _imports(tree, path: str) -> tuple:
    """What *tree*'s imports load, relative ones made absolute from *path*
    ("tuxtalk.config.APP_ID", "os"), the names they bind and the lines they
    take up."""
    package = os.path.dirname(path).removeprefix("src/").split("/")
    loads, binds, lines, others = collections.Counter(), set(), set(), set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            loads.update(alias.name for alias in node.names)
            binds |= {alias.asname or alias.name.partition(".")[0] for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:
                parts = package[:len(package) - node.level + 1] + ([base] if base else [])
                base = ".".join(parts)
            loads.update(f"{base}.{alias.name}" for alias in node.names)
            binds |= {alias.asname or alias.name for alias in node.names}
        elif isinstance(node, ast.stmt):
            # A compound statement's own line only: its body's lines are its statements'.
            compound = hasattr(node, "body") or hasattr(node, "cases")
            others |= set(range(node.lineno - 1, node.lineno if compound else node.end_lineno))
            continue
        else:
            continue
        lines |= set(range(node.lineno - 1, node.end_lineno))
    # A line an import shares with other code (import os; os.remove(path)) is
    # compared as text, so that code can't pass as part of the import.
    return loads, binds, lines - others


def _changed_lines(old: list, new: list, skip_old: set, skip_new: set) -> tuple:
    """The lines taken out of *old* and put into *new*, in order, leaving
    out blank ones and those the skip sets name (imports, checked apart)."""
    taken, put = [], []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, old, new,
                                                       autojunk=False).get_opcodes():
        if tag != "equal":
            taken += [line for i, line in enumerate(old[i1:i2], i1)
                      if i not in skip_old and line.strip()]
            put += [line for j, line in enumerate(new[j1:j2], j1)
                    if j not in skip_new and line.strip()]
    return taken, put


def renamed_only(old_path: str, old_text: str, new_path: str, new_text: str, renames) -> str:
    """Why the change from *old_text* to *new_text* is more than the moved
    files' new names, or "" when it isn't. *renames* is three renamers: of
    every name, of the written ones only (written()), and of a loaded
    module's whole name."""
    every, dotted, loaded = renames
    skip_old = skip_new = set()
    if new_path.endswith(".py"):
        try:
            old_loads, old_binds, skip_old = _imports(ast.parse(old_text), old_path)
            new_loads, new_binds, skip_new = _imports(ast.parse(new_text), new_path)
        except SyntaxError as error:
            return f"isn't Python that parses ({error.msg}, line {error.lineno})"
        if collections.Counter(map(loaded, old_loads.elements())) != new_loads:
            return "its imports load other modules than before"
        if not new_binds <= old_binds | set(map(every, old_binds)):
            return "its imports bind new names"
    taken, put = _changed_lines(old_text.splitlines(), new_text.splitlines(), skip_old, skip_new)
    if len(taken) != len(put) or any(new not in (every(old), dotted(old))
                                     for old, new in zip(taken, put, strict=True)):
        return "changes more than the moved files' names"
    return ""


def scaffold_problem(text: str) -> str:
    """Why a new folder's __init__.py or __main__.py is more than a
    docstring and, for python -m, main imported and called, or "" when it
    isn't."""
    try:
        body = ast.parse(text).body
    except SyntaxError as error:
        return f"isn't Python that parses ({error.msg}, line {error.lineno})"
    for at, node in enumerate(body):
        value = getattr(node, "value", None)
        docstring = at == 0 and isinstance(value, ast.Constant) and isinstance(value.value, str)
        imports_main = (isinstance(node, ast.ImportFrom)
                        and [(a.name, a.asname) for a in node.names] == [("main", None)])
        calls_main = (isinstance(value, ast.Call) and isinstance(value.func, ast.Name)
                      and value.func.id == "main" and not (value.args or value.keywords))
        if not (isinstance(node, ast.Expr) and (docstring or calls_main) or imports_main):
            return f"is new and holds more than a docstring and a call to main (line {node.lineno})"
    return ""


def moves_problem(found: list, old_text, new_text) -> str:
    """Why the changes *found* (from changes()) are more than moves, or "".
    *old_text(path)* and *new_text(path)* give a file before and after."""
    renames = [(old, new) for status, old, new in found if status[0] == "R"]
    if not renames:
        return "It renames no file."
    names = new_names(renames)
    dotted = written(names)
    rename_dotted = renamer(dotted)
    # A loaded module is a whole name, a namesake's too: from tuxtalk import garden
    # becomes from tuxtalk.garden import garden.
    rename = (renamer(names), rename_dotted,
              lambda target: dotted.get(target) or rename_dotted(target))
    wrong = []
    for status, old, new in found:
        if status == "R100":
            why = ""
        elif status == "A" and os.path.basename(new) in _SCAFFOLD:
            why = scaffold_problem(new_text(new))
        elif status[0] in "RM":
            why = renamed_only(old, old_text(old), new, new_text(new), rename)
        else:
            why = {"A": "is new", "D": "is deleted"}.get(status[0], "is copied or changes type")
        if why:
            wrong.append(f"{new} {why}")
    if not wrong:
        return ""
    return ("It is marked Moves-only, but " + "; ".join(wrong[:3])
            + (f"; and {len(wrong) - 3} more" if len(wrong) > 3 else "") + ".\n"
            "Take the other changes out into a commit of their own, or the mark.")


def check(message: str, base: str) -> tuple:
    """(why the commit with *message* may not go in, a warning about it),
    each "" when there is none. *base* is what it is measured against."""
    found = changes(base)
    if _MARK.search(message):
        return moves_problem(found, lambda path: git("show", f"{base}:{path}"),
                             lambda path: git("show", f":{path}")), ""
    if len(found) > LIMIT:
        return "", (f"This commit holds {len(found)} files, past about {LIMIT}. Split it if it\n"
                    "can be split. One that only moves files may pass that: mark it with\n"
                    "a line Moves-only: yes, and this check confirms it.")
    return "", ""
