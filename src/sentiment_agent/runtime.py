"""Runtime resolution for the web app (works identically on localhost and on a cloud host).

Environment variables (all optional)
  SA_MODE        public | local. public = only app_data/ artefacts are used (default when no local DB).
  SA_DB_PATH     where the app's SQLite DB lives. If it does not exist it is seeded from app_data/demo.db,
                 so a restart/redeploy never leaves the app empty. Point it at a persistent disk to keep
                 any future writes.
  SA_BACKEND     transformer | vader   (live text analysis backend; vader needs far less memory)
  SA_MODEL_PATH  local model directory (otherwise the model name is resolved via the Hugging Face hub)
  SA_MAX_CHARS   max characters per analysed text (default 1000)
  SA_MIN_TRANSFORMER_MB  if the container memory limit is below this (default 1024), the transformer is not
                 loaded and VADER is used instead (measured: the transformer is OOM-killed at 512 MB)
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
from dataclasses import dataclass
from pathlib import Path

from .config import PROJECT_ROOT, load_settings
from .logging_utils import get_logger

log = get_logger(__name__)
APP_DATA = PROJECT_ROOT / "app_data"


@dataclass(frozen=True)
class Runtime:
    mode: str
    db_path: Path
    app_data: Path
    backend: str
    max_chars: int
    backend_note: str | None = None

    def json_artifact(self, name: str) -> dict | None:
        p = self.app_data / name
        if not p.exists():
            return None
        return json.loads(p.read_text(encoding="utf-8"))


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sync_seeded_db(packaged: Path, db_path: Path) -> str:
    """Keep a DB on persistent storage in step with the DB packaged in the deployed image.

    - missing                                   -> copy packaged DB ("seeded")
    - seeded from an older image, never modified -> replace with the new packaged DB ("refreshed")
    - modified since seeding (runtime writes)    -> keep it, log a warning ("kept_modified")
    - unknown origin (no seed marker)            -> keep it, log a warning ("kept_unknown")
    Returns the action taken. Replacement is atomic (copy to temp file, then os.replace).
    """
    marker = db_path.with_name(db_path.name + ".seed.sha256")
    if not packaged.exists():
        if db_path.exists():
            return "kept_no_packaged"
        raise FileNotFoundError("No database at SA_DB_PATH and no packaged app_data/demo.db to seed from.")
    new_sha = _sha256(packaged)

    def _install(action: str) -> str:
        db_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = db_path.with_name(db_path.name + ".tmp")
        shutil.copyfile(packaged, tmp)
        os.replace(tmp, db_path)
        marker.write_text(new_sha)
        log.info("%s %s from packaged demo database (sha256 %s)", action.capitalize(), db_path, new_sha[:12])
        return action

    if not db_path.exists():
        return _install("seeded")
    if not marker.exists():
        log.warning("%s exists but has no seed marker; keeping it unchanged.", db_path)
        return "kept_unknown"
    seeded_sha = marker.read_text().strip()
    if seeded_sha == new_sha:
        return "unchanged"
    if _sha256(db_path) == seeded_sha:
        return _install("refreshed")
    log.warning("%s was modified after seeding; NOT replacing it with the newer packaged DB.", db_path)
    return "kept_modified"


def container_memory_limit_mb() -> int | None:
    """Memory limit of this container (cgroup v2 or v1), or None if unlimited/unknown."""
    for f in ("/sys/fs/cgroup/memory.max", "/sys/fs/cgroup/memory/memory.limit_in_bytes"):
        try:
            raw = Path(f).read_text().strip()
        except OSError:
            continue
        if raw == "max":
            return None
        try:
            val = int(raw)
        except ValueError:
            continue
        return None if val >= 1 << 60 else val // (1024 * 1024)
    return None


def transformer_libraries_installed() -> bool:
    """True if torch and transformers can be imported (they are not installed on Streamlit Community Cloud)."""
    from importlib.util import find_spec
    return find_spec("torch") is not None and find_spec("transformers") is not None


def choose_backend(requested: str, limit_mb: int | None, min_mb: int,
                   libs_available: bool | None = None) -> tuple[str, str | None]:
    requested = (requested or "transformer").lower()
    if requested not in ("transformer", "vader"):
        return "vader", f"Unknown SA_BACKEND={requested!r}; using the VADER lexicon baseline."
    if libs_available is None:
        libs_available = transformer_libraries_installed()
    if requested == "transformer" and not libs_available:
        return "vader", ("This deployment does not include the transformer libraries (torch, transformers); "
                         "using the VADER lexicon baseline.")
    if requested == "transformer" and limit_mb is not None and limit_mb < min_mb:
        return "vader", (f"Memory limit {limit_mb} MB is below the {min_mb} MB needed for the transformer model; "
                         "using the VADER lexicon baseline instead.")
    return requested, None


def resolve_runtime() -> Runtime:
    settings = load_settings()
    local_db = settings.path("database")
    mode = os.environ.get("SA_MODE") or ("local" if local_db.exists() else "public")
    packaged = APP_DATA / "demo.db"
    env_db = os.environ.get("SA_DB_PATH")
    if env_db:
        db_path = Path(env_db)
        sync_seeded_db(packaged, db_path)
    elif mode == "local":
        db_path = local_db
    else:
        db_path = packaged
    if not db_path.exists():
        raise FileNotFoundError(f"Database not found at {db_path}. Run `python -m sentiment_agent build-all` "
                                "locally or `export-public` to create app_data/demo.db.")
    backend, note = choose_backend(os.environ.get("SA_BACKEND", "transformer"), container_memory_limit_mb(),
                                   int(os.environ.get("SA_MIN_TRANSFORMER_MB", "1024")))
    if note:
        log.warning(note)
    return Runtime(mode=mode, db_path=db_path, app_data=APP_DATA, backend=backend,
                   max_chars=int(os.environ.get("SA_MAX_CHARS", "1000")), backend_note=note)
