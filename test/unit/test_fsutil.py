"""tmb.fsutil: job dirs, mirror_tree, backup, apply-to-source, diffstat."""
from pathlib import Path

from tmb import fsutil


def make_src(tmp_path):
    src = tmp_path / "src"
    (src / "a").mkdir(parents=True)
    (src / "node_modules" / "x").mkdir(parents=True)
    (src / ".tmb" / "out").mkdir(parents=True)
    (src / "target" / "classes").mkdir(parents=True)
    (src / "a" / "keep.py").write_text("KEEP = 1\n")
    (src / "a" / "drop.pyc").write_bytes(b"\x00")
    (src / "node_modules" / "x" / "skip.js").write_text("skip me")
    (src / ".tmb" / "out" / "skip.md").write_text("skip me")
    (src / "target" / "classes" / "C.class").write_bytes(b"\x00")
    (src / "package-lock.json").write_text("{}")
    (src / "readme.md").write_text("# hi\n")
    return src


# --- job dirs ---

def test_new_job_dir_and_latest(tmp_path, monkeypatch):
    monkeypatch.setattr(fsutil, "OUT_DIR", str(tmp_path / ".tmb" / "out"))
    d = fsutil.new_job_dir()
    assert d.is_dir()
    assert fsutil.latest_job() == d
    assert fsutil.job_dirs() == [d]


def test_latest_job_sorts_by_name(tmp_path, monkeypatch):
    # job names are %Y%m%d-%H%M%S timestamps -> lexical sort == chronological
    monkeypatch.setattr(fsutil, "OUT_DIR", str(tmp_path / "out"))
    base = Path(fsutil.OUT_DIR)
    (base / "20260101-000000").mkdir(parents=True)
    (base / "20260201-000000").mkdir(parents=True)
    assert fsutil.latest_job() == base / "20260201-000000"
    assert fsutil.job_dirs() == [base / "20260101-000000", base / "20260201-000000"]


def test_job_dirs_empty_when_missing(tmp_path, monkeypatch):
    monkeypatch.setattr(fsutil, "OUT_DIR", str(tmp_path / "nope"))
    assert fsutil.job_dirs() == []
    assert fsutil.latest_job() is None


# --- mirror_tree ---

def test_mirror_tree_skips_and_copies(tmp_path):
    src = make_src(tmp_path)
    dst = tmp_path / "dst"
    fsutil.mirror_tree(src, dst)
    assert (dst / "a" / "keep.py").read_text() == "KEEP = 1\n"
    assert (dst / "readme.md").exists()
    # skip dirs / files
    assert not (dst / "node_modules").exists()
    assert not (dst / ".tmb").exists()
    assert not (dst / "target").exists()
    assert not (dst / "a" / "drop.pyc").exists()
    assert not (dst / "package-lock.json").exists()


# --- backup / apply ---

def test_backup_and_apply_to_source(tmp_path, monkeypatch):
    # BACKUP_DIR is module-level and relative ("{cwd}/.tmb/backup") — pin it to
    # tmp so the test never writes into the repo's working tree
    monkeypatch.setattr(fsutil, "BACKUP_DIR", str(tmp_path / "backups"))
    src = make_src(tmp_path)
    out = tmp_path / "out"
    out.mkdir()
    (out / "a").mkdir()
    (out / "a" / "keep.py").write_text("KEEP = 99\n")
    (out / "newfile.py").write_text("NEW = 1\n")

    bdir = fsutil.backup_source(src)
    assert (bdir / "a" / "keep.py").read_text() == "KEEP = 1\n"

    fsutil.apply_to_source(out, src, ["a/keep.py", "newfile.py"])
    assert (src / "a" / "keep.py").read_text() == "KEEP = 99\n"
    assert (src / "newfile.py").read_text() == "NEW = 1\n"

    # restore by mirroring the backup back (overwrites; files created by the
    # migration that never existed in the backup are not deleted)
    fsutil.mirror_tree(bdir, src)
    assert (src / "a" / "keep.py").read_text() == "KEEP = 1\n"
    assert (src / "newfile.py").exists()


def test_apply_missing_file_noop(tmp_path):
    src = make_src(tmp_path)
    out = tmp_path / "out"
    out.mkdir()
    fsutil.apply_to_source(out, src, ["does/not/exist.py"])  # must not raise


# --- diffstat ---

def test_diffstat_insert_delete_replace():
    old = "a\nb\nc\n"
    new = "a\nX\nc\nd\n"
    added, removed = fsutil.diffstat(old, new)
    assert added == 2 and removed == 1


def test_diffstat_identical():
    assert fsutil.diffstat("x\ny\n", "x\ny\n") == (0, 0)


def test_diffstat_empty_new():
    added, removed = fsutil.diffstat("a\nb\n", "")
    assert added == 0 and removed == 2
