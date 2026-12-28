"""A small git repository of a test's own, for the commit hook and the move
script to work on, with the user's own git settings kept out of it."""
import os
import subprocess

ENV = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull,
       "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
       "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"}


def git(repo, *args):
    return subprocess.run(["git", *args], cwd=repo, env=ENV, capture_output=True, text=True,
                          check=True)


def make_repo(path, files: dict):
    """A repository at *path* whose one commit holds *files* ({path: text})."""
    for name, text in files.items():
        (path / name).parent.mkdir(parents=True, exist_ok=True)
        (path / name).write_text(text)
    git(path, "init", "-q")
    git(path, "add", "-A")
    git(path, "commit", "-q", "-m", "start")
    return path


def edit(repo, path, old, new, count=1):
    """Replace *old* with *new* in *path*, which must hold it *count* times."""
    text = (repo / path).read_text()
    assert text.count(old) == count
    (repo / path).write_text(text.replace(old, new))
