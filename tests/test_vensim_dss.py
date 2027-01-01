"""vensim-script：Vensim DSS 原生结果图的 .cin/.vgd/.cmd。"""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "vensim-skill"
sys.path.insert(0, str(SKILL / "scripts"))

from vensim_dss import command_vensim_script  # noqa: E402

MODEL = SKILL / "assets" / "examples" / "inventory_zh.mdl"
SPEC = SKILL / "assets" / "templates" / "inventory_scenarios.json"


def test_writes_change_files_graphs_and_command_script(tmp_path):
    out = tmp_path / "dss"
    assert command_vensim_script(MODEL, SPEC, [], out) == 0
    cmd = (out / "run_all.cmd").read_text(encoding="utf-8").splitlines()
    assert cmd[0].startswith("SPECIAL>LOADMODEL|")
    assert cmd[1] == "SPECIAL>CLEARRUNS"
    assert cmd.count("MENU>RUN|O") == 3  # 空参数情景即基准，不重复跑
    assert "SIMULATE>READCIN|scenario_02.cin" in cmd
    assert cmd[-1] == "SPECIAL>READCUSTOM|graphs.vgd"
    assert (out / "scenario_02.cin").read_text(encoding="utf-8").strip() == "调整时间 = 2"
    vgd = (out / "graphs.vgd").read_text(encoding="utf-8")
    assert vgd.count(":GRAPH") == 2 and vgd.count(":DATASET") == 6
    assert ":LABEL" not in vgd
    assert ":DATASET 基准|基准" in vgd or ":DATASET base|基准" in vgd
    assert (out / "run_all.cmd").read_bytes().count(b"\r\n") == len(cmd)


def test_rejects_unknown_parameter_and_existing_output(tmp_path):
    spec = tmp_path / "bad.json"
    spec.write_text(
        json.dumps(
            {
                "mode": "scenarios",
                "variables": ["库存"],
                "scenarios": [{"name": "a", "params": {"不存在": 1}}],
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="数值常量"):
        command_vensim_script(MODEL, spec, [], tmp_path / "x")
    out = tmp_path / "dss"
    command_vensim_script(MODEL, SPEC, [], out)
    with pytest.raises(ValueError, match="已存在"):
        command_vensim_script(MODEL, SPEC, [], out)


def test_falls_back_to_absolute_model_path_across_drives(tmp_path, monkeypatch):
    import vensim_dss

    def _cross_drive(*_args, **_kwargs):
        raise ValueError("path is on mount 'D:', start on mount 'C:'")

    monkeypatch.setattr(vensim_dss.os.path, "relpath", _cross_drive)
    out = tmp_path / "dss"
    assert command_vensim_script(MODEL, SPEC, [], out) == 0
    first = (out / "run_all.cmd").read_text(encoding="utf-8").splitlines()[0]
    assert first == f"SPECIAL>LOADMODEL|{Path(MODEL).resolve()}"


def test_vgd_uses_official_keywords_and_rejects_commas(tmp_path):
    import vensim_dss

    spec = {
        "mode": "scenarios",
        "variables": ["库存"],
        "scenarios": [
            {"name": "基准", "params": {}},
            {"name": "高温", "params": {"调整时间": 2}},
        ],
    }
    files = vensim_dss.build_files(MODEL, spec, ["库存"])
    assert ":LABEL" not in files["graphs.vgd"]
    assert ":DATASET 高温|高温" in files["graphs.vgd"]
    assert files["run_all.cmd"].splitlines()[-1] == "SPECIAL>READCUSTOM|graphs.vgd"
    bad = {**spec, "scenarios": [{"name": "高温,干燥", "params": {"调整时间": 2}}]}
    with pytest.raises(ValueError, match="逗号"):
        vensim_dss.build_files(MODEL, bad, ["库存"])


def test_vensim11_headless_adds_stop_on_error_and_readme(tmp_path):
    out = tmp_path / "dss11"
    assert command_vensim_script(MODEL, SPEC, [], out, vensim11=True, headless=True) == 0
    cmd = (out / "run_all.cmd").read_text(encoding="utf-8").splitlines()
    assert cmd[2] == "SPECIAL>CONTINUEONERROR|2"
    assert "CONTINUEONERROR|2" in (out / "README.txt").read_text(encoding="utf-8")
    headless = (out / "run_headless.txt").read_text(encoding="utf-8")
    assert "-headless run_all.cmd" in headless
    # 默认（Vensim 9/10 旧版语义）脚本保持原样，不带 11 专属行
    old_out = tmp_path / "dss_old"
    command_vensim_script(MODEL, SPEC, [], old_out)
    old_cmd = (old_out / "run_all.cmd").read_text(encoding="utf-8").splitlines()
    assert old_cmd[2] != "SPECIAL>CONTINUEONERROR|2"
    assert not (old_out / "run_headless.txt").exists()
