"""The wake word's models, downloaded the first time it's turned on: the four
files each spotter loads taken from k2-fsa's archive, each only once it
matched its checksum, and the spotters waiting until they're there."""
import hashlib
import io
import os
import tarfile
import threading

import pytest

from tuxtalk.wake import models as wake_models, spotter as wake_spotter


@pytest.fixture
def data_dir(monkeypatch, tmp_path):
    monkeypatch.setattr(wake_models, "get_data_dir", lambda: str(tmp_path))
    return tmp_path


def _archive(path, model, broken=None, leave_out=None):
    """A stand-in for *model*'s archive at *path*, laid out as k2-fsa's are
    (a folder of every export), whose files' checksums are made the ones
    wake_models expects; *broken* gets other bytes, *leave_out* isn't in it."""
    archive = wake_models.ARCHIVES[model]
    with tarfile.open(path, "w:bz2") as tar:
        names = [archive.member(f) for f in wake_models.FILES] + ["README.md", "bpe.model"]
        for name in names:
            if name == (leave_out and archive.member(leave_out)):
                continue
            data = f"{model} {name}".encode()
            info = tarfile.TarInfo(f"{archive.name}/{name}")
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    for file in wake_models.FILES:
        right = hashlib.sha256(f"{model} {archive.member(file)}".encode()).hexdigest()
        archive.sha256[file] = "0" * 64 if file == broken else right


@pytest.fixture
def fake_release(monkeypatch, tmp_path):
    """fetch_file "downloads" the stand-in archives; returns what it was asked for."""
    monkeypatch.setattr(wake_models, "ARCHIVES", {
        model: wake_models.Archive(a.name, a.size, a.tag, dict(a.sha256))
        for model, a in wake_models.ARCHIVES.items()})
    asked = []
    made = tmp_path / "release"
    made.mkdir()
    for model in wake_models.ARCHIVES:
        _archive(made / f"{model}.tar.bz2", model)

    def fetch(url, dest, **_kw):
        asked.append(url)
        model = next(m for m, a in wake_models.ARCHIVES.items() if a.name in url)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        with open(made / f"{model}.tar.bz2", "rb") as src, open(dest, "wb") as out:
            out.write(src.read())
    monkeypatch.setattr(wake_models, "fetch_file", fetch)
    return made, asked


def _download():
    reports = []
    ok = wake_models.make_download_func()(lambda text, pct: reports.append((text, pct)),
                                          threading.Event())
    return ok, reports


def test_the_archives_name_their_files_as_k2_fsa_publishes_them():
    sounds = wake_models.ARCHIVES["sounds"]
    assert sounds.member("encoder.int8.onnx") == \
        "encoder-epoch-13-avg-2-chunk-16-left-64.int8.onnx"
    assert sounds.member("decoder.onnx") == "decoder-epoch-13-avg-2-chunk-16-left-64.onnx"
    assert sounds.member("tokens.txt") == "tokens.txt"
    for archive in wake_models.ARCHIVES.values():
        assert set(archive.sha256) == set(wake_models.FILES)


def test_turning_it_on_downloads_both_models_and_keeps_only_their_four_files(
        data_dir, fake_release):
    _, asked = fake_release
    assert set(wake_models.missing()) == {"sounds", "pieces"}
    ok, reports = _download()
    assert ok and reports[-1][1] == 100
    assert wake_models.missing() == ()
    assert len(asked) == 2 and all(u.startswith(wake_models.RELEASE_URL) for u in asked)
    for model in wake_models.ARCHIVES:
        assert sorted(os.listdir(wake_models.folder(model))) == sorted(wake_models.FILES)
    assert sorted(os.listdir(data_dir / "wake-models")) == ["pieces", "sounds"]   # no archive left


def test_a_file_that_doesnt_match_its_checksum_never_lands(data_dir, fake_release):
    made, _ = fake_release
    _archive(made / "pieces.tar.bz2", "pieces", broken="encoder.int8.onnx")
    ok, reports = _download()
    assert not ok and reports[-1][1] == 0 and "checksum" in reports[-1][0]
    assert "pieces" in wake_models.missing()
    assert not os.path.exists(os.path.join(wake_models.folder("pieces"), "encoder.int8.onnx"))
    assert not [n for n in os.listdir(wake_models.folder("pieces")) if n.endswith(".tmp")]


def test_an_archive_without_a_file_says_which(data_dir, fake_release):
    made, _ = fake_release
    _archive(made / "sounds.tar.bz2", "sounds", leave_out="joiner.int8.onnx")
    ok, reports = _download()
    assert not ok and "joiner.int8.onnx" in reports[-1][0]


def test_a_model_already_there_isnt_downloaded_again(data_dir, fake_release):
    _, asked = fake_release
    _download()
    asked.clear()
    os.remove(os.path.join(wake_models.folder("sounds"), "tokens.txt"))
    assert wake_models.missing() == ("sounds",)
    assert _download()[0]
    assert len(asked) == 1 and wake_models.ARCHIVES["sounds"].name in asked[0]


def test_the_spotters_wait_until_the_models_are_downloaded(data_dir):
    with pytest.raises(wake_spotter.NotDownloaded):
        wake_spotter.Spotter("sounds", "hey_tuxtalk", wake_models.folder("sounds"))


def test_the_listener_tries_again_once_the_models_may_have_arrived(monkeypatch):
    from tuxtalk.wake import listener as wake_listener
    tries = []

    def not_yet(phrase, folders):
        tries.append(phrase)
        raise wake_spotter.NotDownloaded("not yet")
    monkeypatch.setattr(wake_spotter, "both", not_yet)
    listener = wake_listener.Listener()
    settings = wake_listener._Settings(on=True)
    assert not listener._have_spotters(settings)
    assert not listener._have_spotters(settings)
    assert len(tries) == 2
