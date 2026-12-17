"""Local SQLite recovery sets. All writes go to a new private directory."""

import argparse
from hashlib import file_digest
import json
from pathlib import Path
import shutil
import sqlite3

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from .config import settings
from .database import engine, require_current_schema
from .models import AccessLink, LoginSession, Receipt, User
from .services.verify import verify


def checksum(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def images(db):
    return [Path(name) for (name,) in db.query(Receipt.file_path).distinct() if name]


def snapshot(source, uploads, destination):
    if source.dialect.name != "sqlite" or not Path(source.url.database or "").is_file():
        raise ValueError("A file-backed SQLite database is required")
    require_current_schema(source)
    destination.mkdir(mode=0o700, parents=False, exist_ok=False)
    photos = destination / "uploads"
    photos.mkdir(mode=0o700)
    database = destination / "suma.db"
    with source.connect() as conn:
        target = sqlite3.connect(database)
        try:
            conn.connection.driver_connection.backup(target)
        finally:
            target.close()
    backup = create_engine(f"sqlite:///{database}")
    try:
        with Session(backup) as db:
            # A restored database must never revive old cookies or links.
            db.query(LoginSession).delete()
            db.query(AccessLink).delete()
            db.commit()
            for image in images(db):
                if image.is_symlink() or image.resolve().parent != uploads.resolve():
                    raise ValueError("Outside receipt storage")
                shutil.copyfile(image, photos / image.name)
    finally:
        backup.dispose()
    files = [database, *photos.iterdir()]
    manifest = {str(path.relative_to(destination)): checksum(path) for path in files}
    (destination / "manifest.json").write_text(json.dumps(manifest, sort_keys=True))
    return verify_copy(destination)


def verify_copy(directory):
    manifest = json.loads((directory / "manifest.json").read_text())
    database = directory / "suma.db"
    photos = directory / "uploads"
    if photos.is_symlink():
        raise ValueError("Unexpected storage link")
    files = [database, *photos.iterdir()] if photos.exists() else [database]
    if any(p.is_symlink() or not p.is_file() for p in files):
        raise ValueError("Unexpected file type")
    if {str(p.relative_to(directory)): checksum(p) for p in files} != manifest:
        raise ValueError("Recovery set checksum mismatch")
    backup = create_engine(f"sqlite:///{database}")
    try:
        require_current_schema(backup)
        with Session(backup) as db:
            conn = db.connection()
            if (
                conn.exec_driver_sql("PRAGMA integrity_check").all() != [("ok",)]
                or conn.exec_driver_sql("PRAGMA foreign_key_check").first()
            ):
                raise ValueError("SQLite integrity error")
            if db.query(LoginSession).first() or db.query(AccessLink).first():
                raise ValueError("Active login material in snapshot")
            refs = images(db)
            if any(not (photos / path.name).is_file() for path in refs):
                raise ValueError("Incomplete receipt archive")
            results = [verify(db, user) for user in db.query(User)]
            if not all(result["ok"] for result in results):
                raise ValueError("Unbalanced recovery set")
            return {
                "users": len(results),
                "entries": sum(r["entries"] for r in results),
                "images": len(refs),
            }
    finally:
        backup.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("operation", choices=["snapshot", "verify"])
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    try:
        if args.operation == "snapshot":
            result = snapshot(engine, Path(settings.upload_dir), args.directory)
        else:
            result = verify_copy(args.directory)
        print(json.dumps(result))
    except Exception:
        raise SystemExit(
            "Recovery check failed. Investigate in a protected environment."
        ) from None
