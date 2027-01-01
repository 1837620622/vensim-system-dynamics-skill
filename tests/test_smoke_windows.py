"""tools/ci_smoke_windows.py 的非 GUI 逻辑：跳过分支、安装包校验、产物整理与报告字段。"""

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import ci_smoke_windows as smoke  # noqa: E402


def test_skip_when_secret_missing(tmp_path):
    env = {"VENSIM_PLE_SETUP_URL": ""}
    if sys.platform == "win32":
        report_dir = tmp_path / "out"
        assert smoke.main(["--output-dir", str(report_dir)], env=env) == 0
        report = json.loads((report_dir / "smoke_report.json").read_text(encoding="utf-8"))
        assert report["status"] == "skipped"
        assert "VENSIM_PLE_SETUP_URL" in report["reason"]
        assert report["checks"] == []
    else:
        reason = smoke.read_skip_reason(env)
        assert reason and "非 Windows" in reason


def test_missing_url_is_skip_not_pass(tmp_path, monkeypatch):
    monkeypatch.setattr(smoke.sys, "platform", "win32")
    out = tmp_path / "out"
    assert smoke.main(["--output-dir", str(out)], env={}) == 0
    report = json.loads((out / "smoke_report.json").read_text(encoding="utf-8"))
    assert report["status"] == "skipped" and "不是通过" in report["reason"]


def test_setup_checksum_mismatch_fails(tmp_path, monkeypatch):
    monkeypatch.setattr(smoke.sys, "platform", "win32")
    bad = tmp_path / "VensimPLEx64Setup.exe"
    bad.write_bytes(b"not a real installer")
    monkeypatch.setattr(
        smoke, "download_setup", lambda url, dest, timeout=600: smoke.check_setup(bad)
    )
    out = tmp_path / "out"
    assert (
        smoke.main(
            [
                "--output-dir",
                str(out),
                "--download-dir",
                str(tmp_path),
                "--install-dir",
                str(tmp_path / "install"),
            ],
            env={"VENSIM_PLE_SETUP_URL": "https://example.invalid/setup.exe"},
        )
        == 1
    )
    report = json.loads((out / "smoke_report.json").read_text(encoding="utf-8"))
    assert report["status"] == "failed" and "校验失败" in report["reason"]
    assert report["checks"][0]["pass"] is False


def test_check_setup_matches_reference_constants(tmp_path):
    sample = tmp_path / "fake.exe"
    sample.write_bytes(b"x")
    result = smoke.check_setup(sample)
    assert result["ok"] is False and result["size"] == 1
    detail = " ".join(result["problems"])
    assert str(smoke.EXPECTED_SIZE) in detail and smoke.EXPECTED_SHA256[:12] in detail
    missing = smoke.check_setup(tmp_path / "none.exe")
    assert missing["ok"] is False and "不存在" in missing["problems"][0]


def test_organize_artifacts_and_screenshot_status(tmp_path):
    source = tmp_path / "selftest"
    (source / "images").mkdir(parents=True)
    (source / "manual.md").write_text("# 手册", encoding="utf-8")
    (source / "manual.html").write_text("<html></html>", encoding="utf-8")
    (source / "selftest_report.json").write_text("{}", encoding="utf-8")
    png = source / "images/01_launch.png"
    # 纯色 PNG（无 Pillow 时也能读尺寸）
    import struct
    import zlib

    def chunk(kind, data):
        return (
            struct.pack(">I", len(data))
            + kind
            + data
            + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
        )

    raw = b"\x00" * (8 * 4)
    png.write_bytes(
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", 4, 2, 8, 0, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )
    copied = smoke.organize_artifacts(source, tmp_path / "artifacts")
    assert "manual.md" in copied and "images/01_launch.png" in copied
    status = smoke.screenshot_status(png)
    assert status["width"] == 4 and status["height"] == 2
    try:
        import PIL  # noqa: F401

        assert status["usable"] is False and "灰度" in status["reason"]
    except ImportError:
        assert status["usable"] is None
    assert smoke.png_dimensions(png) == (4, 2)
    digest = hashlib.sha256(png.read_bytes()).hexdigest()
    assert len(digest) == 64
