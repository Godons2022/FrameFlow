import pytest

import engine
from engine import File, apply, check, plan


def files(folder, *names):
    batch = []
    for name in names:
        path = folder / name
        path.write_text(name, encoding="utf8")
        batch.append(File.read(path))
    return batch


def test_swap_and_undo(tmp_path):
    batch = files(tmp_path, "P02.jpg", "P01.jpg")
    undo = apply(plan(batch))
    assert (tmp_path / "P01.jpg").read_text() == "P02.jpg"
    assert undo[0].source.modified - undo[1].source.modified == 1_000_000_000
    apply(undo)
    assert [File.read(f.path) for f in batch] == batch


@pytest.mark.parametrize("name", ["../", "a:", "CON.", "/", "\\", "a?", "x" * 260])
def test_invalid(tmp_path, name):
    with pytest.raises(ValueError):
        plan(files(tmp_path, "a"), prefix=name)


def test_conflict(tmp_path):
    batch = files(tmp_path, "原图.jpg", "P01.jpg")
    with pytest.raises(ValueError):
        apply(plan(batch[:1]))
    assert (tmp_path / "P01.jpg").read_text() == "P01.jpg"


def test_external_edit(tmp_path):
    undo = apply(plan(files(tmp_path, "a")))
    undo[0].source.path.write_text("external change")
    with pytest.raises(ValueError):
        apply(undo)


def test_time_only(tmp_path):
    batch = files(tmp_path, "a", "b")
    undo = apply(plan(batch, direction=1, rename=False, interval=30))
    assert undo[1].source.modified - undo[0].source.modified == 30_000_000_000
    assert [c.source.path for c in undo] == [f.path for f in batch]


def test_rename_only(tmp_path):
    f = files(tmp_path, "山.jpg")[0]
    undo = apply(plan([f], prefix="旅行", start=8, width=4, suffix="_夏", direction=0))
    assert undo[0].source.path.name == "旅行0008_夏.jpg"
    assert undo[0].source.modified == f.modified


@pytest.mark.parametrize("failure", [1, 2, 3, 4])
def test_rollback(tmp_path, monkeypatch, failure):
    batch = files(tmp_path, "P02.jpg", "P01.jpg")
    original = engine.move
    count = 0

    def fail_once(src, dst):
        nonlocal count
        count += 1
        if count == failure:
            raise PermissionError("locked")
        original(src, dst)

    monkeypatch.setattr(engine, "move", fail_once)
    with pytest.raises(PermissionError):
        apply(plan(batch))
    assert [File.read(f.path) for f in batch] == batch
    assert len(list(tmp_path.iterdir())) == 2


def test_duplicates(tmp_path):
    batch = files(tmp_path, "1")
    with pytest.raises(ValueError):
        check(plan(batch * 2))


def test_window(tmp_path):
    from PySide6.QtTest import QTest

    from main import QApplication, QMessageBox, QTimer, Window, application

    app = QApplication.instance() or application()
    w = Window()
    w.resize(940, 620)
    w.show()
    batch = files(tmp_path, "a10.txt", "a2.txt", "a1.txt")
    w.import_paths([tmp_path, tmp_path])
    assert [f.path.name for f in w.files] == ["a1.txt", "a2.txt", "a10.txt"]
    w.reorder([0, 1], 3)
    assert w.files == [batch[0], batch[2], batch[1]]
    w.step(-1)
    assert w.files[0] == batch[2]
    w.prefix.setText("bad/")
    w.refresh()
    assert not w.run.isEnabled()
    w.reset()
    w.refresh()

    def confirm():
        dialog = app.activeModalWidget()
        for b in dialog.buttons():
            if dialog.buttonRole(b) == QMessageBox.AcceptRole:
                b.click()

    for undo in [False, True]:
        QTimer.singleShot(50, confirm)
        w.submit(undo)
        for _ in range(100):
            QTest.qWait(15)
            if not w.busy:
                break
        assert not w.busy
        assert bool(w.history) != undo
    assert [File.read(f.path) for f in batch] == batch
    w.close()


def test_time_failure_rolls_back(tmp_path, monkeypatch):
    batch = files(tmp_path, "a", "b")
    original = engine.os.utime
    calls = 0

    def fail_once(*args, **kwargs):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise PermissionError("read only")
        original(*args, **kwargs)

    monkeypatch.setattr(engine.os, "utime", fail_once)
    with pytest.raises(PermissionError):
        apply(plan(batch))
    assert [File.read(f.path) for f in batch] == batch


def test_late_collision(tmp_path, monkeypatch):
    batch = files(tmp_path, "a")
    original = engine.move

    def collision(src, dst):
        if dst.name == "P01":
            dst.write_text("newcomer")
        original(src, dst)

    monkeypatch.setattr(engine, "move", collision)
    with pytest.raises(FileExistsError):
        apply(plan(batch))
    assert (tmp_path / "P01").read_text() == "newcomer"
    assert File.read(batch[0].path) == batch[0]
