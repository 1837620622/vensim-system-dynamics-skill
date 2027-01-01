"""2.9.0：目标驱动流程（goal run）与标准结构模板库。

端到端用例覆盖两个不同类型的模型（一阶衰减、S 形扩散），校准所用的观测数据由测试内
模拟生成并只在测试目录使用（合成测试数据，不是真实观测）。
"""

import csv
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills/vensim-skill"
SCRIPTS = SKILL / "scripts"
sys.path.insert(0, str(SCRIPTS))

import skill_cli  # noqa: E402
from goal import GoalError, instantiate_molecule, load_goal, load_molecule, run_goal  # noqa: E402

MOLECULES = ["first_order_decay", "s_shaped_diffusion", "inventory_control", "third_order_delay"]


def write_goal(tmp_path, name, payload):
    path = tmp_path / name
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def test_molecules_instantiate_and_build_strict(tmp_path):
    for name in MOLECULES:
        molecule = load_molecule(name)
        spec = instantiate_molecule(molecule)
        text = json.dumps(spec, ensure_ascii=False)
        assert "{{" not in text
        spec_path = tmp_path / f"{name}.json"
        spec_path.write_text(text, encoding="utf-8")
        model = tmp_path / f"{name}.mdl"
        assert skill_cli.main(["build", str(spec_path), "--output", str(model)]) == 0, name
        assert skill_cli.main(["check", str(model), "--strict"]) == 0, name
        assert skill_cli.main(["visual", str(model), "--strict"]) == 0, name
    with pytest.raises(GoalError, match="没有参数"):
        instantiate_molecule(load_molecule("first_order_decay"), {"不存在": 1})


def test_goal_spec_validation(tmp_path):
    assert load_goal(SKILL / "assets/templates/goal_template.json")["title"]
    bad = write_goal(tmp_path, "bad.json", {"title": "x", "model": {"spec": "a", "mdl": "b"}})
    with pytest.raises(GoalError, match="之一"):
        load_goal(bad)
    bad.write_text(json.dumps({"title": "", "model": {"molecule": "first_order_decay"}}))
    with pytest.raises(GoalError, match="title"):
        load_goal(bad)
    bad.write_text(json.dumps({"title": "x", "model": {"molecule": "m"}, "unknown": 1}))
    with pytest.raises(GoalError, match="未知字段"):
        load_goal(bad)


def test_goal_check_cli(tmp_path, capsys):
    assert (
        skill_cli.main(
            [
                "goal",
                "run",
                str(ROOT / "skills/vensim-skill/assets/templates/goal_template.json"),
                "--check",
            ]
        )
        == 0
    )
    report = json.loads(capsys.readouterr().out)
    assert report["valid"] is True and report["model_forms"] == ["molecule"]
    assert "report" in report["stages"]


def test_goal_failure_stops_and_leaves_later_stages_skipped(tmp_path):
    goal_path = write_goal(
        tmp_path,
        "unsigned.json",
        {
            "title": "未标极性模型应在严格检查失败",
            "model": {"mdl": "assets/reference_models/teacup.mdl"},
            "outputs": {"variables": ["Teacup Temperature"]},
            "acceptance": {"strict_check": True, "strict_visual": False},
        },
    )
    summary = run_goal(goal_path, tmp_path / "out", log=lambda *_: None)
    assert summary["status"] == "failed"
    assert summary["stages"]["validate"]["status"] == "failed"
    assert summary["stages"]["study"]["status"] == "skipped"
    assert summary["stages"]["report"]["status"] == "skipped"
    assert not (tmp_path / "out/report.md").exists()


def test_goal_manual_stage_blocked_on_this_platform(tmp_path):
    if sys.platform == "win32":
        pytest.skip("非 Windows 才按平台判定 blocked")
    base = {
        "title": "manual 阶段在非 Windows 上 blocked",
        "model": {"molecule": "first_order_decay"},
        "outputs": {"variables": ["库存"], "sizes": ["1080p"], "styles": ["default"]},
        "acceptance": {"strict_check": False, "strict_visual": False},
        "manual": {
            "enabled": True,
            "procedure": str(SKILL / "assets/procedures/quickstart_inventory_zh.json"),
        },
    }
    pytest.importorskip("matplotlib")
    summary = run_goal(
        write_goal(tmp_path, "g1.json", base), tmp_path / "out1", log=lambda *_: None
    )
    assert summary["status"] == "passed"
    assert summary["stages"]["manual"]["status"] == "blocked"
    assert "非 Windows" in summary["stages"]["manual"]["detail"]["reason"]
    base["manual"]["required"] = True
    summary = run_goal(
        write_goal(tmp_path, "g2.json", base), tmp_path / "out2", log=lambda *_: None
    )
    assert summary["status"] == "failed"


def test_goal_end_to_end_first_order_decay_with_4k(tmp_path):
    pytest.importorskip("matplotlib")
    goal_path = write_goal(
        tmp_path,
        "decay.json",
        {
            "title": "一阶衰减参数敏感性",
            "description": "比较衰减时间变化 ±20% 的库存轨迹。",
            "model": {"molecule": "first_order_decay", "parameters": {"衰减时间": 4}},
            "study": {
                "mode": "perturb",
                "variables": ["库存"],
                "parameters": ["衰减时间"],
                "changes": [-0.2, 0.2],
            },
            "outputs": {
                "variables": ["库存"],
                "formats": ["png", "svg"],
                "sizes": ["1080p", "4k"],
                "styles": ["report"],
                "plots": ["lines"],
            },
            "acceptance": {
                "diagnose_errors": 0,
                "diagnose_warnings_max": 0,
                "strict_check": True,
                "strict_visual": True,
                "dt_check": True,
                "dt_tolerance": 0.01,
            },
        },
    )
    out = tmp_path / "goal_out"
    summary = run_goal(goal_path, out, log=lambda *_: None)
    assert summary["status"] == "passed", json.dumps(summary["stages"], ensure_ascii=False)[:1500]
    for stage in ("plan", "model", "validate", "study", "export", "report"):
        assert summary["stages"][stage]["status"] == "passed", stage
    assert summary["stages"]["calibrate"]["status"] == "skipped"
    figures = summary["stages"]["study"]["detail"]["figures"]
    dims = {(item["width"], item["height"]) for item in figures}
    assert (1920, 1080) in dims and (3840, 2160) in dims
    assert any(Path(item["file"]).suffix == ".svg" for item in figures) or list(
        (out / "stages/study/figures").glob("*.svg")
    )
    report_md = (out / "report.md").read_text(encoding="utf-8")
    assert "一阶衰减参数敏感性" in report_md and "模型参数" in report_md and "数值常量" in report_md
    assert "衰减时间" in report_md and "阶段结果" in report_md
    assert (out / "report.html").is_file() and (out / "goal_summary.json").is_file()
    parameters = json.loads((out / "stages/export/parameters.json").read_text(encoding="utf-8"))
    assert parameters["constants"]["衰减时间"]["value"] == 4
    assert parameters["stocks"]["库存"]["initial"] == "初始库存"
    assert (out / "stages/export/base.csv").is_file()
    run_meta = json.loads((out / "stages/export/base.csv.run.json").read_text(encoding="utf-8"))
    assert run_meta["status"] == "completed" and run_meta["model_constants"]
    # 已存在输出目录拒绝重跑；--resume 复用通过阶段
    with pytest.raises(GoalError, match="已有 goal 运行"):
        run_goal(goal_path, out, log=lambda *_: None)
    resumed = run_goal(goal_path, out, resume=True, log=lambda *_: None)
    assert resumed["status"] == "passed"
    assert resumed["stages"]["validate"]["status"] == "passed"
    assert resumed["stages"]["study"]["detail"]["figures"]


def test_goal_end_to_end_s_shaped_with_calibration(tmp_path):
    pytest.importorskip("matplotlib")
    pytest.importorskip("scipy")
    # 合成观测数据：用“真值”参数（接触率 0.25、广告率 0.01）模拟，隔点取样，仅作测试数据
    true_spec = instantiate_molecule(
        load_molecule("s_shaped_diffusion"), {"接触率": 0.25, "广告率": 0.01}
    )
    spec_path = tmp_path / "true_spec.json"
    spec_path.write_text(json.dumps(true_spec, ensure_ascii=False), encoding="utf-8")
    true_mdl = tmp_path / "true.mdl"
    assert skill_cli.main(["build", str(spec_path), "--output", str(true_mdl)]) == 0
    observed_csv = tmp_path / "observed.csv"
    assert (
        skill_cli.main(
            ["simulate", str(true_mdl), "--var", "采用者", "--output", str(observed_csv)]
        )
        == 0
    )
    rows = list(csv.reader(observed_csv.read_text(encoding="utf-8-sig").splitlines()))
    sampled = tmp_path / "observed_sampled.csv"
    with sampled.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(rows[0])
        writer.writerows(row for index, row in enumerate(rows[1:]) if index % 2 == 0)
    goal_path = write_goal(
        tmp_path,
        "shaped.json",
        {
            "title": "S 形扩散校准与情景对比",
            "description": "观测数据为测试内用真值参数生成的合成数据。",
            "model": {
                "molecule": "s_shaped_diffusion",
                "parameters": {"接触率": 0.3, "广告率": 0.02},
            },
            "calibration": {
                "data": str(sampled),
                "spec": {
                    "parameters": {"接触率": [0.1, 0.6], "广告率": [0.002, 0.05]},
                    "time_unit": "Month",
                    "seed": 7,
                    "max_evaluations": 80,
                    "population_size": 6,
                    "tolerance": 1e-6,
                    "targets": [{"variable": "采用者", "unit": "人", "weight": 1.0, "scale": 500}],
                },
            },
            "study": {
                "mode": "scenarios",
                "variables": ["采用者"],
                "scenarios": [
                    {"name": "基准", "params": {}},
                    {"name": "广告减半", "params": {"广告率": 0.005}},
                ],
            },
            "outputs": {
                "variables": ["采用者"],
                "formats": ["png"],
                "sizes": ["1080p"],
                "styles": ["report"],
                "plots": ["lines"],
            },
            "acceptance": {
                "diagnose_errors": 0,
                "diagnose_warnings_max": 0,
                "strict_check": True,
                "strict_visual": True,
                "dt_check": True,
                "dt_tolerance": 0.01,
            },
        },
    )
    out = tmp_path / "goal_shaped"
    summary = run_goal(goal_path, out, log=lambda *_: None)
    assert summary["status"] == "passed", json.dumps(summary["stages"], ensure_ascii=False)[:2000]
    assert summary["stages"]["calibrate"]["status"] == "passed"
    best = summary["stages"]["calibrate"]["detail"]["best_parameters"]
    assert 0.12 <= best["接触率"] <= 0.45
    assert 0.002 <= best["广告率"] <= 0.035
    assert (out / "stages/calibrate/best.csv").is_file()
    assert summary["stages"]["study"]["status"] == "passed"
    assert summary["stages"]["export"]["status"] == "passed"
    assert summary["stages"]["report"]["status"] == "passed"
    run_settings = json.loads((out / "stages/export/run_settings.json").read_text(encoding="utf-8"))
    assert run_settings["calibration"]["best_parameters"] == best
    assert run_settings["experiment"]["runs"]
    report_md = (out / "report.md").read_text(encoding="utf-8")
    assert "校准结果" in report_md and "接触率" in report_md
