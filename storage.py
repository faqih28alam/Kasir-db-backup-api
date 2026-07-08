import os
import re
import shutil
from datetime import datetime
from pathlib import Path
from typing import List

DATA_DIR = Path(os.getenv("DATA_DIR", "./data/backups"))
MAX_BACKUPS_PER_CLIENT = 10
FILENAME_RE = re.compile(r"^cashier_\d{8}_\d{6}\.db$")
SQLITE_MAGIC = b"SQLite format 3\x00"


def client_dir(client_id: str) -> Path:
    d = DATA_DIR / client_id
    d.mkdir(parents=True, exist_ok=True)
    return d


def is_sqlite_file(data: bytes) -> bool:
    return data[:16] == SQLITE_MAGIC


def _info(path: Path) -> dict:
    stat = path.stat()
    return {
        "filename": path.name,
        "size": stat.st_size,
        "created_at": datetime.utcfromtimestamp(stat.st_mtime).isoformat(),
    }


def save_backup(client_id: str, content: bytes) -> dict:
    ts = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    filename = f"cashier_{ts}.db"
    path = client_dir(client_id) / filename
    path.write_bytes(content)
    _prune(client_id)
    return _info(path)


def _prune(client_id: str) -> None:
    files = sorted(client_dir(client_id).glob("cashier_*.db"), reverse=True)
    for old in files[MAX_BACKUPS_PER_CLIENT:]:
        old.unlink()


def list_backups(client_id: str) -> List[dict]:
    files = sorted(client_dir(client_id).glob("cashier_*.db"), reverse=True)
    return [_info(f) for f in files]


def delete_client(client_id: str) -> None:
    base = DATA_DIR.resolve()
    d = (base / client_id).resolve()
    if base not in d.parents:
        raise ValueError("Invalid client_id")
    if d.exists():
        shutil.rmtree(d)


def resolve_backup_path(client_id: str, filename: str) -> Path:
    if not FILENAME_RE.match(filename):
        raise ValueError("Invalid filename")
    base = client_dir(client_id).resolve()
    path = (base / filename).resolve()
    if base not in path.parents:
        raise ValueError("Invalid filename")
    if not path.is_file():
        raise FileNotFoundError(filename)
    return path
