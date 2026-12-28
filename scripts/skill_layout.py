"""Portable skills live at skills/<skill-name>/SKILL.md only.

References live at skills/<skill-name>/references/<reference>.md and must
be linked directly from their owner's SKILL.md. Recursive Markdown scanning
does not make a deeper SKILL.md a supported entrypoint.
"""

from __future__ import annotations

import stat
from collections.abc import Callable, Iterator
from pathlib import Path


def tree_entries(
    root: Path, repo_root: Path, fail: Callable[[str], None]
) -> Iterator[tuple[Path, int]]:
    """Walk without following symlinks or suppressing directory read errors."""
    pending = [root]
    while pending:
        current = pending.pop()
        try:
            entries = sorted(current.iterdir())
        except OSError as error:
            fail(f"{current.relative_to(repo_root)}: directory cannot be read ({error})")
            continue
        for entry in entries:
            try:
                mode = entry.lstat().st_mode
            except OSError as error:
                fail(f"{entry.relative_to(repo_root)}: path cannot be inspected ({error})")
                continue
            yield entry, mode
            if stat.S_ISDIR(mode):
                pending.append(entry)


def check_skill_location(
    path: Path, repo_root: Path, fail: Callable[[str], None]
) -> bool:
    if path.parent.parent != repo_root / "skills":
        fail(
            f"{path.relative_to(repo_root)}: unsupported skill entrypoint. "
            "Only skills/<skill-name>/SKILL.md is supported."
        )
        return False
    return True


def discover_skills(repo_root: Path, fail: Callable[[str], None]) -> list[Path]:
    """Report misplaced entrypoints but keep checking all valid flat skills."""
    skills_dir = repo_root / "skills"
    skills = []
    if skills_dir.is_symlink():
        fail(f"{skills_dir.relative_to(repo_root)}: skills directory is a symlink")
        return []
    for path, mode in tree_entries(skills_dir, repo_root, fail):
        if path.name == "SKILL.md":
            if not check_skill_location(path, repo_root, fail):
                continue
            if not stat.S_ISREG(mode):
                fail(f"{path.relative_to(repo_root)}: SKILL.md must be a regular file without symlinks")
                continue
            skills.append(path)
        elif path.parent == skills_dir and stat.S_ISLNK(mode):
            try:
                target_mode = path.stat().st_mode
            except OSError as error:
                fail(f"{path.relative_to(repo_root)}: symlink target cannot be inspected ({error})")
                continue
            if stat.S_ISDIR(target_mode):
                fail(f"{path.relative_to(repo_root)}: skill directory is a symlink")
    return sorted(skills)
