"""Output dirs, backup, restore. Stdlib only."""
import os, shutil, time
from pathlib import Path

TMB_DIR = ".tmb"
OUT_DIR = TMB_DIR + "/out"
BACKUP_DIR = TMB_DIR + "/backup"


def new_job_dir():
    ts = time.strftime("%Y%m%d-%H%M%S")
    d = Path(OUT_DIR) / ts
    d.mkdir(parents=True, exist_ok=True)
    return d


def job_dirs():
    base = Path(OUT_DIR)
    if not base.exists():
        return []
    return sorted([p for p in base.iterdir() if p.is_dir()])


def latest_job():
    js = job_dirs()
    return js[-1] if js else None


def mirror_tree(src, dst, skip_dirs=None):
    """Copy the source tree to dst, skipping skip_dirs and binary/lock files."""
    skip_dirs = set(skip_dirs or []) | {".git", ".tmb", "node_modules", "__pycache__",
                                        "dist", "build", "target", ".venv", "venv"}
    src = Path(src).resolve()
    dst = Path(dst).resolve()
    for dp, dn, fn in os.walk(src):
        dn[:] = [d for d in dn if d not in skip_dirs]
        # If dst is nested inside src, prune the dst subtree so we don't
        # mirror the output dir (and any in-progress out/...) into itself.
        try:
            cur = Path(dp).resolve()
        except OSError:
            cur = Path(dp)
        for d in list(dn):
            try:
                child = (cur / d).resolve()
            except OSError:
                child = cur / d
            if child == dst or dst in child.parents or child in dst.parents:
                dn.remove(d)
        rel = os.path.relpath(dp, src)
        target_dir = dst / rel if rel != "." else dst
        target_dir.mkdir(parents=True, exist_ok=True)
        for f in fn:
            if f.startswith(".DS_Store") or f.endswith((".pyc", ".class", ".o", ".so", ".a")):
                continue
            if f in ("package-lock.json", "yarn.lock", "go.sum"):
                continue
            try:
                shutil.copy2(os.path.join(dp, f), target_dir / f)
            except Exception:
                pass


def backup_source(src):
    """Copy src (excluding .tmb) into a backup dir, return the backup path."""
    ts = time.strftime("%Y%m%d-%H%M%S")
    bdir = Path(BACKUP_DIR) / ts
    bdir.mkdir(parents=True, exist_ok=True)
    mirror_tree(src, bdir)
    return bdir


def apply_to_source(out_root, src_root, changed_files):
    """Copy transformed files from out_root back into src_root."""
    src_root = Path(src_root).resolve()
    out_root = Path(out_root).resolve()
    for rel in changed_files:
        srcp = src_root / rel
        outp = out_root / rel
        if outp.exists():
            srcp.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(outp, srcp)


def diffstat(old_text, new_text):
    """Return (+added, -removed) line counts."""
    import difflib
    old = old_text.splitlines()
    new = new_text.splitlines()
    sm = difflib.SequenceMatcher(a=old, b=new, autojunk=False)
    added = removed = 0
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "replace":
            removed += (i2 - i1)
            added += (j2 - j1)
        elif tag == "delete":
            removed += (i2 - i1)
        elif tag == "insert":
            added += (j2 - j1)
    return added, removed