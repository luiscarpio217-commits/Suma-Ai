"""Upload only verified snapshots through an operator-managed rclone crypt remote."""

from datetime import datetime, timezone
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from uuid import uuid4

from .config import settings
from .database import engine
from .recovery import snapshot


def upload():
    # Dedicated remote name and prefix prevent shell expansion or user paths.
    kinds = subprocess.run(
        ["rclone", "listremotes", "--long"],
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    ).stdout.splitlines()
    if not any(line.split() == ["suma-backup:", "crypt"] for line in kinds):
        raise ValueError("Encrypted remote required")
    with TemporaryDirectory(dir=os.environ["BACKUP_STAGING"]) as temporary:
        folder = Path(temporary) / "set"
        summary = snapshot(engine, Path(settings.upload_dir), folder)
        now = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        remote = f"suma-backup:books/{now}-{uuid4().hex}"
        for operation in (["copy"], ["check", "--download"]):
            subprocess.run(
                ["rclone", *operation, str(folder), remote],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=3600,
                check=True,
            )
        return summary


if __name__ == "__main__":
    try:
        upload()
    except Exception:
        raise SystemExit(
            "Backup failed. Check protected storage and remote configuration."
        ) from None
    print("Encrypted copy verified")
