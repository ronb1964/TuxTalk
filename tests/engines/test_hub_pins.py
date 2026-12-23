"""Models from Hugging Face come from one commit of each repository and are
checked against their SHA256 as they arrive, and a model already downloaded
at that commit is found without downloading it again."""
import errno
import hashlib
import os
import threading

import huggingface_hub
import huggingface_hub.constants
import pytest

from tuxtalk.ai import download as ai_download
from tuxtalk.engines import hub_pins, model_helper as M, whisper_vulkan
from tuxtalk.engines import model_download

_COMMIT = "f" * 40
_REPO = "org/model"
_FOLDER = "models--org--model"     # _REPO's folder in the Hub's cache
_LOOK_IN_CACHE = huggingface_hub.hf_hub_download


def test_every_repository_tuxtalk_downloads_from_is_held_to_a_commit():
    """A repository left at "main" takes whatever its owner put there last."""
    repos = {*model_download.MODEL_REPOS.values(), whisper_vulkan.MODEL_REPO,
             *(model.repo for model in ai_download.MODELS.values())}
    for repo in repos:
        commit = hub_pins.revision(repo)
        assert commit and len(commit) == 40 and int(commit, 16) >= 0, repo


def test_every_model_file_tuxtalk_downloads_has_a_checksum():
    weights = {(repo, "model.bin") for repo in model_download.MODEL_REPOS.values()}
    weights |= {(whisper_vulkan.model_repo(m), name)
                for m, (name, _size) in whisper_vulkan.MODEL_FILES.items()
                if whisper_vulkan.model_repo(m) == whisper_vulkan.MODEL_REPO}
    weights |= {(model.repo, model.file) for model in ai_download.MODELS.values()}
    assert weights <= set(hub_pins.SHA256)
    assert all(len(sha) == 64 for sha in hub_pins.SHA256.values())


def _snapshot(cache, commit, filename, content=b"weights"):
    """*filename* in the cache as huggingface_hub keeps it: a blob, and a link
    to it in the folder of the commit it came from."""
    folder = cache / _FOLDER
    blob = folder / "blobs" / ("b" * 64)
    blob.parent.mkdir(parents=True, exist_ok=True)
    blob.write_bytes(content)
    link = folder / "snapshots" / commit / filename
    link.parent.mkdir(parents=True, exist_ok=True)
    link.symlink_to(blob)
    return folder, link


@pytest.fixture
def pinned(monkeypatch, tmp_path):
    """An empty Hugging Face cache, and _REPO held to _COMMIT."""
    monkeypatch.setattr(huggingface_hub.constants, "HF_HUB_CACHE", str(tmp_path))
    monkeypatch.setitem(hub_pins.REVISIONS, _REPO, _COMMIT)
    return tmp_path


@pytest.mark.parametrize("main", [None, "a" * 40], ids=["no refs/main", "main moved on"])
def test_a_model_downloaded_at_its_commit_is_found_offline(pinned, main):
    """A download held to a commit writes no refs/main, and the repository's
    main may have moved on since: the model is still there, found without
    the network, so nothing is downloaded again."""
    from tuxtalk import download_utils
    folder, link = _snapshot(pinned, _COMMIT, "model.gguf")
    if main:
        (folder / "refs").mkdir()
        (folder / "refs" / "main").write_text(main)
    assert download_utils.cached_hub_file(_REPO, "model.gguf") == str(link)
    assert download_utils.cached_hub_snapshot(_REPO) == str(link.parent)


def test_a_copy_from_another_commit_isnt_taken_for_the_model(pinned):
    from tuxtalk import download_utils
    folder, _link = _snapshot(pinned, "a" * 40, "model.gguf")
    (folder / "refs").mkdir()
    (folder / "refs" / "main").write_text("a" * 40)
    assert download_utils.cached_hub_file(_REPO, "model.gguf") is None


def _fake_hub(cache, content, asked):
    """hf_hub_download that 'downloads' *content*, reporting progress as the
    Hub does, and records the revision it was asked for."""
    def download(repo_id, filename, tqdm_class, force_download, revision):
        asked.append(revision)
        bar = tqdm_class(total=len(content), desc=filename)
        bar.update(len(content))
        return str(_snapshot(cache, revision, filename, content)[1])
    return download


@pytest.mark.parametrize("arrived, ok", [(b"weights", True), (b"tampered", False)])
def test_a_model_file_is_checked_against_its_checksum(pinned, monkeypatch, arrived, ok):
    """huggingface_hub checks only the size. A file that isn't the one its
    commit names is refused and taken out of the cache, so the engine never
    parses it and the next try downloads it again."""
    monkeypatch.setitem(hub_pins.SHA256, (_REPO, "model.gguf"),
                        hashlib.sha256(b"weights").hexdigest())
    asked, reports = [], []
    monkeypatch.setattr(huggingface_hub, "hf_hub_download", _fake_hub(pinned, arrived, asked))
    done = model_download._fetch_files(_REPO, "test", [("model.gguf", len(arrived))], True,
                                       lambda text, percent: reports.append(text),
                                       threading.Event())
    assert asked == [_COMMIT]
    assert done is ok
    link = pinned / _FOLDER / "snapshots" / _COMMIT / "model.gguf"
    assert link.exists() is ok and (pinned / _FOLDER / "blobs").exists()
    if not ok:
        assert not list((pinned / _FOLDER / "blobs").iterdir())
        assert "damaged" in reports[-1]


def test_a_damaged_file_that_cant_be_removed_is_never_counted_as_downloaded(
        pinned, monkeypatch):
    """Its removal failed (a folder that forbids it) and the owed check was
    cleared all the same: the damaged file then counted as downloaded and
    could be loaded."""
    from tuxtalk import download_utils
    monkeypatch.setitem(hub_pins.SHA256, (_REPO, "model.gguf"),
                        hashlib.sha256(b"weights").hexdigest())
    monkeypatch.setattr(huggingface_hub, "hf_hub_download", _fake_hub(pinned, b"tampered", []))
    real_remove = os.remove
    monkeypatch.setattr(os, "remove", lambda path: (_ for _ in ()).throw(
        PermissionError(path)) if "snapshots" in str(path) else real_remove(path))
    done = model_download._fetch_files(_REPO, "test", [("model.gguf", 8)], True,
                                       lambda text, percent: None, threading.Event())
    assert done is False
    assert download_utils.check_owed(_REPO, "model.gguf")


def _in_cache(monkeypatch):
    """Whether model.gguf counts as downloaded, asked of the real cache."""
    from tuxtalk import download_utils
    monkeypatch.setattr(huggingface_hub, "hf_hub_download", _LOOK_IN_CACHE)
    return download_utils.cached_hub_file(_REPO, "model.gguf") is not None


def _cached_hub(cache, content, checked):
    """hf_hub_download that finds the file in the cache (or resumes it with
    every byte already there): no progress reported."""
    def download(repo_id, filename, tqdm_class, force_download, revision):
        checked.append(filename)
        link = cache / _FOLDER / "snapshots" / revision / filename
        return str(link if link.exists() else _snapshot(cache, revision, filename, content)[1])
    return download


class _CancelAtTheCheck(threading.Event):
    """A cancel event set when the download says it's checking a file."""

    def report(self, text, _percent):
        if text.startswith("Checking"):
            self.set()


def test_a_check_cut_short_leaves_the_file_unused_until_it_is_checked(pinned, monkeypatch):
    """Cancel while a 3 GB file is being checked, or TuxTalk stopping then:
    the file is in the cache but unchecked, so it doesn't count as
    downloaded. The next try checks it without downloading it again, and a
    file already in the cache with no check owed isn't read again."""
    monkeypatch.setitem(hub_pins.SHA256, (_REPO, "model.gguf"),
                        hashlib.sha256(b"weights").hexdigest())
    monkeypatch.setattr(huggingface_hub, "hf_hub_download", _fake_hub(pinned, b"weights", []))
    cancel = _CancelAtTheCheck()
    assert model_download._fetch_files(_REPO, "test", [("model.gguf", 7)], True, cancel.report,
                                       cancel) is False
    assert not _in_cache(monkeypatch)

    fetched = []
    monkeypatch.setattr(huggingface_hub, "hf_hub_download",
                        _cached_hub(pinned, b"weights", fetched))
    assert model_download._fetch_files(_REPO, "test", [("model.gguf", 7)], True, lambda *a: None,
                                       threading.Event()) is True
    assert fetched == ["model.gguf"]
    assert _in_cache(monkeypatch)

    reports = []
    monkeypatch.setattr(huggingface_hub, "hf_hub_download",
                        _cached_hub(pinned, b"weights", fetched))
    assert model_download._fetch_files(_REPO, "test", [("model.gguf", 7)], True,
                                       lambda text, percent: reports.append(text),
                                       threading.Event()) is True
    assert not any(text.startswith("Checking") for text in reports)


def test_a_resumed_download_that_brings_no_new_bytes_is_still_checked(pinned, monkeypatch):
    """Cancelled with every byte in: picked up again, Hugging Face finishes
    the file without reporting any progress."""
    monkeypatch.setitem(hub_pins.SHA256, (_REPO, "model.gguf"),
                        hashlib.sha256(b"weights").hexdigest())

    def cancelled(repo_id, filename, tqdm_class, force_download, revision):
        raise InterruptedError("Download cancelled")
    monkeypatch.setattr(huggingface_hub, "hf_hub_download", cancelled)
    assert model_download._fetch_files(_REPO, "test", [("model.gguf", 8)], True, lambda *a: None,
                                       threading.Event()) is False
    monkeypatch.setattr(huggingface_hub, "hf_hub_download", _cached_hub(pinned, b"tampered", []))
    reports = []
    assert model_download._fetch_files(_REPO, "test", [("model.gguf", 8)], True,
                                       lambda text, percent: reports.append(text),
                                       threading.Event()) is False
    assert "damaged" in reports[-1]
    assert not _in_cache(monkeypatch)


def test_a_file_fetched_again_over_one_that_wont_load_is_checked(pinned, monkeypatch):
    """The Hub can hand back the new copy without reporting progress, and
    it was then trusted unchecked, as the cached one had been."""
    monkeypatch.setitem(hub_pins.SHA256, (_REPO, "model.gguf"),
                        hashlib.sha256(b"weights").hexdigest())
    _folder, link = _snapshot(pinned, _COMMIT, "model.gguf")     # in the cache, no check owed

    def replaced_quietly(repo_id, filename, tqdm_class, force_download, revision):
        assert force_download
        link.resolve().write_bytes(b"tampered")
        return str(link)
    monkeypatch.setattr(huggingface_hub, "hf_hub_download", replaced_quietly)
    assert model_download._fetch_files(_REPO, "test", [("model.gguf", 8)], True, lambda *a: None,
                                       threading.Event(), force=True) is False
    assert not _in_cache(monkeypatch)


def test_two_windows_fetching_one_file_take_turns(pinned, monkeypatch):
    """The tray and Preferences downloading one model together: the first
    to finish cleared the check the other still owed, and the other's
    half-checked file counted as downloaded. The second waits, then finds
    the file there and checked; a cancel while it waits stops it."""
    from tuxtalk import download_utils
    monkeypatch.setitem(hub_pins.SHA256, (_REPO, "model.gguf"),
                        hashlib.sha256(b"weights").hexdigest())
    asked = []
    monkeypatch.setattr(huggingface_hub, "hf_hub_download", _fake_hub(pinned, b"weights", asked))

    def second_window(cancel, done):
        done.append(model_download._fetch_files(_REPO, "test", [("model.gguf", 7)], True,
                                                lambda *a: None, cancel))
    for cancelled in (True, False):
        cancel, done = threading.Event(), []
        with download_utils.fetch_turn(_REPO, "model.gguf", threading.Event()):
            other = threading.Thread(target=second_window, args=(cancel, done))
            other.start()
            other.join(0.3)
            assert other.is_alive() and asked == []
            if cancelled:
                cancel.set()
                other.join(5)
                assert done == [False] and asked == []
        other.join(5)
    assert done == [True] and asked == [_COMMIT]


def test_a_lock_the_home_refuses_doesnt_stop_the_download(monkeypatch):
    """A home on a network share may refuse locks: the file is fetched
    without one, as when the lock file can't be opened."""
    from tuxtalk import download_utils, single_instance

    def refused(lock, wait_s=0.0):
        raise OSError(errno.ENOLCK, "No locks available")
    monkeypatch.setattr(single_instance, "claim", refused)
    fetched = []
    with download_utils.fetch_turn(_REPO, "model.gguf", threading.Event()):
        fetched.append(True)
    assert fetched == [True]


def test_a_damaged_file_in_a_cache_without_links_is_removed_without_a_warning(
        pinned, monkeypatch, caplog):
    """With HF_HUB_DISABLE_SYMLINKS the snapshot holds the file itself."""
    import logging
    monkeypatch.setitem(hub_pins.SHA256, (_REPO, "model.gguf"), "0" * 64)
    damaged = pinned / _FOLDER / "snapshots" / _COMMIT / "model.gguf"
    damaged.parent.mkdir(parents=True)
    damaged.write_bytes(b"tampered")
    with caplog.at_level(logging.WARNING), pytest.raises(model_download.ChecksumMismatch):
        model_download._check_download(_REPO, "model.gguf", str(damaged), threading.Event())
    assert not damaged.exists() and "Couldn't remove" not in caplog.text


def test_a_whisper_model_with_its_check_owed_is_not_downloaded(pinned, monkeypatch):
    """What the service checks at start, before it loads a model."""
    from tuxtalk import download_utils
    monkeypatch.setitem(model_download.MODEL_REPOS, "small", _REPO)
    for name in (*model_download.ESSENTIAL_MODEL_FILES, "vocabulary.txt"):
        _snapshot(pinned, _COMMIT, name)
    assert M.is_model_cached_fast("small")
    download_utils.set_check_owed(_REPO, "model.bin", True)
    assert not M.is_model_cached_fast("small")


def test_whisper_loads_from_the_commit_it_was_downloaded_at(monkeypatch):
    asked = {}
    monkeypatch.setattr("faster_whisper.WhisperModel",
                        lambda name, **options: asked.update(options, name=name))
    M.load_model("small")
    assert asked["name"] == "small"
    assert asked["revision"] == hub_pins.revision(model_download.MODEL_REPOS["small"])


def test_a_damaged_blob_left_behind_is_checked_again_when_linked_again(pinned, monkeypatch):
    """The snapshot's link went and its blob couldn't: the owed check was
    cleared, and the Hub, linking the cached blob again with no new bytes,
    had it counted as downloaded unchecked."""
    from tuxtalk import download_utils
    monkeypatch.setitem(hub_pins.SHA256, (_REPO, "model.gguf"),
                        hashlib.sha256(b"weights").hexdigest())
    monkeypatch.setattr(huggingface_hub, "hf_hub_download", _fake_hub(pinned, b"tampered", []))
    real_remove = os.remove
    monkeypatch.setattr(os, "remove", lambda path: (_ for _ in ()).throw(
        PermissionError(path)) if "blobs" in str(path) else real_remove(path))
    assert model_download._fetch_files(_REPO, "test", [("model.gguf", 8)], True,
                                       lambda text, percent: None, threading.Event()) is False
    assert download_utils.check_owed(_REPO, "model.gguf")
    # The Hub links the blob it finds again, with no new bytes: still checked.
    blob = pinned / _FOLDER / "blobs" / ("b" * 64)
    assert blob.exists()

    def relinked(repo_id, filename, tqdm_class, force_download, revision):
        link = blob.parent.parent / "snapshots" / revision / filename
        link.parent.mkdir(parents=True, exist_ok=True)
        link.symlink_to(blob)
        return str(link)
    monkeypatch.setattr(huggingface_hub, "hf_hub_download", relinked)
    assert model_download._fetch_files(_REPO, "test", [("model.gguf", 8)], True,
                                       lambda text, percent: None, threading.Event()) is False


def test_a_link_into_some_other_blobs_folder_isnt_followed_to_delete(pinned, tmp_path,
                                                                     monkeypatch):
    """Only this repository's own blobs folder is the cache's to delete from."""
    elsewhere = tmp_path / "mine" / "blobs" / "keep.bin"
    elsewhere.parent.mkdir(parents=True)
    elsewhere.write_bytes(b"tampered")
    link = (pinned / _FOLDER / "snapshots" / _COMMIT
            / "model.gguf")
    link.parent.mkdir(parents=True)
    link.symlink_to(elsewhere)
    _check_fails(monkeypatch, link)
    assert elsewhere.exists() and not os.path.lexists(link)


def test_a_cache_inside_a_folder_named_snapshots_still_deletes_its_own_blob(
        monkeypatch, tmp_path):
    """The blobs folder was found by the first "snapshots" in the path, so
    a cache under ~/snapshots looked for ~/blobs and left its damaged blob."""
    cache = tmp_path / "snapshots" / "hub"
    cache.mkdir(parents=True)
    monkeypatch.setattr(huggingface_hub.constants, "HF_HUB_CACHE", str(cache))
    _, link = _snapshot(cache, _COMMIT, "model.gguf", b"tampered")
    blob = link.resolve()
    _check_fails(monkeypatch, link)
    assert not blob.exists() and not os.path.lexists(link)


def test_a_blob_another_program_left_in_the_cache_is_checked(pinned, monkeypatch):
    """No check was owed and no bytes came: the Hub linked the blob it found
    and the model counted as downloaded, unchecked."""
    monkeypatch.setitem(hub_pins.SHA256, (_REPO, "model.gguf"),
                        hashlib.sha256(b"weights").hexdigest())
    blob = pinned / _FOLDER / "blobs" / ("b" * 64)
    blob.parent.mkdir(parents=True)
    blob.write_bytes(b"tampered")
    monkeypatch.setattr(huggingface_hub, "hf_hub_download", _cached_hub(pinned, b"x", []))
    assert model_download._fetch_files(_REPO, "test", [("model.gguf", 8)], True,
                                       lambda text, percent: None, threading.Event()) is False


def test_a_blobs_folder_linked_elsewhere_isnt_deleted_from(pinned, tmp_path,
                                                           monkeypatch):
    """The repository's blobs folder a link to another folder: the damaged
    file it led to was deleted there."""
    elsewhere = tmp_path / "mine"
    elsewhere.mkdir()
    keep = elsewhere / ("b" * 64)
    keep.write_bytes(b"tampered")
    folder = pinned / _FOLDER
    folder.mkdir()
    (folder / "blobs").symlink_to(elsewhere)
    link = folder / "snapshots" / _COMMIT / "model.gguf"
    link.parent.mkdir(parents=True)
    link.symlink_to(folder / "blobs" / ("b" * 64))
    _check_fails(monkeypatch, link)
    assert keep.exists() and not os.path.lexists(link)


def test_a_repository_folder_linked_elsewhere_isnt_deleted_from(pinned, tmp_path,
                                                                monkeypatch):
    """The whole repository's folder a link to another one, with a blobs
    folder of its own: the file there was taken for the cache's."""
    elsewhere = tmp_path / "mine"
    _, link = _snapshot(elsewhere, _COMMIT, "model.gguf", b"tampered")
    keep = link.resolve()
    (pinned / _FOLDER).symlink_to(link.parents[2])
    link = pinned / link.relative_to(elsewhere)
    _check_fails(monkeypatch, link)
    assert keep.exists() and not os.path.lexists(link)


def test_every_checksum_is_for_a_pinned_commit():
    """A checksum names one commit's file: without the commit the download
    could fetch another version, and the snapshot to look in is unknown."""
    assert {repo for repo, _name in hub_pins.SHA256} <= set(hub_pins.REVISIONS)


def test_a_file_in_a_repository_folder_linked_elsewhere_isnt_deleted(pinned, tmp_path,
                                                                     monkeypatch):
    """Without symlinks in the cache the snapshot holds the file itself:
    through the linked folder, that was a file outside the cache."""
    folder = tmp_path / "mine"
    kept = folder / "snapshots" / _COMMIT / "model.gguf"
    kept.parent.mkdir(parents=True)
    kept.write_bytes(b"tampered")
    linked = pinned / _FOLDER
    linked.symlink_to(folder)
    _check_fails(monkeypatch, linked / kept.relative_to(folder))
    assert kept.exists()


def test_a_file_in_a_snapshot_folder_linked_elsewhere_isnt_deleted(pinned, tmp_path,
                                                                   monkeypatch):
    """The repository's own folder, its commit's folder a link elsewhere."""
    kept = tmp_path / "mine" / "model.gguf"
    kept.parent.mkdir()
    kept.write_bytes(b"tampered")
    commit = pinned / _FOLDER / "snapshots" / _COMMIT
    commit.parent.mkdir(parents=True)
    commit.symlink_to(kept.parent)
    _check_fails(monkeypatch, commit / "model.gguf")
    assert kept.exists()


def test_a_broken_link_in_the_snapshot_is_checked_once_it_leads_somewhere(pinned,
                                                                          monkeypatch):
    """A link whose blob was gone counted as a file there, trusted: the Hub
    put a damaged blob back under it with no bytes reported, unchecked."""
    folder = pinned / _FOLDER
    blob = folder / "blobs" / ("b" * 64)
    link = folder / "snapshots" / _COMMIT / "model.gguf"
    link.parent.mkdir(parents=True)
    link.symlink_to(blob)
    monkeypatch.setitem(hub_pins.SHA256, (_REPO, "model.gguf"),
                        hashlib.sha256(b"weights").hexdigest())

    def put_back(repo_id, filename, tqdm_class, force_download, revision):
        blob.parent.mkdir(exist_ok=True)
        blob.write_bytes(b"tampered")
        return str(link)
    monkeypatch.setattr(huggingface_hub, "hf_hub_download", put_back)
    reports = []
    assert model_download._fetch_files(_REPO, "test", [("model.gguf", 8)], True,
                                       lambda text, percent: reports.append(text),
                                       threading.Event()) is False
    assert "damaged" in reports[-1]


def _check_fails(monkeypatch, link):
    """Check *link*, model.gguf of _REPO, against a checksum it doesn't have."""
    monkeypatch.setitem(hub_pins.SHA256, (_REPO, "model.gguf"),
                        hashlib.sha256(b"weights").hexdigest())
    with pytest.raises(model_download.ChecksumMismatch):
        model_download._check_download(_REPO, "model.gguf", str(link), threading.Event())
