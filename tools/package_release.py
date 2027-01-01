#!/usr/bin/env python3
"""把 skills/vensim-skill/ 打成可复现的发布压缩包 vensim-skill-v<版本>.zip 并写 SHA256SUMS。

用法（仓库根目录）：

    python tools/package_release.py [--out dist] [--version X.Y.Z]

- 压缩包根目录为 vensim-skill/，内容为 skills/vensim-skill/ 下的全部发布文件；
  不收录 __pycache__、*.pyc、*.backup.mdl、*.layout_report.json、work/、results/。
- 成员按路径排序，时间戳固定为 1980-01-01，同一份源码重复打包得到相同 ZIP 和 SHA-256。
- 打包前校验 pyproject.toml、skills/vensim-skill/SKILL.md、skill_cli.py（或 version.py）
  和两份 README 徽章的版本号一致，不一致直接退出。
"""

from __future__ import annotations

import argparse
import hashlib
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills/vensim-skill"
ZIP_EPOCH = (1980, 1, 1, 0, 0, 0)
EXCLUDED_PARTS = {"__pycache__", "work", "results", ".pytest_cache", ".ruff_cache"}
EXCLUDED_SUFFIXES = {".pyc", ".pyo", ".backup.mdl", ".layout_report.json"}


def declared_version() -> str:
    version_file = SKILL / "scripts/version.py"
    if version_file.is_file():
        match = re.search(
            r'^__version__\s*=\s*["\']([^"\']+)["\']',
            version_file.read_text(encoding="utf-8"),
            re.MULTILINE,
        )
        if match:
            return match.group(1)
    text = (SKILL / "scripts/skill_cli.py").read_text(encoding="utf-8")
    match = re.search(r'^__version__\s*=\s*["\']([^"\']+)["\']', text, re.MULTILINE)
    if not match:
        raise SystemExit("ERROR: 找不到版本号声明")
    return match.group(1)


def version_mismatches(version: str) -> list[str]:
    """核对各处版本号声明；返回不一致的说明列表。"""
    problems = []
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    match = re.search(r'^version\s*=\s*["\']([^"\']+)["\']', pyproject, re.MULTILINE)
    if not match or match.group(1) != version:
        problems.append(f"pyproject.toml 版本不是 {version}")
    skill = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    match = re.search(r"^\s+version:\s*[\"']([^\"']+)[\"']", skill, re.MULTILINE)
    if not match or match.group(1) != version:
        problems.append(f"SKILL.md metadata.version 不是 {version}")
    cli = (SKILL / "scripts/skill_cli.py").read_text(encoding="utf-8")
    if "from version import __version__" not in cli:
        match = re.search(r'^__version__\s*=\s*["\']([^"\']+)["\']', cli, re.MULTILINE)
        if not match or match.group(1) != version:
            problems.append(f"skill_cli.py __version__ 不是 {version}")
    for name in ("README.md", "README.en.md"):
        readme = (ROOT / name).read_text(encoding="utf-8")
        if f"badge/version-{version}-" not in readme:
            problems.append(f"{name} 版本徽章不是 {version}")
    return problems


def release_files() -> list[Path]:
    files = []
    for path in sorted(SKILL.rglob("*")):
        if not path.is_file():
            continue
        relative = path.relative_to(SKILL)
        if any(part in EXCLUDED_PARTS for part in relative.parts):
            continue
        if path.suffix in EXCLUDED_SUFFIXES or path.name.endswith(".backup.mdl"):
            continue
        files.append(path)
    return files


def build_zip(version: str, out_dir: Path) -> tuple[Path, Path, int]:
    out_dir.mkdir(parents=True, exist_ok=True)
    archive = out_dir / f"vensim-skill-v{version}.zip"
    members = release_files()
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for path in members:
            arcname = "vensim-skill/" + path.relative_to(SKILL).as_posix()
            info = zipfile.ZipInfo(arcname, date_time=ZIP_EPOCH)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            zf.writestr(info, path.read_bytes(), compresslevel=9)
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    sums = out_dir / "SHA256SUMS"
    sums.write_text(f"{digest}  {archive.name}\n", encoding="utf-8")
    return archive, sums, len(members)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "dist")
    parser.add_argument("--version", help="期望版本号；不写时读源码里的版本")
    parser.add_argument("--check", action="store_true", help="只校验版本一致，不打包")
    args = parser.parse_args(argv)
    version = args.version or declared_version()
    problems = version_mismatches(version)
    if problems:
        for item in problems:
            print(f"ERROR: {item}", file=sys.stderr)
        return 1
    if args.check:
        print(f"version {version} consistent")
        return 0
    archive, sums, count = build_zip(version, args.out)
    print(f"{archive} ({count} files)")
    print(sums.read_text(encoding="utf-8").strip())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
