"""Warn about a commit of more than 20 files, and check one that says it
only moves files. A commit stays small enough to review (CLAUDE.md); six of
0.29's went past 20, one to 89. Moving modules into folders can't stay that
small, since every file that loads a moved module changes with it, so such
a commit may pass 20 when its message has the line

    Moves-only: yes

and it holds nothing else: files renamed with their modes kept; a new
folder's __init__.py with only a docstring, and __main__.py calling the
main of a module moved into its folder; Python that is the same code as
before but for the moved modules' new names (_Normal says how it is
compared); and in every other changed line only those names. A marked
commit that does more is refused; an unmarked one past 20 files gets a
warning.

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
_MARK = re.compile(r"^moves-only:\s*yes\s*$", re.IGNORECASE | re.MULTILINE)
# A new folder's own files: a docstring, and for `python -m` a call to main.
_SCAFFOLD = ("__init__.py", "__main__.py")


def git(*args) -> str:
    """What git prints; a stray byte that isn't UTF-8 in a file it shows
    doesn't stop the check."""
    return subprocess.run(["git", *args], capture_output=True,
                          check=True).stdout.decode("utf-8", "replace")


def parent() -> str:
    """What the commit is measured against: HEAD, or for an --amend the
    commit before it, since an amend's commit is everything since then.
    git tells a commit-msg hook nothing of an amend, so it is read from the
    git command that runs the hook (commit-msg execs this program)."""
    try:
        with open(f"/proc/{os.getppid()}/cmdline", "rb") as f:
            amending = b"--amend" in f.read().split(b"\0")
    except OSError:
        amending = False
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


def changed_modes(base: str) -> list:
    """The files whose mode the commit changes (made executable, say):
    --name-status, which changes() reads, doesn't show it."""
    fields = git("diff", "--cached", "--find-renames=30%", "--raw", "-z", base).split("\0")
    changed, i = [], 0
    while i < len(fields) - 1:
        old_mode, new_mode, *_, status = fields[i].lstrip(":").split()
        paths = 2 if status[0] in "RC" else 1
        if "000000" not in (old_mode, new_mode) and old_mode != new_mode:
            changed.append(fields[i + paths])
        i += 1 + paths
    return changed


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


def _package(path: str) -> list:
    """The folders a file's relative imports count from: src/tuxtalk/garden/beds.py
    -> ["tuxtalk", "garden"]."""
    return os.path.dirname(path).removeprefix("src/").split("/")


def import_base(node, package: list) -> str:
    """The module the ImportFrom *node* reads from, absolute: a relative one
    counted from *package*'s folders (_package)."""
    base = node.module or ""
    if node.level:
        base = ".".join(package[:len(package) - node.level + 1] + ([base] if base else []))
    return base


def _bindings(node, package: list) -> list:
    """(what it loads, the name it binds, how) for each name the import *node*
    binds, a relative one made absolute from *package*: "module" for a plain
    `import os.path`, which binds os to os, "name" otherwise (`from os import
    path as os` binds os to os.path)."""
    if isinstance(node, ast.Import):
        return [(alias.name, alias.asname or alias.name.partition(".")[0],
                 "name" if alias.asname else "module") for alias in node.names]
    base = import_base(node, package)
    return [(f"{base}.{alias.name}", alias.asname or alias.name, "name") for alias in node.names]


def _imports(tree, path: str) -> tuple:
    """What *tree*'s imports load, relative ones made absolute from *path*
    ("tuxtalk.config.APP_ID", "os"), the names they bind and the lines they
    take up."""
    package = _package(path)
    loads, binds, lines, others = collections.Counter(), set(), set(), set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            for loaded, bound, _ in _bindings(node, package):
                loads[loaded] += 1
                binds.add(bound)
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


def _dotted(node):
    """"tuxtalk.garden.beds" for the attributes *node* reads off a name, or None."""
    names = []
    while isinstance(node, ast.Attribute):
        names.append(node.attr)
        node = node.value
    return ".".join([node.id, *reversed(names)]) if isinstance(node, ast.Name) else None


class _Normal(ast.NodeTransformer):
    """A module's tree as the moves-only check compares it with the file
    before: each run of imports one sorted set of what they bind (a move
    may split or reorder them, never take one elsewhere; in order where two
    bind one name), a dotted name
    in code and every string with *text* applied, and names bound to a
    moved module renamed by *plain*. *target* renames what an import loads."""

    def __init__(self, package: list, target, text, plain: dict):
        self.package, self.target, self.text, self.plain = package, target, text, plain

    def generic_visit(self, node):
        for field, value in ast.iter_fields(node):
            if isinstance(value, list) and value and isinstance(value[0], ast.stmt):
                setattr(node, field, self._block(value))
        return super().generic_visit(node)

    def _block(self, statements: list) -> list:
        found, run = [], []
        for statement in [*statements, None]:
            if isinstance(statement, (ast.Import, ast.ImportFrom)):
                run += [(self.target(loaded), self.plain.get(bound, bound), how)
                        for loaded, bound, how in _bindings(statement, self.package)]
                continue
            if run:
                # Kept in order where two bind one name: the later one wins.
                once = len({bound for _, bound, _ in run}) == len(run)
                found.append(ast.Expr(ast.Constant(tuple(sorted(run) if once else run))))
                run = []
            if statement is not None:
                found.append(statement)
        return found

    def visit_Constant(self, node):
        return ast.Constant(self.text(node.value)) if isinstance(node.value, str) else node

    def visit_Name(self, node):
        return ast.Name(self.plain.get(node.id, node.id), node.ctx)

    def visit_Attribute(self, node):
        dotted = _dotted(node)
        if dotted is None:
            return self.generic_visit(node)
        root, _, rest = dotted.partition(".")
        return ast.Name(self.text(f"{self.plain.get(root, root)}.{rest}"), node.ctx)


def _same_code(old_tree, old_path: str, new_tree, new_path: str, renames) -> bool:
    """Whether *new_tree* is *old_tree* with only the moved modules' new
    names: in imports, dotted names and strings, and for a name an import
    bound to a moved module, its new name where the new file binds that."""
    every, dotted, loaded = renames
    old_package, new_package = _package(old_path), _package(new_path)
    old_bound = {(loaded(what), bound, how) for node in ast.walk(old_tree)
                 if isinstance(node, (ast.Import, ast.ImportFrom))
                 for what, bound, how in _bindings(node, old_package)}
    new_bound = {binding for node in ast.walk(new_tree)
                 if isinstance(node, (ast.Import, ast.ImportFrom))
                 for binding in _bindings(node, new_package)}
    plain = {bound: every(bound) for what, bound, how in old_bound
             if (what, every(bound), how) in new_bound - {(what, bound, how)}}
    same = _Normal(old_package, loaded, dotted, plain).visit(old_tree)
    return ast.dump(same) == ast.dump(_Normal(new_package, str, str, {}).visit(new_tree))


def _changed_lines(old: list, new: list, skip_old: set, skip_new: set, blank: bool) -> tuple:
    """The lines taken out of *old* and put into *new*, in order, leaving
    out those the skip sets name (imports, checked apart), and blank ones
    unless *blank*: in Python only spacing, in a data file part of it."""
    taken, put = [], []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, old, new,
                                                       autojunk=False).get_opcodes():
        if tag != "equal":
            taken += [line for i, line in enumerate(old[i1:i2], i1)
                      if i not in skip_old and (blank or line.strip())]
            put += [line for j, line in enumerate(new[j1:j2], j1)
                    if j not in skip_new and (blank or line.strip())]
    return taken, put


def renamed_only(old_path: str, old_text: str, new_path: str, new_text: str, renames) -> str:
    """Why the change from *old_text* to *new_text* is more than the moved
    files' new names, or "" when it isn't. *renames* is three renamers: of
    every name, of the written ones only (written()), and of a loaded
    module's whole name."""
    every, dotted, loaded = renames
    python = new_path.endswith(".py")
    skip_old = skip_new = set()
    if python:
        try:
            old_tree, new_tree = ast.parse(old_text), ast.parse(new_text)
        except SyntaxError as error:
            return f"isn't Python that parses ({error.msg}, line {error.lineno})"
        old_loads, old_binds, skip_old = _imports(old_tree, old_path)
        new_loads, new_binds, skip_new = _imports(new_tree, new_path)
        if collections.Counter(map(loaded, old_loads.elements())) != new_loads:
            return "its imports load other modules than before"
        if not new_binds <= old_binds | set(map(every, old_binds)):
            return "its imports bind new names"
        if not _same_code(old_tree, old_path, new_tree, new_path, renames):
            return "changes more than the moved files' names in its code"
    taken, put = _changed_lines(old_text.splitlines(), new_text.splitlines(), skip_old, skip_new,
                                blank=not python)
    # A plain name may follow its module in Python's comments; in a data
    # file only a written name or path ("tuxtalk.garden_beds", "garden_beds.py").
    allowed = (every, dotted) if python else (dotted,)
    if len(taken) != len(put) or any(new not in {rename(old) for rename in allowed}
                                     for old, new in zip(taken, put, strict=True)):
        return "changes more than the moved files' names"
    return ""


def _defines_main(text: str) -> bool:
    """Whether the module *text* has a main() of its own."""
    try:
        body = ast.parse(text).body
    except SyntaxError:
        return False
    return any(isinstance(node, ast.FunctionDef) and node.name == "main" for node in body)


def scaffold_problem(path: str, text: str, moved_in: set, new_text) -> str:
    """Why the new *path*, a folder's __init__.py or __main__.py, is more
    than it may be, or "": __init__.py a docstring; __main__.py also
    `from <the folder>.X import main` and `main()`, X one of *moved_in* (the
    modules the commit moved into the folder) with a main of its own
    (*new_text(path)*)."""
    if not moved_in:
        return "is new in a folder nothing moved into"
    try:
        body = ast.parse(text).body
    except SyntaxError as error:
        return f"isn't Python that parses ({error.msg}, line {error.lineno})"
    value = body and getattr(body[0], "value", None)
    if isinstance(value, ast.Constant) and isinstance(value.value, str):
        body = body[1:]
    if path.endswith("__init__.py"):
        return f"is new and holds more than a docstring (line {body[0].lineno})" if body else ""
    folder = os.path.dirname(path)
    imports, call = (body + [None, None])[:2] if len(body) <= 2 else (None, None)
    value = getattr(call, "value", None)
    package, _, module = (getattr(imports, "module", None) or "").rpartition(".")
    if (isinstance(imports, ast.ImportFrom) and not imports.level
            and package == module_name(folder) and module in moved_in
            and [(a.name, a.asname) for a in imports.names] == [("main", None)]
            and isinstance(call, ast.Expr) and isinstance(value, ast.Call)
            and isinstance(value.func, ast.Name) and value.func.id == "main"
            and not (value.args or value.keywords)
            and _defines_main(new_text(f"{folder}/{module}.py"))):
        return ""
    return "is new and isn't a docstring, a moved module's main imported, and main()"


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
            folder = os.path.dirname(new)
            moved_in = {os.path.basename(moved)[:-3] for _, moved in renames
                        if os.path.dirname(moved) == folder and moved.endswith(".py")}
            why = scaffold_problem(new, new_text(new), moved_in, new_text)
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
        modes = changed_modes(base)
        if modes:
            return (f"It is marked Moves-only, but {modes[0]} changes its file mode"
                    + (f", and {len(modes) - 1} more" if len(modes) > 1 else "") + "."), ""
        return moves_problem(found, lambda path: git("show", f"{base}:{path}"),
                             lambda path: git("show", f":{path}")), ""
    if len(found) > LIMIT:
        return "", (f"This commit holds {len(found)} files, past about {LIMIT}. Split it if it\n"
                    "can be split. One that only moves files may pass that: mark it with\n"
                    "a line Moves-only: yes, and this check confirms it.")
    return "", ""
