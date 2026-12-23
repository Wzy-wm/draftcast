#!/usr/bin/env python3
"""Install DraftCast's bundled Agent Skills into any coding agent's skills directory.

Dry-run by default. Pass `--apply` to link (or `--copy` to copy) bundled skills:
  - skills/draftcast
  - skills/course-exam-workflow

Usage:
    python3 scripts/install_skills.py --target ~/.claude/skills
    python3 scripts/install_skills.py --target ~/.claude/skills --apply
    python3 scripts/install_skills.py --target ~/.gemini/config/skills --apply
    python3 scripts/install_skills.py --target ~/.codex/skills --apply
    python3 scripts/install_skills.py --target ~/.agents/skills --copy --apply
"""

from __future__ import annotations

import argparse
import shutil
import sys
from datetime import datetime
from pathlib import Path
from typing import List, Sequence

ROOT = Path(__file__).resolve().parents[1]
SKILLS_ROOT = ROOT / "skills"


def discover_skills(skills_root: Path = SKILLS_ROOT) -> List[Path]:
    """Return sorted skill directories under skills/ containing SKILL.md."""
    if not skills_root.is_dir():
        return []
    return sorted(p.parent for p in skills_root.glob("*/SKILL.md"))


def install_skills(
    skills: Sequence[Path],
    target_dir: Path,
    *,
    apply: bool = False,
    copy_mode: bool = False,
) -> List[str]:
    """Plan or apply symlink/copy installation of bundled skills."""
    actions: List[str] = []
    target = target_dir.expanduser().resolve()
    if apply:
        target.mkdir(parents=True, exist_ok=True)

    verb = "COPY" if copy_mode else "LINK"
    stamp = datetime.now().strftime("%Y%m%dT%H%M%S")

    for src in skills:
        dst = target / src.name
        if dst.is_symlink() or dst.exists():
            if not copy_mode and dst.is_symlink() and dst.resolve() == src.resolve():
                actions.append(f"OK     {dst} -> {src} (already linked)")
                continue
            backup = target / f"{src.name}.bak-{stamp}"
            actions.append(f"BACKUP {dst} -> {backup}")
            if apply:
                dst.rename(backup)

        actions.append(f"{verb:<6} {dst} <- {src}")
        if apply:
            if copy_mode:
                shutil.copytree(src, dst)
            else:
                dst.symlink_to(src, target_is_directory=True)

    return actions


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Install DraftCast bundled Agent Skills into your agent's skills directory."
    )
    parser.add_argument(
        "--target",
        action="append",
        required=True,
        help="Target skills directory (repeatable), e.g. ~/.claude/skills or ~/.gemini/config/skills",
    )
    parser.add_argument(
        "--skill",
        action="append",
        help="Install only specific skill name(s) (default: all bundled skills)",
    )
    parser.add_argument(
        "--copy",
        action="store_true",
        help="Copy files instead of creating symlinks (useful on Windows without symlink privileges)",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Actually apply changes (omit for a safe dry-run preview)",
    )
    args = parser.parse_args(argv)

    all_skills = discover_skills()
    if not all_skills:
        print(f"No skills found under {SKILLS_ROOT}", file=sys.stderr)
        return 1

    if args.skill:
        wanted = set(args.skill)
        skills = [s for s in all_skills if s.name in wanted]
        missing = wanted - {s.name for s in skills}
        if missing:
            print(f"Unknown skill(s): {', '.join(sorted(missing))}", file=sys.stderr)
            return 1
    else:
        skills = all_skills

    mode_label = "APPLY" if args.apply else "DRY-RUN"
    print(f"[DraftCast Skills Installer · {mode_label}]")
    for raw_target in args.target:
        target_path = Path(raw_target)
        for line in install_skills(skills, target_path, apply=args.apply, copy_mode=args.copy):
            print(" ", line)

    if not args.apply:
        print("\nDry-run only. Re-run with --apply to install.")
    else:
        first_target = args.target[0]
        print(
            "\nDone! Strongly recommended companion methodology skills (Fun10165/agile-learning-example):\n"
            "  git clone https://github.com/Fun10165/agile-learning-example.git\n"
            f"  cd agile-learning-example && python3 scripts/link_skills.py --target {first_target} --apply"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
