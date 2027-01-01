# 目标驱动流程（`goal run`）

使用者只给出目标规格 JSON，`goal run` 按固定顺序执行确定性阶段，每阶段有输入、产物与通过判据；
失败即停、产物保留，`--resume` 可在目标规格与输入未变时复用已通过的阶段。

```bash
./skill.sh goal run goal.json --output-dir results/goal [--resume] [--check]
```

`--check` 只校验目标规格格式；`goal` 的别名是 `vensim-goal`。

## 目标规格字段

| 字段 | 含义 |
| --- | --- |
| `title`（必填） | 标题 |
| `description` | 目标描述：研究问题、比较什么、交付什么 |
| `model`（必填） | `spec`（建模 JSON 路径）、`mdl`（已有 MDL 路径）、`molecule`（标准结构模板名或路径）三选一；`molecule` 可带 `parameters` 覆盖默认参数、`name` 改模型名、`language`；`allow_unsigned` 允许缺极性草稿 |
| `time` | 可选，覆盖建模 JSON 的 `initial`/`final`/`step`/`saveper`/`unit` |
| `study` | 实验规格，字段同 `experiment`（`mode`、`variables`、`scenarios`/`parameters`/`changes`/`grid`/`samples`/`seed`/`time`） |
| `calibration` | 可选：`data`（观测 CSV，宽表 `Time,变量` 或长表）与 `spec`（同 `calibrate` 的规范：`parameters`、`targets`、`time_unit`、`seed`、`max_evaluations` 等） |
| `outputs` | `variables`（输出变量）、`formats`（png/pdf/svg）、`sizes`（默认 `["4k"]`，可选 1080p/2k/4k/宽x高）、`styles`（默认 `["report"]`，可选 default/plain/report）、`plots`（lines/band/phase/grid） |
| `acceptance` | `diagnose_errors`（默认 0）、`diagnose_warnings_max`、`strict_check`（默认 true）、`strict_visual`（默认 true）、`dt_check`、`dt_tolerance`、`crosscheck`、`crosscheck_tolerance`、`require_crosscheck` |
| `manual` | 可选：`enabled`、`procedure`（过程 JSON）、`required`（默认 false）、`edition`、`vensim_exe` |

标准结构模板见 [assets/molecules/README.md](../assets/molecules/README.md)：一阶衰减、S 形扩散、库存调节、三阶延迟。

## 阶段、产物与通过判据

| 阶段 | 做什么 | 产物 | 通过判据 |
| --- | --- | --- | --- |
| `plan` | 校验目标规格、记录计划与输入哈希 | `stages/plan/plan.json` | 规格合法 |
| `model` | 按 `spec`/`molecule`/`mdl` 得到工作模型（`build` 含排版、极性与回路） | `stages/model/model.mdl`、`model_spec.json`、`model.mdl.build_report.json` | `build` 退出码 0（或 `allow_unsigned` 且写出 MDL） |
| `validate` | `diagnose` + `check --strict` + `visual --strict`，可选 dt 收敛、PySD `crosscheck` | `stages/validate/diagnose.json`、`check.txt`、`visual.json`、`convergence.json`、`crosscheck.json` | 诊断错误数 ≤ `diagnose_errors`；警告数 ≤ `diagnose_warnings_max`（若给出）；严格检查通过；dt 收敛误差 ≤ `dt_tolerance`；启用 crosscheck 时差值 ≤ 容差（未装 PySD 记为 skipped，`require_crosscheck: true` 时失败） |
| `calibrate` | 有 `calibration` 时调用 `calibrate`（SciPy 差分进化） | `stages/calibrate/optimization.json`、`best.csv`、`comparison.csv` | 退出码 0 且写出 `best.csv` |
| `study` | 运行 `study` 实验（无 `study` 时只跑基准仿真），按 `outputs` 的图型/尺寸/风格/格式出图 | `stages/study/series.csv`、`summary.csv`、`experiment.json`、`figures/*` | 每个图件存在、非空、PNG 能读回像素尺寸 |
| `export` | 导出参数表、基准运行数据与清单 | `stages/export/parameters.json`、`base.csv`、`base.csv.run.json`、`run_settings.json` | 参数表含时间设置/存量初值/数值常量；基准运行完成 |
| `manual` | 可选：在 Windows + Vensim 上跑 `manual` 过程截图生成手册 | `stages/manual/manual.md/.html/.json`、`images/` | 环境不可用时记为 `blocked`（`required: true` 时失败） |
| `report` | 生成报告 | `report.md`、`report.html`、`goal_summary.json`、`goal_state.json` | 报告写出 |

## AI 代理协议（SKILL.md 同款要点）

1. **先收齐必要信息**：目标（研究问题/要比较的对象）、模型来源（已有 MDL / 建模 JSON / 结构模板）、时间范围与粒度（时间单位、起止、步长、保存间隔）、数据与参数来源（每个数值的出处）、验收标准（诊断/收敛/crosscheck/图表要求）、交付物（图件尺寸/风格/格式、数据与参数表、报告、是否需要 Vensim 真机操作手册）。
2. **缺什么只问那一项**：只有使用者才有的数据或决定缺失时，列出具体缺项（变量名、单位、取值范围、数据文件路径）并停下等待，不编造数值、不拿示例数值顶替。
3. **按阶段执行并核验**：写 `goal.json` → `goal run goal.json --output-dir <新目录>`。每阶段看 `goal_summary.json` 的 `checks`，失败时按 `diagnose.json` 的 `suggestion` 与报错原文处理，修好后换目录或 `--resume` 重跑。
4. **如实报告边界**：内置引擎/PySD 一致不等于与 Vensim 逐点相同；没有在 Vensim 中打开核对就不能写“已通过 Vensim Check Model / Units Check”；`manual` 阶段 `blocked` 时说明原因与需要的真机步骤。
5. **禁止**：编造数据或观测、把诊断结果当正式结论、修改方程区来绕过检查、把假截图或假手册当真实交付。
