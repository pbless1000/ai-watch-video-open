#!/usr/bin/env python3
"""
Pack an expert folder into one .zip file the user keeps and can install as a skill.

The zip holds a single top-level folder named after the expert, with SKILL.md
directly inside it. Claude, ChatGPT and Gemini all accept that layout when a
skill is uploaded.

Usage:
    python package_expert.py experts/expert-my-topic
    python package_expert.py experts/expert-my-topic --out some/other/folder
"""
import argparse
import re
import sys
import zipfile
from pathlib import Path

SKIP_NAMES = {".DS_Store", "Thumbs.db"}
SKIP_DIRS = {"__pycache__", ".git"}
NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")


def read_frontmatter(skill_md: Path) -> dict:
    lines = skill_md.read_text(encoding="utf-8").splitlines()
    if not lines or lines[0].strip() != "---":
        return {}
    fields = {}
    for line in lines[1:]:
        if line.strip() == "---":
            break
        key, sep, value = line.partition(":")
        if sep and key.strip() and not key.startswith((" ", "\t")):
            fields[key.strip()] = value.strip().strip("'\"")
    return fields


def check(folder: Path, files: list) -> list:
    problems = []
    skill_md = folder / "SKILL.md"
    if not skill_md.is_file():
        return [f"There is no SKILL.md directly inside {folder.name}/."]
    fields = read_frontmatter(skill_md)
    name = fields.get("name", "")
    description = fields.get("description", "")
    if not name:
        problems.append("SKILL.md has no 'name:' line at the top.")
    elif name != folder.name:
        problems.append(f"The name in SKILL.md ('{name}') must match the folder name ('{folder.name}').")
    if name and (not NAME_RE.match(name) or len(name) > 64):
        problems.append("The name must be lowercase letters, numbers and hyphens only, 64 characters or fewer.")
    if not description:
        problems.append("SKILL.md has no 'description:' line at the top (it must be on one line).")
    elif len(description) > 1024:
        problems.append(f"The description is {len(description)} characters; the limit is 1024.")
    extra = [p for p in files if p.name.lower() == "skill.md" and p != skill_md]
    if extra:
        problems.append("Only one SKILL.md is allowed; also found: "
                        + ", ".join(p.relative_to(folder).as_posix() for p in extra))
    return problems


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("expert_dir", help="the expert's folder, e.g. experts/expert-my-topic")
    ap.add_argument("--out", help="folder to put the zip in (default: next to the expert's folder)")
    args = ap.parse_args()

    folder = Path(args.expert_dir).resolve()
    if not folder.is_dir():
        sys.exit(f"Not a folder: {folder}")

    files = sorted(p for p in folder.rglob("*")
                   if p.is_file() and p.name not in SKIP_NAMES
                   and not SKIP_DIRS.intersection(p.relative_to(folder).parts))
    problems = check(folder, files)
    if problems:
        sys.exit("Can't pack this expert yet:\n- " + "\n- ".join(problems))

    out_dir = Path(args.out).resolve() if args.out else folder.parent
    out_dir.mkdir(parents=True, exist_ok=True)
    zpath = out_dir / f"{folder.name}.zip"
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for p in files:
            info = zipfile.ZipInfo.from_file(p, f"{folder.name}/{p.relative_to(folder).as_posix()}")
            # Plain readable-file permissions: some apps refuse to load stricter ones.
            info.external_attr = 0o100644 << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, p.read_bytes())

    print(f"Packed {len(files)} files into {zpath} ({zpath.stat().st_size / 1024:.0f} KB)")


if __name__ == "__main__":
    main()
