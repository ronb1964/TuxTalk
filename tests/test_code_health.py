"""TuxTalk's code stays small, simple, documented and honest about its errors.

The 2026-10-12 audit noted three huge files and nothing came of it: the
reviews read only each change, and a change shows the lines it adds, never
how long the file has grown. By 0.18 app.py was 5,900 lines. These tests
measure all of src/tuxtalk instead, subfolders included (CLAUDE.md, "Small
files and functions" and "Errors handled where they can happen").

New code meets the limits. What was over them when the rule came in is
listed in code_health_baseline.json, finding by finding, and may only go
down. A function or finding that moves to another file keeps its entry, so a
file can be split by moving code.

Some patterns are counted across all of src/tuxtalk instead, as totals that
may only go down: catch-all excepts, global statements, imports inside
functions that don't say why on their line, long docstrings, and functions in
different files that are near copies. A total doesn't care which file the
code is in, so moving code never trips it. The modules caught in import
cycles are listed by file instead, so a module new to one fails even while
others leave theirs.

After an improvement, lower the baseline:

    CODE_HEALTH_UPDATE=1 PYTHONPATH=src:/usr/lib64/python3.14/site-packages:\\
        /usr/lib/python3.14/site-packages .venv/bin/python -m pytest tests/test_code_health.py

It never raises a number. Raising one by hand needs Ron's OK first.
"""
import ast
import collections
import difflib
import functools
import io
import itertools
import json
import os
import re
import tokenize
from places import ROOT, SRC, TESTS

BASELINE = TESTS / "code_health_baseline.json"

FILE_LINES = 1500
# Past this a file is split before new code goes in, never trimmed to fit.
FILE_SPLIT_AT = FILE_LINES - 100
# Files that can't be split, each with its own limit and the reason. A new
# entry, or a higher limit, needs Ron's OK first.
SINGLE_FILES = {
    "hotkeys/hotkey_helper.py": (1500, "installed alone as the tuxtalk-hotkeys system service, "
                               "it can import nothing from TuxTalk"),
}
FUNCTION_LINES = 100
FUNCTION_DECISIONS = 15     # decision points, close to McCabe complexity
LINE_LENGTH = 100           # pyproject.toml's ruff line-length
DOCSTRING_FROM = 15         # lines: a function or class this long says what it's for
FUNCTION_DOCSTRING_LINES = 12
MODULE_DOCSTRING_LINES = 30
DUPLICATE_FROM = 6          # lines of a function's body, its docstring left out
DUPLICATE_ALIKE = 0.85      # difflib's ratio between two bodies

_DECISIONS = (ast.If, ast.For, ast.AsyncFor, ast.While, ast.IfExp, ast.ExceptHandler,
              ast.comprehension, ast.match_case)
_SCOPES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)
_BROAD = {"Exception", "BaseException"}
# A level that is kept: logger.py writes INFO and up, so debug() records nothing.
_KEPT_LEVELS = {"info", "warning", "error", "exception", "critical"}
_LOGGERS = re.compile(r"(^|_)(log|logger|logging)$", re.I)
# Who asked and when is history, for the commit message. A date inside a link
# is a reference, not history, so links are left out.
_LINK = re.compile(r"\w+://\S+")
_DATED = re.compile(r"\b20\d\d-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])\b|\bRon\b")


def _inside(node):
    """Child nodes of *node*, not entering functions, classes or lambdas
    defined in it: their code runs elsewhere."""
    todo = list(ast.iter_child_nodes(node))
    while todo:
        child = todo.pop()
        yield child
        if not isinstance(child, _SCOPES):
            todo.extend(ast.iter_child_nodes(child))


def _decisions(func):
    count = 1
    for node in _inside(func):
        if isinstance(node, _DECISIONS):
            count += 1 + (len(node.ifs) if isinstance(node, ast.comprehension) else 0)
        elif isinstance(node, ast.BoolOp):
            count += len(node.values) - 1
    return count


def _scopes(tree):
    """[(qualified name, node)] for every function and class, nested ones
    included; a name used twice in one scope gets #2, #3..."""
    found, seen = [], set()

    def visit(node, prefix):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                name, n = f"{prefix}{child.name}", 2
                while name in seen:
                    name, n = f"{prefix}{child.name}#{n}", n + 1
                seen.add(name)
                found.append((name, child))
                visit(child, f"{name}.")
            else:
                visit(child, prefix)
    visit(tree, "")
    return found


def _is_broad(caught):
    if caught is None:
        return True
    if isinstance(caught, ast.Tuple):
        return any(_is_broad(c) for c in caught.elts)
    name = caught.attr if isinstance(caught, ast.Attribute) else getattr(caught, "id", "")
    return name in _BROAD


def _logs_or_raises(handler):
    for node in _inside(ast.Module(body=handler.body, type_ignores=[])):
        if isinstance(node, ast.Raise):
            return True
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr in _KEPT_LEVELS):
            owner = node.func.value
            owner = owner.attr if isinstance(owner, ast.Attribute) else getattr(owner, "id", "")
            if _LOGGERS.search(owner):
                return True
    return False


def measure_file(text):
    """(lines, {function: {"lines", "decisions"}}, {symbol::rule: count}) for
    one file's source. A finding's symbol is the function or class it is in,
    or <module>."""
    tree = ast.parse(text)
    scopes = _scopes(tree)
    spans = sorted(((n.lineno, n.end_lineno, q) for q, n in scopes), key=lambda s: s[1] - s[0])

    def symbol(line):
        return next((q for start, end, q in spans if start <= line <= end), "<module>")

    findings = {}

    def add(line, rule, sym=None):
        key = f"{sym or symbol(line)}::{rule}"
        findings[key] = findings.get(key, 0) + 1

    for number, line in enumerate(text.splitlines(), 1):
        if len(line) > LINE_LENGTH:
            add(number, "long_line")
    for node in ast.walk(tree):
        if isinstance(node, ast.ExceptHandler) and _is_broad(node.type) \
                and not _logs_or_raises(node):
            add(node.lineno, "swallowed_error")
    for tok in tokenize.generate_tokens(io.StringIO(text).readline):
        if tok.type == tokenize.COMMENT and _DATED.search(_LINK.sub("", tok.string)):
            add(tok.start[0], "dated_comment")
    # Docstrings too: a name or a date there tells history just as a comment does.
    for node in [tree] + [n for _, n in scopes]:
        doc = ast.get_docstring(node)
        if doc and _DATED.search(_LINK.sub("", doc)):
            add(node.body[0].lineno, "dated_comment")
    if ast.get_docstring(tree) is None:
        add(1, "undocumented", "<module>")
    functions = {}
    for name, node in scopes:
        length = node.end_lineno - node.lineno + 1
        if length >= DOCSTRING_FROM and ast.get_docstring(node) is None:
            add(node.lineno, "undocumented", name)
        if not isinstance(node, ast.ClassDef):
            functions[name] = {"lines": length, "decisions": _decisions(node)}
    return len(text.splitlines()), functions, findings


def measure(src=SRC):
    """{"files": {path: lines}, "functions": {path::name: {...}},
    "findings": {path::symbol::rule: count}}, paths relative to *src*."""
    files, functions, findings = {}, {}, {}
    for path in sorted(src.rglob("*.py")):
        rel = path.relative_to(src).as_posix()
        lines, funcs, found = measure_file(path.read_text(encoding="utf-8"))
        files[rel] = lines
        functions.update({f"{rel}::{name}": m for name, m in funcs.items()})
        findings.update({f"{rel}::{key}": n for key, n in found.items()})
    return {"files": files, "functions": functions, "findings": findings}


# --- the totals that may only go down -------------------------------------------------

# What each counted pattern is, and what to do instead, for the failure message.
COUNTED = {
    "broad_except": "catch-all excepts (Exception, BaseException or bare): catch the "
                    "errors that can happen there",
    "global": "global statements: keep the state in an object, or pass it",
    "import_inside": "imports inside functions with no reason on their line: import at "
                     "the top of the file, or say why on the import's line",
    "long_function_docstring": f"function docstrings over {FUNCTION_DOCSTRING_LINES} lines: "
                               "a few lines on what it does; the reasoning goes in "
                               "docs/design/ or the commit",
    "long_module_docstring": f"module docstrings over {MODULE_DOCSTRING_LINES} lines: its "
                             "job; the design essay goes in docs/design/",
    "near_duplicate": "pairs of functions in different files that are near copies: share "
                      "the common part",
}
_FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)


def _docstring_lines(node):
    """How many lines *node*'s docstring takes, 0 without one."""
    first = node.body[0] if node.body else None
    if (isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant)
            and isinstance(first.value.value, str)):
        return first.end_lineno - first.lineno + 1
    return 0


def _commented_lines(text):
    """The numbers of the lines of *text* that hold a comment."""
    return {tok.start[0] for tok in tokenize.generate_tokens(io.StringIO(text).readline)
            if tok.type == tokenize.COMMENT}


def count_file(text):
    """{pattern: count} for one file's source, the patterns COUNTED names
    that are found in a single file."""
    tree = ast.parse(text)
    commented = _commented_lines(text)
    found = collections.Counter()
    if _docstring_lines(tree) > MODULE_DOCSTRING_LINES:
        found["long_module_docstring"] += 1
    in_functions = set()
    for node in ast.walk(tree):
        if isinstance(node, _FUNCTIONS):
            if _docstring_lines(node) > FUNCTION_DOCSTRING_LINES:
                found["long_function_docstring"] += 1
            in_functions.update(n for n in ast.walk(node) if isinstance(n, (ast.Import,
                                                                             ast.ImportFrom)))
        elif isinstance(node, ast.ExceptHandler) and _is_broad(node.type):
            found["broad_except"] += 1
        elif isinstance(node, ast.Global):
            found["global"] += 1
    found["import_inside"] = sum(
        1 for node in in_functions
        if not commented & set(range(node.lineno, node.end_lineno + 1)))
    return found


def _module_name(rel):
    """("engine", False) for service/engine.py, ("ui", True) for ui/__init__.py: the
    dotted name inside the package, and whether it is a package's own file."""
    parts = rel[:-len(".py")].split("/")
    if parts[-1] == "__init__":
        return ".".join(parts[:-1]) or "__init__", True
    return ".".join(parts), False


def _imports(tree, name, is_package, modules):
    """The modules of *modules* that *tree*, the module *name*, imports
    anywhere in it, functions included."""
    package = [] if name == "__init__" else name.split(".")[:None if is_package else -1]
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            targets = [a.name.removeprefix("tuxtalk.") for a in node.names
                       if a.name.startswith("tuxtalk.")]
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = package[:len(package) - node.level + 1] + (
                    node.module.split(".") if node.module else [])
            elif node.module == "tuxtalk" or (node.module or "").startswith("tuxtalk."):
                base = node.module.split(".")[1:]
            else:
                continue
            targets = [".".join(base + [a.name]) for a in node.names] + [".".join(base)]
        else:
            continue
        yield from (t for t in targets if t in modules and t != name)


def _in_cycles(graph):
    """The modules of *graph* ({module: modules it imports}) that a chain of
    imports leads back to."""
    caught = set()
    for start, imported in graph.items():
        seen, todo = set(), list(imported)
        while todo:
            module = todo.pop()
            if module == start:
                caught.add(start)
                break
            if module not in seen:
                seen.add(module)
                todo.extend(graph.get(module, ()))
    return caught


def _body_text(func):
    """*func*'s body as code, its docstring and comments left out, or None
    when it is shorter than DUPLICATE_FROM lines."""
    body = func.body[1:] if _docstring_lines(func) else func.body
    if not body or body[-1].end_lineno - body[0].lineno + 1 < DUPLICATE_FROM:
        return None
    return "\n".join(ast.unparse(statement) for statement in body)


def near_duplicates(bodies):
    """[(a, b)] of the names in *bodies* ({"file.py::name": body text}) whose
    bodies are DUPLICATE_ALIKE or more alike, in different files. Only pairs
    that share half their five-token runs are compared, so it stays fast."""
    names = list(bodies)
    runs, holders = [], collections.defaultdict(list)
    for i, name in enumerate(names):
        tokens = re.findall(r"\w+|[^\w\s]", bodies[name])
        mine = {tuple(tokens[j:j + 5]) for j in range(max(1, len(tokens) - 4))}
        runs.append(mine)
        for run in mine:
            holders[run].append(i)
    shared = collections.Counter()
    for held in holders.values():
        if len(held) <= 40:                 # boilerplate every other function has
            shared.update(itertools.combinations(held, 2))
    pairs = []
    for (i, j), n in shared.items():
        a, b = names[i], names[j]
        if (a.split("::")[0] != b.split("::")[0]
                and n >= min(len(runs[i]), len(runs[j])) / 2
                and difflib.SequenceMatcher(None, bodies[a], bodies[b],
                                            autojunk=False).ratio() >= DUPLICATE_ALIKE):
            pairs.append(tuple(sorted((a, b))))
    return sorted(pairs)


def count(src=SRC):
    """({pattern: total} over every file under *src*, {"near_duplicate":
    pairs for the failure message, "import_cycle": the files of the modules
    caught in import cycles})."""
    totals = collections.Counter({pattern: 0 for pattern in COUNTED})
    trees = {}
    for path in sorted(src.rglob("*.py")):
        rel = path.relative_to(src).as_posix()
        text = path.read_text(encoding="utf-8")
        totals.update(count_file(text))
        trees[rel] = ast.parse(text)
    names = {rel: _module_name(rel) for rel in trees}
    modules = {name for name, _ in names.values()}
    graph = {names[rel][0]: set(_imports(tree, *names[rel], modules))
             for rel, tree in trees.items()}
    bodies = {}
    for rel, tree in trees.items():
        for node in ast.walk(tree):
            if isinstance(node, _FUNCTIONS) and (body := _body_text(node)) is not None:
                bodies[f"{rel}::{node.name}#{node.lineno}"] = body
    pairs = near_duplicates(bodies)
    totals["near_duplicate"] = len(pairs)
    in_cycles = _in_cycles(graph)
    return dict(totals), {"near_duplicate": pairs,
                          "import_cycle": sorted(rel for rel, (name, _) in names.items()
                                                 if name in in_cycles)}


@functools.cache
def _counted_now():
    return count()


def count_problems(now, allowed, detail):
    """What is counted more often than *allowed*, worded for the person who
    has to fix it."""
    found = []
    for pattern, n in sorted(now.items()):
        limit = allowed.get(pattern, 0)
        if n > limit:
            shown = detail.get(pattern)
            found.append(f"{n} {COUNTED[pattern]} (at most {limit} allowed)"
                         + (f": {shown}" if shown else ""))
    return found


def cycle_problems(now, listed):
    """The files of *now*, modules caught in import cycles, that *listed*
    (the baseline's list) doesn't name, worded for the person who has to
    fix them."""
    return [f"{path} is caught in an import cycle: its imports lead back to it; "
            "untangle the layers" for path in sorted(set(now) - set(listed))]


FUNCTION_LIMITS = {"lines": FUNCTION_LINES, "decisions": FUNCTION_DECISIONS}


def _rest(key):
    """A key without its file: what stays the same when code moves. A file's
    own key keeps its name, so prefs/prefs.py moved into a folder is the same file."""
    path, _, rest = key.partition("::")
    return rest or path.rsplit("/", 1)[-1]


def _moves(baseline_keys, now_keys):
    """{new key: old key} for entries whose code moved to another file: the
    old key is gone, and exactly one new key has the same rest."""
    gone = [k for k in baseline_keys if k not in now_keys]
    new = [k for k in now_keys if k not in baseline_keys]
    moved = {}
    for old in gone:
        same = [k for k in new if _rest(k) == _rest(old)]
        if len(same) == 1:
            moved[same[0]] = old
    return moved


def _allowance(kind, key, baseline, now):
    entries = baseline[kind]
    if key in entries:
        return entries[key]
    old = _moves(entries, now[kind]).get(key)
    return entries.get(old)


def problems(now, baseline):
    """What is over its limit, worded for the person who has to fix it."""
    found = []
    for path, lines in now["files"].items():
        if path in SINGLE_FILES:
            limit, why = SINGLE_FILES[path]
            if lines > limit:
                found.append(f"{path} is {lines} lines, at most {limit} allowed. It is one "
                             f"file ({why}): ask Ron for a higher limit, or install it as "
                             "a folder and split it; never trim it to fit")
            continue
        limit = _allowance("files", path, baseline, now) or FILE_SPLIT_AT
        if lines > limit:
            found.append(f"{path} is {lines} lines, at most {limit} allowed: split it "
                         f"(past {FILE_SPLIT_AT} lines a file is split before it grows)")
    for name, measured in now["functions"].items():
        allowed = {**FUNCTION_LIMITS, **(_allowance("functions", name, baseline, now) or {})}
        for what, value in measured.items():
            if value > allowed[what]:
                found.append(f"{name} has {value} {what}, at most {allowed[what]} allowed: "
                             "split the function")
    for key, count in now["findings"].items():
        allowed = _allowance("findings", key, baseline, now) or 0
        if count > allowed:
            found.append(f"{key}: {count}, at most {allowed} allowed")
    return found


def lowered(baseline, now):
    """The baseline with every number that went down lowered, entries that
    moved re-keyed to where the code is now, and numbers within the limit
    dropped. Never raises a number or adds an entry."""
    out = {"files": {}, "functions": {}, "findings": {}}
    for kind in out:
        moved = {old: new for new, old in _moves(baseline[kind], now[kind]).items()}
        for key, allowed in baseline[kind].items():
            where = key if key in now[kind] else moved.get(key)
            if where is None:
                continue                            # the code is gone
            measured = now[kind][where]
            if kind == "functions":
                kept = {m: min(v, measured[m]) for m, v in allowed.items()
                        if min(v, measured[m]) > FUNCTION_LIMITS[m]}
            else:
                kept = min(allowed, measured)
                if kept <= (FILE_SPLIT_AT if kind == "files" else 0):
                    kept = None
            if kept:
                out[kind][where] = kept
    return out


def _baseline():
    return json.loads(BASELINE.read_text(encoding="utf-8"))


@functools.cache
def _test_files():
    """{path: lines} of every file under tests/."""
    return measure(ROOT / "tests")["files"]


def lowered_test_files(allowed, now):
    """*allowed* ({path: lines} of test files past FILE_SPLIT_AT) lowered to
    *now*, files back under the mark or gone dropped."""
    return {path: min(n, now[path]) for path, n in allowed.items()
            if path in now and min(n, now[path]) > FILE_SPLIT_AT}


def lowered_all(baseline):
    """The whole baseline lowered to what is measured now: lowered() for
    files, functions and findings, then the counts, the modules in import
    cycles and the test files."""
    counts, detail = _counted_now()
    return {**lowered(baseline, measure()),
            "counts": {k: min(n, counts.get(k, 0)) for k, n in baseline["counts"].items()},
            "import_cycles": sorted(set(baseline["import_cycles"]) & set(detail["import_cycle"])),
            "test_files": lowered_test_files(baseline["test_files"], _test_files())}


def test_nothing_in_tuxtalk_is_bigger_or_messier_than_allowed():
    if os.environ.get("CODE_HEALTH_UPDATE") == "1":
        BASELINE.write_text(json.dumps(lowered_all(_baseline()), indent=1, sort_keys=True)
                            + "\n")
    found = problems(measure(), _baseline())
    assert not found, "\n".join(found) + (
        "\nCLAUDE.md, \"Small files and functions\": new code meets the limits, "
        "and old code's numbers may only go down.")


def test_the_counted_patterns_only_go_down():
    """Each total COUNTED names, over all of src/tuxtalk, may only go down
    (CLAUDE.md, "CODE A HUMAN REVIEWER WOULD RESPECT")."""
    now, detail = _counted_now()
    found = count_problems(now, _baseline()["counts"], detail)
    assert not found, "\n".join(found)


def test_no_module_joins_an_import_cycle():
    """A module new to an import cycle fails even when others have left
    theirs, so a new cycle can't hide behind a total that held."""
    _, detail = _counted_now()
    found = cycle_problems(detail["import_cycle"], _baseline()["import_cycles"])
    assert not found, "\n".join(found)


def test_the_baseline_keeps_up_with_every_improvement():
    """Once code gets better its number is lowered, so it can't quietly slip
    back: the ratchet only turns one way."""
    assert lowered_all(_baseline()) == _baseline(), (
        "Something improved or moved: lower the baseline with the command in "
        "this file's docstring and commit code_health_baseline.json")


def test_every_module_sets_up_its_logger_one_way():
    """`logger = setup_logger(__name__)`, never logging.getLogger or another
    name (CLAUDE.md, "Fit the file"). logger.py makes the loggers, and the
    rename migration may not open the log: it runs before its folder moves."""
    own_way = re.compile(r"^\s*(\w+) = (logging\.getLogger|setup_logger)\((.*)\)$", re.M)
    found = [f"{path.relative_to(SRC)}: {m.group(0).strip()}"
             for path in sorted(SRC.rglob("*.py"))
             if path.relative_to(SRC).as_posix() not in ("logger.py", "install/rename_migration.py")
             for m in own_way.finditer(path.read_text())
             if m.group(1, 2, 3) != ("logger", "setup_logger", "__name__")]
    assert not found, "\n".join(found)


def test_no_test_file_grows_near_the_file_limit():
    """tests/ keeps to the file limits too: past FILE_SPLIT_AT lines a test
    file is split before it grows. Its other measures (about 290 long lines
    and 240 missing docstrings) aren't held to yet: CODE_HEALTH.md, task 1."""
    allowed = _baseline()["test_files"]
    assert {path: n for path, n in _test_files().items()
            if n > min(FILE_LINES, allowed.get(path, FILE_SPLIT_AT))} == {}


# --- the measuring itself ------------------------------------------------------------

def _findings(source):
    return measure_file('"""A module."""\n' + source)[2]


def test_an_error_caught_and_dropped_is_a_finding():
    assert _findings("try:\n    x()\nexcept Exception:\n    pass\n") == \
        {"<module>::swallowed_error": 1}


def test_an_error_logged_where_it_is_kept_is_fine():
    assert _findings("try:\n    x()\nexcept Exception as e:\n    logger.warning(e)\n") == {}


def test_a_debug_message_does_not_count_as_keeping_the_error():
    """logger.py keeps INFO and up: a debug line records nothing."""
    assert _findings("try:\n    x()\nexcept Exception:\n    logger.debug('x')\n") == \
        {"<module>::swallowed_error": 1}


def test_a_broad_except_hidden_in_a_tuple_is_still_broad():
    assert _findings("try:\n    x()\nexcept (ValueError, Exception):\n    pass\n") == \
        {"<module>::swallowed_error": 1}


def test_a_raise_in_a_function_defined_in_the_handler_does_not_count():
    source = "try:\n    x()\nexcept Exception:\n    def later():\n        raise\n"
    assert _findings(source) == {"<module>::swallowed_error": 1}


def test_a_narrow_except_is_left_to_the_reviewers():
    assert _findings("try:\n    x()\nexcept OSError:\n    pass\n") == {}


def test_a_date_in_a_link_is_not_history():
    assert _findings("# see https://example.org/2026-10-23/spec\n") == {}
    assert _findings("# Ron, 2026-10-18: the box was confusing\n") == \
        {"<module>::dated_comment": 1}


def test_a_name_or_date_in_a_docstring_is_history_too():
    """The 0.19 review found six that only comments had been checked for."""
    assert _findings('def f():\n    """Opens the window.\n\n    Ron, 2026-10-18: it was slow."""\n') \
        == {"f::dated_comment": 1}
    assert _findings('def f():\n    """Counts per day, keyed by date (YYYY-MM-DD)."""\n') == {}


def test_a_long_function_without_a_docstring_is_a_finding_under_its_name():
    body = "".join(f"    x{i} = {i}\n" for i in range(DOCSTRING_FROM))
    assert _findings(f"def build():\n{body}") == {"build::undocumented": 1}


def test_a_subfolder_is_measured(tmp_path):
    (tmp_path / "ui").mkdir()
    (tmp_path / "ui" / "panel.py").write_text('"""Panel."""\n')
    assert measure(tmp_path)["files"] == {"ui/panel.py": 1}


def test_code_moved_to_another_file_keeps_its_allowance():
    baseline = {"files": {"app.py": 5000}, "functions": {"app.py::deliver": {"lines": 300}},
                "findings": {"app.py::deliver::swallowed_error": 2}}
    now = {"files": {"app.py": 4000, "service/delivery.py": 900},
           "functions": {"service/delivery.py::deliver": {"lines": 300, "decisions": 9}},
           "findings": {"service/delivery.py::deliver::swallowed_error": 2}}
    assert problems(now, baseline) == []
    assert lowered(baseline, now) == {
        "files": {"app.py": 4000}, "functions": {"service/delivery.py::deliver": {"lines": 300}},
        "findings": {"service/delivery.py::deliver::swallowed_error": 2}}


def test_the_ratchet_never_raises_a_number():
    baseline = {"files": {"app.py": 5000}, "functions": {}, "findings": {}}
    now = {"files": {"app.py": 5200}, "functions": {}, "findings": {}}
    assert lowered(baseline, now) == baseline
    assert problems(now, baseline) == [
        "app.py is 5200 lines, at most 5000 allowed: split it "
        f"(past {FILE_SPLIT_AT} lines a file is split before it grows)"]


def test_a_new_file_is_split_before_it_reaches_the_file_limit():
    empty = {"files": {}, "functions": {}, "findings": {}}
    assert problems({**empty, "files": {"new.py": FILE_SPLIT_AT}}, empty) == []
    assert problems({**empty, "files": {"new.py": FILE_SPLIT_AT + 1}}, empty) != []


def test_a_file_that_cannot_be_split_has_its_own_limit():
    empty = {"files": {}, "functions": {}, "findings": {}}
    limit, _ = SINGLE_FILES["hotkeys/hotkey_helper.py"]
    assert problems({**empty, "files": {"hotkeys/hotkey_helper.py": limit}}, empty) == []
    found = problems({**empty, "files": {"hotkeys/hotkey_helper.py": limit + 1}}, empty)
    assert len(found) == 1 and "ask Ron" in found[0]


def test_the_test_files_allowance_only_goes_down():
    allowed = {"a.py": 1500, "b.py": 1450, "gone.py": 1480}
    now = {"a.py": 1450, "b.py": 1300}
    assert lowered_test_files(allowed, now) == {"a.py": 1450}


# --- the counting itself ----------------------------------------------------------------

def _counted(source):
    return {k: n for k, n in count_file('"""A module."""\n' + source).items() if n}


def test_every_catch_all_except_is_counted_even_when_logged():
    source = ("try:\n    x()\nexcept Exception as e:\n    log.warning(e)\n"
              "try:\n    x()\nexcept:\n    raise\n"
              "try:\n    x()\nexcept (OSError, BaseException):\n    pass\n"
              "try:\n    x()\nexcept OSError:\n    pass\n")
    assert _counted(source) == {"broad_except": 3}


def test_a_global_statement_is_counted():
    assert _counted("def f():\n    global x\n    x = 1\n") == {"global": 1}


def test_an_import_inside_a_function_counts_unless_its_line_says_why():
    assert _counted("import os\n") == {}
    assert _counted("def f():\n    import os\n") == {"import_inside": 1}
    assert _counted("def f():\n    import gi  # GTK loads only when the window opens\n") \
        == {}
    assert _counted("def f():\n    from os import (\n        path,  # slow on first use\n"
                    "    )\n") == {}
    assert _counted("def f():\n    def g():\n        import os\n") == {"import_inside": 1}


def test_long_docstrings_are_counted():
    function_doc = "\n".join(["x"] * FUNCTION_DOCSTRING_LINES)
    assert _counted(f'def f():\n    """{function_doc}"""\n') == {}
    assert _counted(f'def f():\n    """{function_doc}\n    x"""\n') == \
        {"long_function_docstring": 1}
    module_doc = "\n".join(["x"] * (MODULE_DOCSTRING_LINES + 1))
    assert count_file(f'"""{module_doc}"""\n')["long_module_docstring"] == 1


def test_near_copies_in_different_files_are_found(tmp_path):
    body = "".join(f"    value_{i} = compute({i}, 'name_{i}')\n" for i in range(DUPLICATE_FROM))
    (tmp_path / "a.py").write_text(f'"""A."""\ndef act():\n{body}')
    (tmp_path / "b.py").write_text(f'"""B."""\ndef act():\n{body}def other():\n{body}')
    (tmp_path / "c.py").write_text('"""C."""\ndef act():\n' + "".join(
        f"    run_{i}(spawn({i}), wait=True)\n" for i in range(DUPLICATE_FROM)))
    totals, detail = count(tmp_path)
    assert detail["near_duplicate"] == [("a.py::act#2", "b.py::act#2"),
                                        ("a.py::act#2", "b.py::other#9")]
    assert totals["near_duplicate"] == 2


def test_modules_whose_imports_lead_back_to_them_are_found(tmp_path):
    (tmp_path / "ui").mkdir()
    (tmp_path / "ui" / "__init__.py").write_text('"""UI."""\n')
    (tmp_path / "a.py").write_text('"""A."""\nfrom .ui import panel\n')
    (tmp_path / "ui" / "panel.py").write_text('"""Panel."""\ndef f():\n    from .. import b\n')
    (tmp_path / "b.py").write_text('"""B."""\nimport tuxtalk.a\n')
    (tmp_path / "c.py").write_text('"""C."""\nfrom tuxtalk import a\n')
    assert count(tmp_path)[1]["import_cycle"] == ["a.py", "b.py", "ui/panel.py"]


def test_a_module_new_to_an_import_cycle_fails_while_the_cycles_shrink():
    assert cycle_problems(["a.py"], ["a.py", "b.py"]) == []
    assert cycle_problems(["a.py", "c.py"], ["a.py", "b.py", "d.py"]) == [
        "c.py is caught in an import cycle: its imports lead back to it; untangle the layers"]


def test_a_count_over_its_allowance_says_what_to_do():
    assert count_problems({"global": 4}, {"global": 4}, {}) == []
    assert count_problems({"global": 5}, {"global": 4}, {}) == [
        f"5 {COUNTED['global']} (at most 4 allowed)"]
