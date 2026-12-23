"""Move modules of src/tuxtalk, or their test files, into a folder: one
moves-only commit's worth of changes, left staged for review. It renames
the files with git mv, gives a new folder its __init__.py, rewrites every
import of them, and every dotted name and path that names them
(patch targets, logger names, the gate's and ruff's baselines, pyproject,
the docs for developers). Code keeps the names it used: a module whose
name loses its folder's prefix (garden_beds.py -> garden/beds.py) is
imported "as garden_beds". A module moved into a folder of its own name
(garden.py -> garden/garden.py) leaves the folder a __main__.py, so
`python -m tuxtalk.garden` still starts it. (The examples' names are made
up: a real module's would be rewritten when it moves.)

Then it checks its work: no import or old name of a moved file is left
(code in strings, such as a test's `python -c` program, included), no
line is pushed past 100 characters, the commit hook's moves-only check
passes on what it staged, and every changed module imports in a fresh
Python. It commits nothing. Run it in a scratch clone first: what it
reports, and what the full suite then finds, is fixed in commits before
the move.

    python3 scripts/move_modules.py wake --doc "Wake words (Labs)." wake_words wake_spotter
    python3 scripts/move_modules.py wake --tests test_wake_words test_wake_spotter
"""
import argparse
import ast
import keyword
import os
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

# The commit hook's renamer and moves-only check, shared so the two agree.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / ".githooks"))
import commit_size  # noqa: E402

SRC = "src/tuxtalk"
# Records of what was, whose old names stay as written.
HISTORY = ("CHANGELOG.md", "CODE_HEALTH.md", "CODE_HEALTH_GRADES.md", "docs/")
LINE = 100
# The one program body a namesake's __main__.py is written for.
MAIN = "main()"


def git(*args) -> str:
    """What git prints, or SystemExit with what git said was wrong."""
    run = subprocess.run(["git", *args], capture_output=True, text=True, check=False)
    if run.returncode:
        raise SystemExit(f"git {args[0]}: {run.stderr.strip()}")
    return run.stdout


def new_name(folder: str, name: str) -> str:
    """*name* in *folder*: without the folder's prefix (garden_beds -> beds)
    unless that leaves no name, one of Python's own modules, or the name of
    something the folder already holds (a folder of pages beside the code)."""
    short = name.removeprefix(folder + "_")
    if short == name or not short.isidentifier() or keyword.iskeyword(short):
        return name
    taken = short in sys.stdlib_module_names or os.path.exists(f"{SRC}/{folder}/{short}")
    return name if taken else short


def plan(folder: str, names: list, tests: bool) -> list:
    """[(old path, new path)] for *names*, or SystemExit saying why not."""
    if (not folder.isidentifier() or keyword.iskeyword(folder)
            or folder in sys.stdlib_module_names):
        raise SystemExit(f"{folder}: a folder needs a name that isn't one of Python's modules"
                         " or words")
    if os.path.exists(f"{SRC}/{folder}.py") and folder not in names and not tests:
        raise SystemExit(f"{folder}.py would share its name with the folder: move it in too")
    tracked = set(git("ls-files").split())
    moves = []
    for name in names:
        if tests:
            old, new = f"tests/{name}.py", f"tests/{folder}/{name}.py"
        else:
            old, new = f"{SRC}/{name}.py", f"{SRC}/{folder}/{new_name(folder, name)}.py"
        if old not in tracked:
            raise SystemExit(f"{old} isn't a file git keeps")
        if tests and finds_files_from_its_place(Path(old).read_text(encoding="utf-8")):
            raise SystemExit(f"{old} finds files from its own place, which moves with it: "
                             "use tests/places.py")
        if os.path.exists(new) or new in (n for _, n in moves):
            raise SystemExit(f"{new} is taken")
        if name == folder and not tests and _main_block(old) not in (None, MAIN):
            raise SystemExit(f"{old} runs more than main() as a program: write its "
                             "__main__.py by hand")
        if name == folder and not tests and os.path.exists(f"{SRC}/{folder}/__main__.py"):
            raise SystemExit(f"{SRC}/{folder}/__main__.py is taken")
        moves.append((old, new))
    return moves


def finds_files_from_its_place(text: str) -> bool:
    """Whether code names its own __file__; another module's (x.__file__) is
    where that module is, wherever the code moves."""
    return any(isinstance(node, ast.Name) and node.id == "__file__"
               for node in ast.walk(ast.parse(text)))


def _main_block(path: str):
    """The source of what *path* runs as a program, its `if __name__ ==
    "__main__":` body (the whole statement when it has an else), or None.
    Any other test of __name__ is code of its own, run on import too."""
    text = Path(path).read_text(encoding="utf-8")
    for node in ast.parse(text).body:
        test = node.test if isinstance(node, ast.If) else None
        if not (isinstance(test, ast.Compare) and isinstance(test.left, ast.Name)
                and test.left.id == "__name__"):
            continue
        only_main = ([type(op) for op in test.ops] == [ast.Eq]
                     and isinstance(test.comparators[0], ast.Constant)
                     and test.comparators[0].value == "__main__")
        if not only_main or node.orelse:
            return ast.get_source_segment(text, node)
        return "\n".join(ast.get_source_segment(text, line) for line in node.body)
    return None


def _namesake(old: str, new: str) -> bool:
    """Whether the module at *old* moves into a folder of its own name."""
    return commit_size.namesake(commit_size.module_name(old), commit_size.module_name(new))


def _package(path: str):
    """The package a file under src/ is in (tuxtalk.garden), or None."""
    return commit_size.module_name(os.path.dirname(path)) if path.startswith(SRC) else None


def _base(node, package) -> str:
    """The module an ImportFrom reads from, absolute."""
    if not node.level:
        return node.module
    parts = package.split(".")[:len(package.split(".")) - node.level + 1]
    return ".".join(parts + ([node.module] if node.module else []))


def _regroup(base: str, aliases: list, moved: dict) -> list:
    """[(module, [(name, as name)])] that load what `from *base* import
    *aliases*` did, the moved modules by their new names, each module once."""
    groups = {}
    for alias in aliases:
        target = moved.get(f"{base}.{alias.name}")
        if target:
            module, _, name = target.rpartition(".")
            asname = alias.asname or (alias.name if name != alias.name else None)
        else:
            module, name, asname = moved.get(base, base), alias.name, alias.asname
        groups.setdefault(module, []).append((name, asname))
    return list(groups.items())


def _statement(module: str, names: list, package, indent: str, vertical: bool,
               reserve: int = 0) -> str:
    """`from module import names` as written from *package*: relative inside
    the same folder, in full between folders. Wrapped at LINE, leaving
    *reserve* columns on the first line for a comment, or a name a line when
    the statement it replaces was written so."""
    sibling = (package and module.rpartition(".")[0] == package
               and not os.path.isdir(module.replace(".", "/").replace("tuxtalk", SRC, 1)))
    head = ("from . import " if module == package else
            f"from .{module.rpartition('.')[2]} import " if sibling else f"from {module} import ")
    parts = [f"{name} as {asname}" if asname else name for name, asname in names]
    if vertical and len(parts) > 1:
        return head + "(\n" + "".join(f"{indent}    {part},\n" for part in parts) + indent + ")"
    if len(indent + head + ", ".join(parts)) + reserve <= LINE:
        return head + ", ".join(parts)
    lines, line = [], head + "("
    for part in parts:
        limit = LINE if lines else LINE - reserve
        if len(indent + line + part) + 2 > limit and not line.endswith("("):
            lines.append(line.rstrip())
            line = " " * len(head + "(")
        line += part + ", "
    return f"\n{indent}".join(lines + [line[:-2] + ")"])


def rewrite_imports(text: str, old_path: str, new_path: str, moved: dict) -> str:
    """*text* with each `from ... import` that reads a moved module, or that
    is relative in a file that moved, written for the file's new place."""
    old_package, new_package = _package(old_path), _package(new_path)
    lines = text.split("\n")      # as ast counts lines: not at form feeds
    starts = [0]
    for line in lines:
        starts.append(starts[-1] + len(line) + 1)

    def offset(row, column):        # ast counts columns in UTF-8 bytes
        return starts[row - 1] + len(lines[row - 1].encode()[:column].decode())

    edits = []
    for node in ast.walk(ast.parse(text)):
        if not isinstance(node, ast.ImportFrom) or (node.level and not old_package):
            continue
        base = _base(node, old_package)
        groups = _regroup(base, node.names, moved)
        unchanged = groups == [(base, [(a.name, a.asname) for a in node.names])]
        if unchanged and not (node.level and old_path != new_path):
            continue
        indent = lines[node.lineno - 1][:node.col_offset]
        vertical = lines[node.lineno - 1].rstrip().endswith("import (")
        # A lazy import split in two keeps its reason on each line: the gate counts it.
        comment = lines[node.end_lineno - 1][node.end_col_offset:].strip()
        keep = f"  {comment}" if comment.startswith("#") else ""
        # A comment inside the brackets (a noqa, a reason) stays, on the first line.
        inner = " ".join(line.partition("#")[2].strip()
                         for line in lines[node.lineno - 1:node.end_lineno - 1] if "#" in line)
        inner = f"  # {inner}" if inner else ""
        written = f"{keep}\n{indent}".join(
            _statement(module, names, new_package, indent, vertical, len(inner) if i == 0 else 0)
            for i, (module, names) in enumerate(groups))
        first, _, rest = written.partition("\n")
        written = first + inner + (f"\n{rest}" if rest else "")
        edits.append((offset(node.lineno, node.col_offset),
                      offset(node.end_lineno, node.end_col_offset), written))
    for start, end, written in sorted(edits, reverse=True):
        text = text[:start] + written + text[end:]
    return text


def _text_files() -> list:
    """The tracked files whose names of moved files are kept up to date:
    all but the records of what was, and files that aren't text."""
    found = []
    for path in git("ls-files").splitlines():
        if path.startswith(HISTORY) and not path.startswith("docs/design/"):
            continue
        try:
            text = Path(path).read_text(encoding="utf-8")
        except (UnicodeDecodeError, IsADirectoryError, FileNotFoundError):
            continue
        if "\0" not in text:
            found.append((path, text))
    return found


def move(moves: list, doc) -> list:
    """Do *moves*: git mv, the folder's __init__.py, every name and import
    rewritten, a namesake's __main__.py. The files changed, each once."""
    folder = os.path.dirname(moves[0][1])
    if folder.startswith(SRC) and not os.path.exists(f"{folder}/__init__.py"):
        if not doc:
            raise SystemExit(f"{folder} has no __init__.py: give its one-line docstring with --doc")
        os.makedirs(folder, exist_ok=True)
        Path(folder, "__init__.py").write_text(f'"""{doc}"""\n', encoding="utf-8")
        git("add", f"{folder}/__init__.py")
    for old, new in moves:
        os.makedirs(os.path.dirname(new), exist_ok=True)
        git("mv", old, new)
    names = commit_size.new_names(moves)
    moved = {old: new for old, new in names.items() if old.startswith("tuxtalk.")}
    rename = commit_size.renamer(commit_size.written(names))
    was = {new: old for old, new in moves}
    changed = []
    for path, text in _text_files():
        new_text = rename(text)
        if path.endswith(".py"):
            new_text = rewrite_imports(new_text, was.get(path, path), path, moved)
        if new_text != text:
            Path(path).write_text(new_text, encoding="utf-8")
            changed.append(path)
    # After the renames, which would rename the names it writes once more.
    for old, new in moves:
        if _namesake(old, new) and _main_block(new):
            module, package = Path(new).stem, commit_size.module_name(folder)
            # "x": plan() found no __main__.py there; never write over one.
            with open(Path(folder, "__main__.py"), "x", encoding="utf-8") as f:
                f.write(f'"""python -m {package}: the {module} module\'s main()."""\n'
                        f"from .{module} import main\n\nmain()\n")
            changed.append(f"{folder}/__main__.py")
    if changed:
        git("add", *changed)
    return changed


def _old_imports(tree, package, old_modules: set) -> list:
    """The lines of *tree* whose imports still load a moved module by its
    old name. A namesake's old name is its folder's now: importing a module
    of that folder from it is the new name."""
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            hit = any(alias.name in old_modules for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and (package or not node.level):
            reads = _base(node, package)
            folder = reads.replace("tuxtalk", SRC, 1).replace(".", "/")
            hit = any(f"{reads}.{alias.name}" in old_modules or reads in old_modules
                      and not os.path.exists(f"{folder}/{alias.name}.py")
                      for alias in node.names)
        else:
            hit = False
        if hit:
            found.append(node.lineno)
    return found


def _code_in_strings(tree):
    """(line, tree) for each string in *tree* that is Python code with an
    import in it, such as a test's `python -c` program."""
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) \
                and "import " in node.value:
            try:
                yield node.lineno, ast.parse(textwrap.dedent(node.value))
            except SyntaxError:
                continue


def leftovers(moves: list) -> list:
    """Imports that still read a moved module by its old name, and old
    dotted names or paths still written somewhere: "path:line what"."""
    names = commit_size.new_names(moves)
    old_modules = {old for old in names if old.startswith("tuxtalk.")}
    written = commit_size.written(names)
    old_names = commit_size.name_pattern(written)
    # A namesake's old path ends its new one (garden.py, garden/garden.py).
    new_names = commit_size.name_pattern({new: new for new in written.values()})
    found = []
    for path, text in _text_files():
        if path.endswith(".py"):
            tree = ast.parse(text)
            found += [f"{path}:{line} still imports a moved module by its old name"
                      for line in _old_imports(tree, _package(path), old_modules)]
            found += [f"{path}:{line} has code in a string that imports a moved module; "
                      "before the move, write it import tuxtalk.name as name, which follows"
                      for line, code in _code_in_strings(tree)
                      if _old_imports(code, None, old_modules)]
        for number, line in enumerate(text.split("\n"), 1) if old_names.search(text) else ():
            spans = [hit.span() for hit in new_names.finditer(line)]
            found += [f"{path}:{number} still names {hit.group(0)}"
                      for hit in old_names.finditer(line)
                      if not any(start <= hit.start() and hit.end() <= end
                                 for start, end in spans)]
    return found


def long_lines(moves: list, changed: list) -> list:
    """Lines of Python the move pushed past LINE characters."""
    was = {new: old for old, new in moves}
    rename = commit_size.renamer(commit_size.written(commit_size.new_names(moves)))
    at_head = set(git("ls-tree", "-r", "--name-only", "HEAD").split())
    found = []
    for path in changed:
        old = was.get(path, path)
        if path.endswith(".py") and old in at_head:
            before = {rename(line) for line in git("show", f"HEAD:{old}").splitlines()
                      if len(line) > LINE}
            found += [f"{path}:{number} is now over {LINE} characters; shorten it before the move"
                      for number, line in enumerate(Path(path).read_text(encoding="utf-8")
                                                    .splitlines(), 1)
                      if len(line) > LINE and line not in before]
    return found


def imports_fail(changed: list) -> str:
    """What a fresh Python says importing every changed module, or "".
    Not a __main__.py: importing it starts the program."""
    modules = [commit_size.module_name(path) for path in changed
               if path.startswith(SRC) and path.endswith(".py")
               and not path.endswith("/__main__.py")]
    with tempfile.TemporaryDirectory() as home:
        # A module that logs on import writes to a home of its own, not the user's.
        env = {**os.environ, "HOME": home, "XDG_CONFIG_HOME": home, "XDG_DATA_HOME": home,
               "XDG_CACHE_HOME": home,
               # An empty part would put the current folder on the path.
               "PYTHONPATH": os.pathsep.join(filter(None, ["src", os.environ.get("PYTHONPATH")]))}
        run = subprocess.run([sys.executable, "-c",
                              "import importlib, sys\n"
                              "for module in sys.argv[1:]: importlib.import_module(module)",
                              *modules], capture_output=True, text=True, check=False, env=env)
    if not run.returncode:
        return ""
    return (run.stderr.strip().splitlines() or [f"exit status {run.returncode}"])[-1]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("folder")
    parser.add_argument("names", nargs="+", help="modules, or with --tests test files")
    parser.add_argument("--tests", action="store_true", help="move test files to tests/FOLDER")
    parser.add_argument("--doc", help="a new folder's one-line docstring")
    args = parser.parse_args(argv)
    if args.doc and len(f'"""{args.doc}"""') > LINE:
        raise SystemExit(f"--doc: a line of at most {LINE - 6} characters")
    os.chdir(git("rev-parse", "--show-toplevel").strip())
    if git("status", "--porcelain", "--untracked-files=no"):
        raise SystemExit("Commit or set aside what's changed first: a move needs a clean tree")
    moves = plan(args.folder, args.names, args.tests)
    changed = move(moves, args.doc)
    touched = list(dict.fromkeys(changed + [new for _, new in moves]))
    problems = leftovers(moves) + long_lines(moves, touched)
    problems.append(commit_size.moves_problem(
        commit_size.changes("HEAD"), lambda path: git("show", f"HEAD:{path}"),
        lambda path: git("show", f":{path}")))
    problems.append(imports_fail(touched))
    problems = [problem for problem in problems if problem]
    if problems:
        print("The move is staged but needs looking at:\n" + "\n".join(problems), file=sys.stderr)
        return 1
    print(f"Moved {len(moves)} files and rewrote {len(changed)} others, all staged.\n"
          "Run the full suite, then commit with a line Moves-only: yes.")
    for old, new in moves:
        if _namesake(old, new) and _main_block(new):
            print(f"Then, in a commit of its own, delete {new}'s `if __name__ ==` block:\n"
                  "the folder's __main__.py runs main() now.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
