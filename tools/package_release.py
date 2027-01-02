#!/usr/bin/env python3
"""把 skills/vensim-skill/ 打成可复现的发布压缩包 vensim-skill-v<版本>.zip 并写 SHA256SUMS。

用法（仓库根目录）：

    python tools/package_release.py [--out dist] [--version X.Y.Z] [--check]

- 压缩包根目录为 vensim-skill/，只收录 skills/vensim-skill/ 下 git 跟踪的发布文件；
  不收录 __pycache__、*.pyc、*.backup.mdl、*.layout_report.json、work/、results/，也明确排除
  Vensim 仿真与临时产物：*.vdfx、*.vdf、*.3vmfx、*.out、*.log、*.tmp 以及 .DS_Store/Thumbs.db/AGENTS.md。
- 打包前先验：成员里一旦出现上述禁止扩展名，或（git 检出中）出现未跟踪文件，直接报错退出；
  写入后再次检查 zip 成员表，确保不夹带生成/仿真产物。
- 成员按路径排序，时间戳固定为 1980-01-01，同一份源码重复打包得到相同 ZIP 和 SHA-256。
- 校验 pyproject.toml、skills/vensim-skill/SKILL.md、skill_cli.py（或 version.py）
  和两份 README 徽章的版本号一致；--check 只校验版本与发布文件卫生，不打包。
"""

from __future__ import annotations

import argparse
import hashlib
import re
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills/vensim-skill"
ZIP_EPOCH = (1980, 1, 1, 0, 0, 0)
EXCLUDED_PARTS = {
    "__pycache__",
    "work",
    "results",
    ".pytest_cache",
    ".ruff_cache",
    "build",
    "dist",
    ".git",
}
EXCLUDED_NAMES = {".DS_Store", "Thumbs.db", "AGENTS.md"}
EXCLUDED_SUFFIXES = {
    ".pyc",
    ".pyo",
    ".vdfx",
    ".vdf",
    ".3vmfx",
    ".out",
    ".log",
    ".tmp",
}
# 这些后缀出现在成员列表里即视为生成/仿真/临时产物，直接报错（双保险：先过滤、再断言）
FORBIDDEN_RELEASE_ENDS = (
    ".pyc",
    ".pyo",
    ".backup.mdl",
    ".layout_report.json",
    ".vdfx",
    ".vdf",
    ".3vmfx",
    ".out",
    ".log",
    ".tmp",
)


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


def is_excluded(path: Path) -> bool:
    """生成/仿真/临时产物：不进发布包。"""
    name = path.name
    if path.suffix.lower() in EXCLUDED_SUFFIXES:
        return True
    if name.endswith((".backup.mdl", ".layout_report.json")):
        return True
    return name in EXCLUDED_NAMES


def release_files() -> list[Path]:
    files = []
    for path in sorted(SKILL.rglob("*")):
        if not path.is_file():
            continue
        relative = path.relative_to(SKILL)
        if any(part in EXCLUDED_PARTS for part in relative.parts):
            continue
        if is_excluded(path):
            continue
        files.append(path)
    return files


def _git_tracked_skill_files() -> set[str] | None:
    """git 检出时返回 skills/vensim-skill 下已跟踪文件（仓库相对路径）；非 git 环境返回 None。"""
    if not (ROOT / ".git").exists():
        return None
    try:
        result = subprocess.run(
            ["git", "-C", str(ROOT), "ls-files", "-z", "--", "skills/vensim-skill"],
            capture_output=True,
            check=False,
        )
    except OSError:
        return None
    if result.returncode != 0:
        return None
    return {item for item in result.stdout.decode("utf-8").split("\0") if item}


def verify_release_members(members: list[Path]) -> None:
    """构建前先验：禁止扩展名或未跟踪文件一旦出现在成员列表里即报错。"""
    problems = []
    for path in members:
        relative = path.relative_to(SKILL).as_posix()
        if is_excluded(path) or path.name.lower().endswith(FORBIDDEN_RELEASE_ENDS):
            problems.append(f"禁止收录的生成/仿真产物: {relative}")
    tracked = _git_tracked_skill_files()
    if tracked is not None:
        for path in members:
            repo_relative = path.relative_to(ROOT).as_posix()
            if repo_relative not in tracked:
                problems.append(f"未跟踪文件（不在 git 中）: {path.relative_to(SKILL).as_posix()}")
    if problems:
        raise SystemExit("ERROR: 发布包成员校验失败:\n  " + "\n  ".join(problems))


def build_zip(version: str, out_dir: Path) -> tuple[Path, Path, int]:
    out_dir.mkdir(parents=True, exist_ok=True)
    archive = out_dir / f"vensim-skill-v{version}.zip"
    members = release_files()
    verify_release_members(members)
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for path in members:
            arcname = "vensim-skill/" + path.relative_to(SKILL).as_posix()
            info = zipfile.ZipInfo(arcname, date_time=ZIP_EPOCH)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            zf.writestr(info, path.read_bytes(), compresslevel=9)
    with zipfile.ZipFile(archive) as written:
        for name in written.namelist():
            if name.lower().endswith(FORBIDDEN_RELEASE_ENDS):
                archive.unlink(missing_ok=True)
                raise SystemExit(f"ERROR: 压缩包混入禁止的生成/仿真产物: {name}")
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    sums = out_dir / "SHA256SUMS"
    sums.write_text(f"{digest}  {archive.name}\n", encoding="utf-8")
    return archive, sums, len(members)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "dist")
    parser.add_argument("--version", help="期望版本号；不写时读源码里的版本")
    parser.add_argument("--check", action="store_true", help="只校验版本一致与发布文件卫生，不打包")
    args = parser.parse_args(argv)
    version = args.version or declared_version()
    problems = version_mismatches(version)
    if problems:
        for item in problems:
            print(f"ERROR: {item}", file=sys.stderr)
        return 1
    if args.check:
        members = release_files()
        try:
            verify_release_members(members)
        except SystemExit as exc:
            print(str(exc), file=sys.stderr)
            return 1
        print(f"version {version} consistent ({len(members)} files, clean)")
        return 0
    try:
        archive, sums, count = build_zip(version, args.out)
    except SystemExit as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(f"{archive} ({count} files)")
    print(sums.read_text(encoding="utf-8").strip())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
