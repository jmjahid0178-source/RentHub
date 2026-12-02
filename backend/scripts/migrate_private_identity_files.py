"""
Migration utility: relocate or purge legacy identity evidence out of public `/uploads`.

Default mode is DRY-RUN (`--dry-run`). Pass `--execute` to apply changes.
Public product/avatar images under `LOCAL_STORAGE_PATH` (e.g. `uploads/products`,
`uploads/avatars`, and top-level product images) are explicitly preserved.

Usage:
    python scripts/migrate_private_identity_files.py --dry-run
    python scripts/migrate_private_identity_files.py --execute
    python scripts/migrate_private_identity_files.py --execute --purge-legacy
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import settings


def migrate_legacy_identity_files(
    *,
    public_storage_path: str | Path | None = None,
    private_storage_path: str | Path | None = None,
    execute: bool = False,
    purge_legacy: bool = False,
) -> dict:
    """
    Scan `<public_storage_path>/private` (and `/private/identity-verification`) for
    legacy identity verification files that were stored under the static `/uploads` mount.
    """
    public_root = Path(public_storage_path or settings.LOCAL_STORAGE_PATH).resolve()
    private_root = Path(private_storage_path or settings.IDENTITY_PRIVATE_STORAGE_PATH).resolve()

    if private_root == public_root or public_root in private_root.parents:
        raise RuntimeError(
            f"Target private path ({private_root}) must be outside public root ({public_root})."
        )

    legacy_dir = public_root / "private"
    migrated_dest = private_root / "migrated_legacy"

    candidates: list[Path] = []
    if legacy_dir.exists() and legacy_dir.is_dir():
        for p in sorted(legacy_dir.rglob("*")):
            if p.is_file():
                candidates.append(p)

    preserved_public_files: list[str] = []
    if public_root.exists():
        for p in sorted(public_root.rglob("*")):
            if p.is_file() and legacy_dir not in p.parents:
                preserved_public_files.append(str(p.relative_to(public_root)))

    actions: list[dict[str, str]] = []
    for src in candidates:
        rel = src.relative_to(legacy_dir)
        dst = migrated_dest / rel
        if purge_legacy:
            actions.append({"action": "delete" if execute else "would_delete", "source": str(src)})
            if execute:
                src.unlink(missing_ok=True)
        else:
            actions.append(
                {
                    "action": "move" if execute else "would_move",
                    "source": str(src),
                    "destination": str(dst),
                }
            )
            if execute:
                dst.parent.mkdir(parents=True, exist_ok=True)
                try:
                    os.chmod(dst.parent, 0o700)
                except OSError:
                    pass
                shutil.move(str(src), str(dst))
                try:
                    os.chmod(dst, 0o600)
                except OSError:
                    pass

    if execute and legacy_dir.exists():
        # Clean up empty legacy `private` directory under `/uploads`
        remaining_files = [p for p in legacy_dir.rglob("*") if p.is_file()]
        if not remaining_files:
            shutil.rmtree(legacy_dir, ignore_errors=True)

    return {
        "mode": "execute" if execute else "dry_run",
        "purge_legacy": purge_legacy,
        "public_root": str(public_root),
        "private_root": str(private_root),
        "legacy_dir_exists": legacy_dir.exists(),
        "legacy_files_found": len(candidates),
        "preserved_public_files_count": len(preserved_public_files),
        "actions": actions,
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Migrate or purge legacy identity verification files out of public uploads/."
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--dry-run",
        action="store_true",
        default=True,
        help="Preview planned file moves/deletions without modifying disk (default).",
    )
    group.add_argument(
        "--execute",
        action="store_true",
        default=False,
        help="Execute file migration/purge on disk.",
    )
    parser.add_argument(
        "--purge-legacy",
        action="store_true",
        default=False,
        help="Delete legacy private identity files instead of moving them to private_storage.",
    )
    args = parser.parse_args()

    report = migrate_legacy_identity_files(
        execute=args.execute,
        purge_legacy=args.purge_legacy,
    )
    print(f"[identity-migration] mode={report['mode']} legacy_files={report['legacy_files_found']} "
          f"preserved_public_files={report['preserved_public_files_count']}")
    for act in report["actions"]:
        print(" ", act)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
