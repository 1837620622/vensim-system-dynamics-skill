#!/usr/bin/env python3
"""生成在 Vensim DSS 中出原生结果图的文件。

    vensim-script model.mdl --spec experiment.json --var 变量 [--var ...] --output-dir dss

写出（文件名只用 ASCII，避免命令脚本里的路径编码问题）：

- ``scenario_NN.cin``：有参数变更的情景各一份，NN 是情景在 JSON 里的序号，一行一个
  ``常量 = 数值``；参数为空的情景就是基准，不出 .cin（所以编号可能从 02 开始）；
- ``graphs.vgd``：Vensim 自定义图（Custom Graph），每个变量一张，叠加基准和全部情景；
- ``run_all.cmd``：Vensim 命令脚本，载入模型、依次运行各情景、载入自定义图。运行名取自
  情景名（非字母数字汉字换成下划线）；JSON 里没有参数为空的情景时，另加一个名为
  ``base`` 的基准运行；
- ``README.txt``：在 Vensim DSS 中的使用步骤和运行名对照表。

不写 ``--var`` 时用实验 JSON 的 ``variables``。情景名、标题前缀和模型路径不能含换行等
控制字符（会被当成新的 Vensim 命令行），遇到直接报错。

情景沿用 ``experiment`` 的 JSON（``mode`` 为 ``scenarios``/``perturb``/``grid``，
蒙特卡洛请在 Vensim 里用 Sensitivity 工具）。只写参数变更，不改模型文件。
命令脚本只在 Vensim DSS 中执行（官方 DSS Supplement 把 Command Scripts 列为 DSS 许可功能，
官方论坛确认其他版本不支持）；.cin 变更文件官方标注 Not PLE or PLE Plus。
"""

from __future__ import annotations

import argparse
import json
import os
import re
from pathlib import Path

from mdl_document import MdlDocument, atomic_write, preflight_outputs
from vensim_engine import canonical_name, parse_equations

MAX_SCENARIOS = 40


def _number(value: float) -> str:
    return repr(float(value)) if not float(value).is_integer() else str(int(value))


def _safe(value: str, what: str) -> str:
    """写进 .vgd / .cmd 的文本不能含换行等控制字符，否则会多出一行 Vensim 命令。"""
    if any(ord(char) < 32 or ord(char) == 127 for char in str(value)):
        raise ValueError(f"{what} 不能包含换行或其他控制字符: {value!r}")
    return value


def _quote(name: str) -> str:
    """含逗号、括号等字符的变量名在 Vensim 里要加双引号。"""
    return f'"{name}"' if re.search(r"[^\w\s$]", name) else name


def _vgd_text(value: str, what: str) -> str:
    """写进 .vgd 标题/标签的文本：先拒绝控制字符，再拒绝英文逗号（.vgd 标签以逗号分隔）。"""
    value = _safe(value, what)
    if "," in value:
        raise ValueError(f"{what} 不能包含英文逗号（Vensim .vgd 标签以逗号分隔）: {value!r}")
    return value


def build_files(
    model: Path,
    spec: dict,
    variables: list[str],
    title_prefix: str = "",
    base_dir=None,
    vensim11: bool = False,
    headless: bool = False,
):
    from experiments import experiment_runs

    document = MdlDocument.read(model)
    equations = parse_equations(document.semantic_text, expand=False)
    canonical = {canonical_name(name): name for name in equations}
    baseline = {}
    for name, equation in equations.items():
        try:
            baseline[name] = float(equation.rhs)
        except ValueError:
            continue
    if spec.get("mode") == "monte-carlo":
        raise ValueError("蒙特卡洛请在 Vensim 里用 Sensitivity 工具；这里只生成确定性情景")
    runs = experiment_runs(spec, baseline)
    if len(runs) > MAX_SCENARIOS:
        raise ValueError(f"情景最多 {MAX_SCENARIOS} 个，Vensim 自定义图叠加太多曲线无法辨认")
    for variable in variables:
        if canonical_name(variable) not in canonical:
            raise ValueError(f"模型中没有变量: {variable}")
    _safe(title_prefix, "标题前缀")
    files = {}
    names = []
    for index, run in enumerate(runs, 1):
        _vgd_text(run["name"], "情景名")
        if run["name"].strip().lower() == "base":
            raise ValueError("情景名 base 留给基准运行，请换一个名字")
        lines = []
        for parameter, value in run["params"].items():
            key = canonical_name(parameter)
            if key not in canonical or canonical[key] not in baseline:
                raise ValueError(f"{parameter}: 只能修改模型中的数值常量")
            lines.append(f"{_quote(canonical[key])} = {_number(value)}")
        cin = f"scenario_{index:02d}.cin"
        if lines:
            files[cin] = "\n".join(lines) + "\n"
        names.append((run["name"], cin))
    # 没有参数变更的情景就是基准，不再单独跑 base
    has_base = any(not run["params"] for run in runs)
    labels = ([] if has_base else ["基准"]) + [name for name, _ in names]
    run_names = ([] if has_base else ["base"]) + [
        _run_name(name, i) for i, (name, _) in enumerate(names, 1)
    ]
    cins = ([] if has_base else [None]) + [
        cin if run["params"] else None for (_, cin), run in zip(names, runs, strict=True)
    ]
    graphs = []
    for index, variable in enumerate(variables, 1):
        name = _safe(canonical[canonical_name(variable)], "变量名")
        if "," in name:
            raise ValueError(f"变量名不能包含英文逗号（Vensim .vgd 的 :VAR 以逗号分隔）: {name!r}")
        unit = _safe(equations[name].unit or "", f"{name} 的单位")
        block = [
            f":GRAPH G{index:02d}",
            f":TITLE {_vgd_text(title_prefix + name, '标题')}",
            ":X-AXIS Time",
            ":SCALE",
        ]
        for run_name, label in zip(run_names, labels, strict=True):
            # 官方 Graph Tool Keywords：变量标注写在 :VAR name|label，数据集标注写在 :DATASET run|label，
            # 没有单独的 :LABEL 关键字。
            block += [
                f":VAR {_quote(name)}",
                f":DATASET {_vgd_text(run_name, '运行名')}|{_vgd_text(label, '标签')}",
            ]
            if unit:
                block.append(f":UNITS {unit}")
        graphs.append("\n".join(block))
    files["graphs.vgd"] = "\n\n".join(graphs) + "\n"
    # 路径相对命令脚本所在目录写出，整个文件夹连同模型一起拷到 Windows 上也能用
    base_dir = Path(base_dir) if base_dir is not None else model.parent
    try:
        model_ref = Path(os.path.relpath(model.resolve(), base_dir.resolve())).as_posix()
    except ValueError:
        # Windows 上模型和输出目录不在同一个盘符时无法写相对路径，退回绝对路径
        model_ref = str(model.resolve())
    cmd = [f"SPECIAL>LOADMODEL|{_safe(model_ref, '模型路径')}", "SPECIAL>CLEARRUNS"]
    # Vensim 11（官方 Command Scripts 文档）：SPECIAL>CONTINUEONERROR|2 让脚本在
    # 失败命令处停下并以非零退出码退出（命令行启动的脚本默认也是 2）。旧版
    # Vensim 9/10 脚本保持原样，不带这一行。
    if vensim11 or headless:
        cmd.append("SPECIAL>CONTINUEONERROR|2")
    for cin, run_name in zip(cins, run_names, strict=True):
        if cin is not None:
            cmd.append(f"SIMULATE>READCIN|{cin}")
        cmd += [f"SIMULATE>RUNNAME|{run_name}", "MENU>RUN|O"]
    # 官方 Supported Commands 里载入 .vgd 的命令是 SPECIAL>READCUSTOM（没有 MENU>VGD）
    cmd += ["SPECIAL>READCUSTOM|graphs.vgd"]
    files["run_all.cmd"] = "\n".join(cmd) + "\n"
    mapping = "\n".join(f"  {run}: {label}" for run, label in zip(run_names, labels, strict=True))
    v11_note = (
        "Vensim 11 说明：run_all.cmd 已带 SPECIAL>CONTINUEONERROR|2（命令失败即停止并以非零退出码退出）；"
        "脚本会等待 SPECIAL>LOADMODEL 等长命令完成后再执行下一行。"
        if vensim11 or headless
        else ""
    )
    headless_note = (
        "无界面批处理（Vensim 11 DSS）：用命令行 `vensim -headless run_all.cmd` 启动；"
        "-headless 隐含 -log，所有需要用户确认的提示自动取取消答案，失败时返回非零退出码。"
        if headless
        else ""
    )
    files["README.txt"] = README.format(
        model=model_ref,
        mapping=mapping,
        count=len(variables),
        v11_note=v11_note,
        headless_note=headless_note,
    )
    if headless:
        # 仅生成给批处理调用的说明文件，不猜测本机可执行文件名（venPLE64.exe / Vensim.exe 因版本而异）。
        files["run_headless.txt"] = (
            "Vensim 11 DSS 无界面运行：\n"
            "  1. 打开命令行，进入本目录；\n"
            '  2. "<Vensim 可执行文件>" -headless run_all.cmd ; echo %ERRORLEVEL%\n'
            "     -headless 隐含 -log；任何提示自动取取消答案；脚本失败时退出码非零（CONTINUEONERROR|2）。\n"
            "  3. 运行名相同的 current.vdfx 输出到模型所在目录，结果图先写入 graphs.vgd 再在界面/导出中查看。\n"
            "官方文档：Vensim 11 Command Scripts；本功能属于 DSS 许可范围。\n"
        )
    return files


def _run_name(label: str, index: int) -> str:
    """运行名用作 .vdf 文件名：保留字母数字、汉字和下划线，其余换成下划线。"""
    cleaned = re.sub(r"[^\w]+", "_", label, flags=re.UNICODE).strip("_")
    return cleaned[:40] or f"scenario_{index:02d}"


README = """在 Vensim DSS 中出原生结果图

1. 保持本文件夹与模型的相对位置不变，脚本里的模型路径：{model}
   （相对本文件夹）。Vensim 找不到文件时，把 run_all.cmd 里的路径改成绝对路径。
2. 需要 Vensim DSS（命令脚本是 DSS 许可功能，PLE、PLE Plus、Professional 不支持）。
   在 Vensim DSS 中：File > Open Model 打开 run_all.cmd，或在文本编辑器打开后
   执行 File > Run Command；也可以把 run_all.cmd 作为启动参数传给 Vensim：
   vensim "run_all.cmd"。脚本依次载入模型、清除旧运行、运行基准和各情景，
   最后用 SPECIAL>READCUSTOM 把 graphs.vgd 载入到控制面板 Graphs 页。
3. 打开控制面板 Graphs 页，选择自定义图（从 G01 起共 {count} 张），Display 后可用
   Copy/Save 导出图片；图上曲线编号和图例都是 Vensim 原生绘制。

运行名与情景对应：
{mapping}

说明：
- 每个情景的参数变更在 scenario_XX.cin 里，一行一个“常量 = 数值”，可手工改。
- .cin 变更文件在官方文档里标注 Not PLE or PLE Plus，在 PLE/PLE+ 中不能使用；
  也不支持命令脚本，只能在界面上手工修改常量后仿真。
- 文件默认用 UTF-8 编码；旧版 Vensim 在中文 Windows 上读不出中文变量名时，用
  --encoding gbk 重新生成。
{v11_note}{headless_note}"""


def command_vensim_script(
    model,
    spec_path,
    variables,
    output_dir,
    encoding="utf-8",
    title="",
    vensim11=False,
    headless=False,
):
    output_dir = Path(output_dir)
    spec = json.loads(Path(spec_path).read_text(encoding="utf-8-sig"))
    if not variables:
        variables = spec.get("variables", [])
    if not variables:
        raise ValueError("请用 --var 或在实验 JSON 的 variables 中列出要出图的变量")
    files = build_files(
        Path(model), spec, list(variables), title, output_dir, vensim11=vensim11, headless=headless
    )
    targets = [output_dir / name for name in files]
    for path in targets:
        if path.exists():
            raise ValueError(f"输出已存在，请换一个目录: {path}")
    preflight_outputs(targets, [Path(model), Path(spec_path)])
    output_dir.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        newline_text = text.replace("\n", "\r\n")  # Vensim 运行在 Windows，统一 CRLF
        data = (
            newline_text.encode(encoding)
            if encoding != "utf-8-sig"
            else newline_text.encode("utf-8-sig")
        )
        atomic_write(output_dir / name, data)
    print(f"已生成 Vensim DSS 文件: {output_dir}")
    for name in files:
        print(f"  {name}")
    print("在 Vensim DSS 中运行 run_all.cmd，步骤见 README.txt")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("model", type=Path)
    parser.add_argument("--spec", type=Path, required=True, help="experiment 的情景 JSON")
    parser.add_argument(
        "--var",
        action="append",
        default=[],
        help="要出图的变量，可多次指定；不写时用实验 JSON 的 variables",
    )
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--encoding", choices=["utf-8", "utf-8-sig", "gbk"], default="utf-8")
    parser.add_argument("--title-prefix", default="", help="自定义图标题前缀")
    parser.add_argument(
        "--vensim-11",
        action="store_true",
        help="按 Vensim 11 脚本语义写入 SPECIAL>CONTINUEONERROR|2（失败停止并返回非零退出码）",
    )
    parser.add_argument(
        "--headless",
        action="store_true",
        help="附带 Vensim 11 DSS 无界面批处理说明（vensim -headless run_all.cmd；隐含 --vensim-11）",
    )
    args = parser.parse_args(argv)
    return command_vensim_script(
        args.model,
        args.spec,
        args.var,
        args.output_dir,
        args.encoding,
        args.title_prefix,
        vensim11=args.vensim_11 or args.headless,
        headless=args.headless,
    )


if __name__ == "__main__":
    raise SystemExit(main())
