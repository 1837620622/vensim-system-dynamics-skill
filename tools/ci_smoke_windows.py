#!/usr/bin/env python3
"""在 GitHub Actions 的 Windows 主机上用真实 Vensim PLE 做一次冒烟测试（可选）。

需要仓库 Actions 密钥（环境变量）`VENSIM_PLE_SETUP_URL`：官方 Vensim PLE 安装包的下载地址。
密钥缺失时打印说明并以“跳过”状态退出 0（不会伪装成通过）。存在时：

1. 下载安装包并校验大小与 SHA-256（参考值写在下面，来自公开的 Vensim PLE 11.1.0 x64 安装包）；
2. Inno Setup 静默安装到用户可写目录（/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /SP- /CURRENTUSER）；
3. 运行技能自带的 `vensim-info` 与 `vensim-selftest`（打开示例 → Check Model → Units Check → 仿真 → 截图 → 小手册）；
4. 检查截图是否可用（无交互桌面的 Windows 主机可能全黑/全同色），把手册、截图与结论写到 `smoke-artifacts/`。

许可证边界：Vensim PLE 免费用于个人学习与教育用途（商业用途有 90 天评估期，之后需购买许可），
由使用仓库密钥的人自行确认用途；本脚本不代替使用者接受任何许可协议，仅执行静默安装而已。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import struct
import subprocess  # nosec B404 - 调用本机安装包与技能入口
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL_DIR = ROOT / "skills/vensim-skill"

# 公开的 Vensim PLE 11.1.0 Windows x64 官方安装包（Inno Setup）参考值
EXPECTED_SIZE = 135_615_984
EXPECTED_SHA256 = "43e2a9b0e3a866fe828f35c411b7f92ca769622619652e269b6c28d3341634b6"
USER_AGENT = (
    "vensim-skill-smoke-test/1.0 (https://github.com/1837620622/vensim-system-dynamics-skill)"
)
INSTALL_FLAGS = ["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/SP-", "/CURRENTUSER"]


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--output-dir", type=Path, default=ROOT / "smoke-artifacts")
    parser.add_argument("--download-dir", type=Path, default=None)
    parser.add_argument("--install-dir", type=Path, default=None)
    parser.add_argument("--timeout", type=int, default=600)
    return parser.parse_args(argv)


def check_setup(path: Path) -> dict:
    """校验安装包大小与 SHA-256；返回 {ok, size, sha256, problems}。"""
    path = Path(path)
    if not path.is_file():
        return {"ok": False, "size": None, "sha256": None, "problems": [f"安装包不存在: {path}"]}
    raw = path.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    problems = []
    if len(raw) != EXPECTED_SIZE:
        problems.append(f"大小不符: 实际 {len(raw)}，期望 {EXPECTED_SIZE}")
    if digest != EXPECTED_SHA256:
        problems.append(f"SHA-256 不符: 实际 {digest}，期望 {EXPECTED_SHA256}")
    return {"ok": not problems, "size": len(raw), "sha256": digest, "problems": problems}


def download_setup(url: str, dest: Path, timeout: int = 600) -> dict:
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=60) as response, dest.open("wb") as stream:  # noqa: S310  # nosec B310 - URL 来自仓库密钥
        while True:
            chunk = response.read(1024 * 1024)
            if not chunk:
                break
            stream.write(chunk)
    return check_setup(dest)


def find_vensim_exe(install_dir: Path) -> str | None:
    if not install_dir or not Path(install_dir).is_dir():
        return None
    for pattern in ("vensim*.exe", "Vensim*.exe"):
        for item in sorted(Path(install_dir).rglob(pattern)):
            if item.is_file():
                return str(item)
    return None


def run_command(command, timeout=600, cwd=None):
    """运行子进程并返回 {returncode, stdout, stderr}；找不到解释器时不抛异常。"""
    try:
        completed = subprocess.run(  # noqa: S603  # nosec B603 - 命令为列表
            [str(part) for part in command],
            cwd=str(cwd) if cwd else None,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            env={**os.environ, "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8"},
            check=False,
        )
        return {
            "returncode": completed.returncode,
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"returncode": -1, "stdout": "", "stderr": f"{type(exc).__name__}: {exc}"}


def png_dimensions(path: Path) -> tuple[int, int] | None:
    data = Path(path).read_bytes()
    if len(data) < 24 or data[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    return struct.unpack(">II", data[16:24])


def screenshot_status(path: Path) -> dict:
    """判断截图是否可用（与 vensim_driver.image_is_uniform 相同口径，Pillow 缺失时 unverified）。"""
    dims = png_dimensions(path)
    row = {
        "file": str(path),
        "width": dims[0] if dims else None,
        "height": dims[1] if dims else None,
    }
    try:
        from PIL import Image
    except ImportError:
        row.update({"usable": None, "reason": "未安装 Pillow，未检查是否全黑"})
        return row
    with Image.open(path) as image:
        gray = image.convert("L")
        low, high = gray.getextrema()
    if low == high:
        row.update({"usable": False, "reason": f"截图全部为同一灰度 {low}（无交互桌面会话时常见）"})
    elif high - low <= 3 and high <= 8:
        row.update({"usable": False, "reason": f"截图接近全黑（灰度 {low}–{high}）"})
    else:
        row.update({"usable": True, "reason": f"截图有内容（灰度 {low}–{high}）"})
    return row


def organize_artifacts(source_dir: Path, output_dir: Path) -> list[str]:
    """把自检产物（手册、截图、报告）复制到输出目录，返回复制的文件列表。"""
    source_dir = Path(source_dir)
    output_dir = Path(output_dir)
    copied = []
    if not source_dir.is_dir():
        return copied
    output_dir.mkdir(parents=True, exist_ok=True)
    for name in ("manual.md", "manual.html", "manual.json", "selftest_report.json"):
        src = source_dir / name
        if src.is_file():
            shutil.copy2(src, output_dir / name)
            copied.append(name)
    images = source_dir / "images"
    if images.is_dir():
        target = output_dir / "images"
        target.mkdir(parents=True, exist_ok=True)
        for image in sorted(images.glob("*.png")):
            shutil.copy2(image, target / image.name)
            copied.append(f"images/{image.name}")
    return copied


def read_skip_reason(env) -> str | None:
    url = (env.get("VENSIM_PLE_SETUP_URL") or "").strip()
    if sys.platform != "win32":
        return f"非 Windows 平台（{sys.platform}），跳过真实 Vensim 冒烟测试"
    if not url:
        return "未配置 VENSIM_PLE_SETUP_URL 密钥，跳过真实 Vensim 冒烟测试（这不是通过）"
    return None


def write_report(output_dir: Path, report: dict) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "smoke_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def run_selftest(output_dir: Path, exe: str | None, timeout: int) -> dict:
    command = [sys.executable, str(SKILL_DIR / "scripts/skill_cli.py"), "vensim-selftest"]
    command += ["--output-dir", str(output_dir / "selftest")]
    if exe:
        command += ["--vensim-exe", exe, "--edition", "ple"]
    return run_command(command, timeout=timeout)


def main(argv=None, env=None) -> int:
    args = parse_args(argv)
    env = os.environ if env is None else env
    output_dir = Path(args.output_dir)
    skip = read_skip_reason(env)
    if skip:
        report = {"status": "skipped", "reason": skip, "screenshots": [], "checks": []}
        write_report(output_dir, report)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0
    url = env["VENSIM_PLE_SETUP_URL"].strip()
    download_dir = Path(args.download_dir) if args.download_dir else output_dir / "download"
    install_dir = Path(args.install_dir) if args.install_dir else Path.home() / "VensimPLE"
    report = {
        "status": "failed",
        "reason": "",
        "download": None,
        "install": None,
        "vensim_info": None,
        "selftest": None,
        "screenshots": [],
        "checks": [],
        "checks_usable": False,
    }
    try:
        setup_path = download_dir / "VensimPLEx64Setup.exe"
        download = download_setup(url, setup_path, args.timeout)
        report["download"] = download
        report["checks"].append({"name": "安装包大小与 SHA-256", "pass": download["ok"]})
        if not download["ok"]:
            report["reason"] = "安装包校验失败: " + "; ".join(download["problems"])
            write_report(output_dir, report)
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return 1
        install = run_command(
            [setup_path, *INSTALL_FLAGS, f"/DIR={install_dir}"], timeout=args.timeout
        )
        report["install"] = {"returncode": install["returncode"], "dir": str(install_dir)}
        report["checks"].append({"name": "Inno Setup 静默安装", "pass": install["returncode"] == 0})
        if install["returncode"] != 0:
            report["reason"] = (
                f"安装失败，退出码 {install['returncode']}: {install['stderr'][:500]}"
            )
            write_report(output_dir, report)
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return 1
        info = run_command(
            [sys.executable, str(SKILL_DIR / "scripts/skill_cli.py"), "vensim-info"], timeout=120
        )
        report["vensim_info"] = {"returncode": info["returncode"], "stdout": info["stdout"][-4000:]}
        exe = find_vensim_exe(install_dir)
        try:
            parsed = json.loads(info["stdout"])
            if parsed.get("candidates"):
                exe = parsed["candidates"][0].get("exe") or exe
        except json.JSONDecodeError:
            pass
        report["vensim_exe"] = exe
        report["checks"].append({"name": "vensim-info 检测到安装", "pass": bool(exe)})
        selftest = run_selftest(output_dir, exe, args.timeout)
        report["selftest"] = {
            "returncode": selftest["returncode"],
            "stdout": selftest["stdout"][-4000:],
            "stderr": selftest["stderr"][-2000:],
        }
        report["checks"].append(
            {"name": "vensim-selftest 退出码 0", "pass": selftest["returncode"] == 0}
        )
        organize_artifacts(output_dir / "selftest", output_dir)
        shots_dir = output_dir / "images"
        if shots_dir.is_dir():
            report["screenshots"] = [screenshot_status(p) for p in sorted(shots_dir.glob("*.png"))]
        report["checks_usable"] = bool(report["screenshots"]) and all(
            item["usable"] is True for item in report["screenshots"]
        )
        if not report["screenshots"]:
            report["screenshot_note"] = "自检没有生成截图文件"
        elif not report["checks_usable"]:
            report["screenshot_note"] = (
                "截图不可用或不完整（无交互桌面的 Windows 主机常见全黑/全同色）；截图已保留为证据"
            )
        else:
            report["screenshot_note"] = "截图可用"
        passed = all(item["pass"] for item in report["checks"])
        report["status"] = "passed" if passed else "failed"
        report["reason"] = "" if passed else "部分检查未通过，见 checks"
        write_report(output_dir, report)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0 if passed else 1
    except Exception as exc:  # noqa: BLE001 - 冒烟脚本要把失败原因写进报告
        report["status"] = "failed"
        report["reason"] = f"{type(exc).__name__}: {exc}"
        write_report(output_dir, report)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
