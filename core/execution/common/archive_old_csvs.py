#!/usr/bin/env python3
"""
Archive old CSV files (tutor-quiz format) to keep the folder tidy.
Part of Layer 3: Execution (deterministic scripts).
"""

import argparse
import shutil
import sys
from pathlib import Path
from datetime import datetime


def archive_old_csvs(csv_dir: Path, archive_dir: Path = None, dry_run: bool = False):
    """
    Archive old CSV files (not ending with _new.csv) to archive directory.
    
    Args:
        csv_dir: Directory containing CSV files
        archive_dir: Archive directory (default: csv_dir/archive)
        dry_run: If True, only show what would be archived without moving files
    """
    if not csv_dir.exists():
        print(f"Error: Directory not found: {csv_dir}", file=sys.stderr)
        return False
    
    # Default archive directory
    if archive_dir is None:
        archive_dir = csv_dir / "archive" / datetime.now().strftime("%Y%m%d")
    else:
        archive_dir = Path(archive_dir)
    
    # Find all CSV files that are NOT the new format (_new.csv)
    csv_files = [f for f in csv_dir.glob("*.csv") if not f.name.endswith("_new.csv")]
    
    if not csv_files:
        print(f"No old CSV files found in {csv_dir}")
        return True
    
    if dry_run:
        print(f"[DRY RUN] Would archive {len(csv_files)} files to {archive_dir}:")
        for f in csv_files:
            print(f"  - {f.name}")
        return True
    
    # Create archive directory
    archive_dir.mkdir(parents=True, exist_ok=True)
    
    # Move files
    archived_count = 0
    for csv_file in csv_files:
        try:
            dest = archive_dir / csv_file.name
            shutil.move(str(csv_file), str(dest))
            archived_count += 1
            print(f"Archived: {csv_file.name} -> {dest}")
        except Exception as e:
            print(f"Error archiving {csv_file.name}: {e}", file=sys.stderr)
    
    print(f"\nArchived {archived_count} of {len(csv_files)} CSV files to {archive_dir}")
    return True


def main():
    parser = argparse.ArgumentParser(
        description="Archive old CSV files (tutor-quiz format) to keep folder tidy"
    )
    parser.add_argument(
        "--input",
        default="output/csv",
        help="Directory containing CSV files (default: output/csv)"
    )
    parser.add_argument(
        "--archive-dir",
        help="Archive directory (default: input/archive/YYYYMMDD)"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would be archived without actually moving files"
    )
    
    args = parser.parse_args()
    
    csv_dir = Path(args.input)
    archive_dir = Path(args.archive_dir) if args.archive_dir else None
    
    success = archive_old_csvs(csv_dir, archive_dir, args.dry_run)
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()

