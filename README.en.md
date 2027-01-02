# Vensim System Dynamics Skill

[![Validate skill](https://github.com/1837620622/vensim-system-dynamics-skill/actions/workflows/validate.yml/badge.svg)](https://github.com/1837620622/vensim-system-dynamics-skill/actions/workflows/validate.yml)
[![Release](https://img.shields.io/github/v/release/1837620622/vensim-system-dynamics-skill)](https://github.com/1837620622/vensim-system-dynamics-skill/releases/latest)
![Version](https://img.shields.io/badge/version-2.12.0-2f6f9f)
![Python](https://img.shields.io/badge/python-3.10%2B-3776ab)
![License](https://img.shields.io/badge/license-source--available%20%7C%20commercial%20paid-8a8a8a)

[简体中文](README.md) · English

A Vensim system dynamics skill for AI coding agents (Claude Code, Codex, Cursor, Copilot and others). It reads and writes `.mdl` files that open in Vensim: builds stock-and-flow diagrams from JSON, tidies models someone else left messy, checks arrow polarity and feedback loops, runs reproducible simulations, scenarios, sensitivity analysis, calibration and policy search, and draws publication-ready result plots in Python.

The layout rules come from the Vensim documentation, Sterman's diagramming advice and statistics over 256 public MDL files. They live in code and are applied by commands rather than improvised by the language model, so every model that calls the skill draws by the same rules.

> Not affiliated with Ventana Systems. Open the result in Vensim and export the final diagram from there.

## What problem it solves

An `.mdl` someone else sends you usually arrives as a mess: labels on top of each other, crossing information links, arrows too short to read. The `+`/`-` on each link and the `R`/`B` on each loop have to be derived from the equations one by one, and a single miss misstates a whole feedback chain. Comparing scenarios means hand-editing parameters in the GUI and re-running, with no record of what was changed. Past a few dozen variables, tidying the layout alone takes half a day.

This skill turns those jobs into commands:

- Layout follows fixed rules with sources: stock box size, arc bow, row spacing, bypass branches and R/B marker positions. `layout` defaults to `auto`: a clean original is left alone, one or two clashes move only those variables.
- Polarity comes from the equations (sign of the partial derivative); what the equations cannot give is settled by numeric partial derivatives along the base run, and anything still undecidable is listed for the modeller with the reason. Every unsigned arrow is named.
- Every simulation writes a `.run.json` with the model hash and all settings; plotting checks it and refuses stale data once the model has changed.
- Structure diagrams and result plots are kept apart: structure diagrams are rendered from the MDL by `preview` with estimated text widths and Vensim has the final say; result plots are drawn by Python in one style at 300 dpi PNG (PDF and SVG optional).
- Views follow default rules: up to ~25–30 defined variables or a single theme uses one view; more than 30 variables or ≥ 3 subsystems uses one `.mdl` with multiple views (6–40 defined variables per view, ≤ 8 overview blocks) linked by grey shadow variables `<name>` (no inner spaces, outgoing links only, visible by default). Unrelated, uncoupled models are not put into different views of the same `.mdl`. When the request leaves this open, the agent asks the user first. `diagnose` reports per-view sizes, cross-view interfaces and coupling components; sources are in [SKILL.md](skills/vensim-skill/SKILL.md) and [NOTATION.md](skills/vensim-skill/references/NOTATION.md) (Chinese).

Read this before starting:

- The skill never edits the equation section: layout changes sketch coordinates and link shapes only, equations stay byte-identical. The one structural change is a shadow variable that `natural` adds where the graph is non-planar, listed in the report.
- Passing the geometry checks (`visual --strict`, `check --strict`) only means the layout geometry and Vensim's opening notices are clean. Whether the model was checked inside Vensim is reported separately; a check that was not run is never written as passed.
- The built-in engine covers common scalar functions only — use PySD or Vensim for arrays, macros and external data. Agreement between the two Python backends does not prove agreement with Vensim.

## How it runs

The everyday path runs entirely on Python inside an AI sandbox (build, diagnose, simulate, every result plot, phase plot, small multiple, structure diagram and report) with no desktop software; real Vensim is an optional verification layer for checking real results and capturing the software's own UI, and its failure does not block the main path.

| Scenario | What it does | Needs |
| --- | --- | --- |
| Everyday path (AI sandbox) | Pure Python build, diagnose, simulation and all plots/reports (PNG/SVG/PDF, 4K and three styles, phase plot, small multiples, structure diagrams) | Python 3.10+; optional matplotlib, PySD, SciPy; no display |
| GitHub Actions | Smoke tests and cross-platform regression only (Ubuntu/macOS/Windows × Python 3.10–3.12; sandbox smoke `tests/test_sandbox_smoke.py` always runs). The real-Vensim smoke script `tools/ci_smoke_windows.py` needs `VENSIM_PLE_SETUP_URL` and is marked skipped without it; `.github/workflows/` currently contains only `validate.yml`, and the smoke workflow file is not in the repository yet (a maintainer must add it in the GitHub web UI before it can run) | repository CI |
| Verification and real software screenshots | Only two setups: (1) a local Windows / macOS computer; (2) cloud Linux + Wine. Run `vensim-info`, `capture`, `vensim-selftest`, `manual` explicitly when needed | Vensim installed in that environment |

## Fonts and Chinese text

- **Bundled font**: Python plots use **Source Han Sans SC** (Regular, Simplified Chinese sans-serif) shipped in `skills/vensim-skill/assets/fonts/SourceHanSansSC-Regular.otf` under SIL OFL 1.1. It contains Latin glyphs too, so Chinese and Latin share one font and one baseline. It comes from Adobe's official release `2.005R`, asset `09_SourceHanSansSC.zip` (official SHA-256 `ef7364f7…b032ff1`, font file SHA-256 `f1d86111…a5637256`); the licence text (`LICENSE.txt`) and coverage figures are in [assets/fonts/README.md](skills/vensim-skill/assets/fonts/README.md). Only the Regular weight is bundled (titles are distinguished by +1 pt, not bold); the font file is 16.5 MB, so the release zip grows by about 13.75 MB (to about 14.1 MB).
- **Fallback order**: bundled Source Han Sans SC → platform chain (Windows: Microsoft YaHei, SimHei, SimSun, DengXian; macOS: PingFang SC, Songti SC, STHeiti; Linux: Noto Sans CJK SC, WenQuanYi Zen Hei / Micro Hei) → any other installed CJK font. System fonts are fallbacks only.
- **Per-character glyph check**: before plotting, every character is checked against the matplotlib font charmap; missing glyphs first switch to fallback fonts, and if still missing the characters are listed explicitly and reported (`warnings` + stderr + `glyph_coverage` in the `.plot.json` manifest). `audit` prints a missing-glyph warning, `visual --strict` fails on missing glyphs, and `preview`/`manual` exports record `glyph_coverage` too. Tests regress a real missing-glyph model on Linux CI (`tests/test_fonts.py`) and verify the bundled font against all 6763 GB2312 hanzi and every built-in Chinese string.
- **Exports do not depend on local fonts**: result SVG uses `svg.fonttype='path'` (text converted to paths) and PDF uses `pdf.fonttype=42` (embedded font subset); PNG keeps the requested pixels and DPI, so files open without garbling on machines without the font. Sketch `preview` SVG/HTML and `manual.html` are browser documents using a CSS font stack (Source Han Sans SC first, then platform CJK fonts) without embedded fonts; screenshots in a `manual` come directly from the real Vensim window.
- **Typography rules**: the `default` / `plain` / `report` styles and the `1080p` / `2k` / `4k` presets share one type scale (scaled with canvas width: about 1.016× for 1080p@300dpi, 1.355× for 2K and 2.032× for 4K; title = body +1 pt, axis title = body 12 pt, tick 0.9×, legend/curve number 11 pt, panel label 0.95×, in-plot note 7.2×scale; all weights Regular, line spacing 1.25, `tight_layout` pad 0.4 in, inward ticks). The manifest records it under `typography`; the full table is in [APPEARANCE.md](skills/vensim-skill/references/APPEARANCE.md) and [RESULT_PLOTS.md](skills/vensim-skill/references/RESULT_PLOTS.md) (Chinese). The 4K result plots below (line charts, phase plot, small multiples) were re-rendered with the bundled font: no clipping, no overlaps, no large blank areas. Among the structure diagrams, `ev_adoption_zh_4k.png` likewise has no clipping, no overlaps and no large blank areas, while the Delivery view of `health_overview_4k.png` keeps an approximately 247 px blank band because the disconnected subgroup retains its original coordinates (see the note under the table below).
- **Vensim's own fonts**: `vensim-info` reports `font_diagnostics` read-only: Vensim bundled fonts (such as `VensimSansSC-*.otf` installed into `Windows\Fonts`), system CJK fonts, the `venple.ini` keys `DefaultFonts` / `GraphFonts` / `GraphLegendFonts` / `PrintFonts` / `DefaultVariableFace`, and the Wine registry `Fonts\Replacements` state. MDL word fonts are written by `build` as `Vensim Sans SC|12` (`sketch.font_family` / `font_size` can change them); Vensim custom graphs have no font field and must be set in Vensim Tools → Options, Fonts / Graphs tabs (official help). If controls such as `Select View` show boxes under Wine, map `MS Shell Dlg` / `Tahoma` etc. to `Vensim Sans SC` in `HKCU\Software\Wine\Fonts\Replacements` — this is a Wine-prefix setting, not needed on real Windows; the skill only reads it and never edits the registry. Details in [VENSIM_EDITIONS.md](skills/vensim-skill/references/VENSIM_EDITIONS.md) (Chinese).

## Version compatibility (Vensim 9 / 10 / 11)

- **Verified scope**: Vensim PLE 11.1.0 x64 (Build TK-2026-11-20.561, real run under Wine 11.23 + Xvfb) passed install/version detection, opening a Chinese model, Check/Units, simulation, Causes Strip capture, `vensim-selftest`/`manual`/`capture` and sketch preview; the three Chinese examples opened cleanly and survived Ctrl+S save and reopen under the default renderer (`Renderer=0`), and `vensim-selftest` passed 11/11; a real Windows desktop has not been verified. **No Vensim 9/10 executable exists in this environment, so 9/10 were not run.** Generated `.mdl` files use only the `V300` sketch fields documented since Vensim 5 (official *Sketch Format* / *Sketch Object Detail*), which the documentation describes for 9/10 as well.
- **Vensim 11 sketch renderer**: 11.1.0 rewrote Windows sketch drawing; in Wine its default renderer turns legacy `shape=1` single-control-point arc arrows into long lines across the canvas (Vensim's own teacup/health models reproduce it), while straight arrows, pipes and `shape=3` Polyline Arrows draw correctly. `build`/`layout` therefore draw ordinary one-way and short links as straight lines in the official `shape=0` form, and use arcs only for feedback-loop links, bidirectional/parallel edges, obstacle avoidance and long cross-region links, written as equivalent `shape=3` polylines (4–16 intermediate points along the trimmed arc); they render cleanly in 11.1.0 with both the default and Compatible graphics renderers, and are normalised back to single-control-point arcs when parsed. `layout --arrow-encoding arc` keeps the legacy form; `audit` warns about legacy non-collinear `shape=1` arcs. If an old model shows flying lines in Vensim 11, View → Compatible graphics (or `[vensim] Renderer=1` in `%APPDATA%\Vensim\venple.ini`) restores normal drawing.
- **New-version interface**: generated models write `zoom=5` (fit to screen) and `ppix,ppiy=96` in the sketch header; CJK labels of 5 or more characters are widened to their estimated width (4 or fewer keep the original width), so no lone last character wraps onto a second line. Phase plots force equal axes only when both axes share the same unit; with different or unrecorded units the axes fill the canvas adaptively with an in-plot unit note. `vensim-script` adds `--vensim-11` (emits `SPECIAL>CONTINUEONERROR|2`, stop on failure with a non-zero exit code) and `--headless` (implies `--vensim-11`; adds the Vensim 11 DSS `vensim -headless run_all.cmd` batch notes). DSS-only scripting is adapted from the official documentation and covered by contract tests, but only PLE exists here, so **it was not executed on a real DSS install**. Official Vensim 11/11.1 changes (Runs Compare, XMILE, Synthesim overrides, AI companion, Kalman `:KFVERSION=2`, …) and the 9/10/11 compatibility boundary are listed in [VENSIM_EDITIONS.md](skills/vensim-skill/references/VENSIM_EDITIONS.md) (Chinese).

## Workflow

```mermaid
flowchart TB
    Q["Task: build an inventory model / tidy a messy .mdl and verify its loops"] --> I["Read the model or material<br/>doctor · inspect · audit · check"]
    I --> B["New model: build / cld<br/>model JSON → .mdl: stocks, flows, equations<br/>natural layout + polarity + R/B in one pass"]
    I --> L["Existing model: layout<br/>auto by default: clean stays, a few clashes move a few variables, widespread problems rebuild"]
    B --> V["visual --strict checks geometry<br/>zero crossings · no text clashes · no overlaps · no short arrows<br/>check --strict checks Vensim opening notices"]
    L --> V
    V -->|Items failing| F["Fix by object ID from the report<br/>fix --apply-polarity · --units-map · --mark-supplementary"]
    F --> V
    V -->|Passes| S["simulate · experiment · convergence · crosscheck<br/>built-in Euler · PySD comparison · dt convergence"]
    S --> G["graph / compare / plot-data<br/>300 dpi PNG (optional PDF, SVG), checked against .run.json<br/>or vensim-script for native Vensim DSS graphs"]
    G --> D["Deliver .mdl · CSV · .run.json · plots · check report<br/>open in Vensim to verify and export the structure diagram"]
```

Every step is a `./skill.sh` subcommand (Windows: `skill.cmd`). `build` and `cld` exit with code 1 when any arrow lacks a sign, the same as `check --strict`.

## What it looks like

### Tidying an existing model

Student Flows from Duggan's textbook. The original has overlapping labels, a crossing and a too-short arrow; `layout` judges it worth a rebuild, keeps the author's idea of placing repeat-year stocks alternately above and below the main chain, and puts corner valve names inside the bend.

| Original | After `layout` |
| --- | --- |
| ![Student Flows original](docs/assets/student_flows_original.png) | ![Student Flows after layout](docs/assets/student_flows_auto.png) |

A well-drawn original is not redrawn. Overshoot has two places where text touches and two arrows that cross variable names; `layout` moves two variables, which clears every text clash and leaves one arrow crossing a name (listed in the report). Every other coordinate and arc stays as drawn.

### Generating a model from JSON (Chinese variable names)

`build` produces the model from a JSON spec and lays it out with `natural` in one pass: ordinary information links are straight lines by default (`shape=0`); only feedback-loop links and the other cases in [Layout rules](#layout-rules) are arcs (`shape=3` polylines). The three images below are Python `preview --size 4k` renders (3840×2160, text widths estimated):

| Inventory (two balancing loops, 6 straight / 2 arcs) | Water level feedback (3 straight / 2 arcs) |
| --- | --- |
| ![Inventory example Python 4K preview](docs/assets/inventory_zh.png) | ![Water example Python 4K preview](docs/assets/water_feedback_zh.png) |

A larger complete template: electric vehicle adoption, with 3 stocks, 4 loops and 23 variables (14 straight / 11 arcs). One `build` produces it, and both `visual --strict` and `check --strict` pass. Parameters sit next to the variable they act on, R/B loop markers sit in the middle of their loops, and nothing crosses. The model spec is [ev_adoption_zh.json](skills/vensim-skill/assets/templates/ev_adoption_zh.json); start new models from its style.

![Electric vehicle adoption Python 4K preview](docs/assets/ev_adoption_zh_4k.png)

#### Real Vensim PLE 11.1.0 captures (default renderer)

These are screenshots of real Vensim PLE 11.1.0 x64 (Wine 11.23, `Renderer=0` default sketch renderer, Compatible graphics off) opening the bundled examples directly: no flying lines, no wrapped CJK labels, and models written with `zoom=5` fill the window on opening.

| Inventory (Vensim capture) | Water level feedback (Vensim capture) |
| --- | --- |
| ![Inventory example Vensim 11.1.0 capture](docs/assets/vensim11_default_inventory_zh_model.png) | ![Water example Vensim 11.1.0 capture](docs/assets/vensim11_default_water_feedback_zh_model.png) |

Electric vehicle adoption (Vensim capture):

![Electric vehicle adoption Vensim 11.1.0 capture](docs/assets/vensim11_default_ev_adoption_zh_model.png)

Full window: the Chinese view name shows in the `Select View` drop-down and the diagram fills the window on opening (`zoom=5`).

![Electric vehicle adoption full-window Vensim 11.1.0 capture](docs/assets/vensim11_default_ev_adoption_zh_fullwindow.png)

Compared with the earlier 2.10.0 build, where every information link was drawn as an arc: top is the old build, bottom is this release (both real captures in Vensim PLE 11.1.0 with the default renderer):

| Inventory, before / after | Water level feedback, before / after |
| --- | --- |
| ![Inventory before/after](docs/assets/compare_inventory_zh.png) | ![Water feedback before/after](docs/assets/compare_water_feedback_zh.png) |

![Electric vehicle adoption before/after](docs/assets/compare_ev_adoption_zh.png)

### Result plots

| Named scenarios | Monte Carlo (30 samples) |
| --- | --- |
| ![Scenarios](docs/assets/inventory_scenarios.png) | ![Bands](docs/assets/inventory_monte_carlo.png) |

No title by default, a thin frame with inward ticks and no grid; curves differ by both colour and line style so they survive black-and-white printing. Many samples become 5–95% and 25–75% bands. The style follows Rahmandad and Sterman (2012); sources for notation and layout are listed in [NOTATION.md](skills/vensim-skill/references/NOTATION.md) (Chinese).

Output size, style and axis range are selectable (`--size`, `--style`, `--xlabel/--ylabel`, `--xlim/--ylim`, `--palette`, `--panel-labels`; all rendered from the bundled example model). The table below shows the same three scenarios (`基准` / `快速调整` / `提高目标库存`, variable `库存`) in the three styles at 4K:

| `--style default` (4K) | `--style plain` (4K) | `--style report` (4K) |
| --- | --- | --- |
| ![default](docs/assets/style_scenarios_default.png) | ![plain](docs/assets/style_scenarios_plain.png) | ![report](docs/assets/style_scenarios_report.png) |

`default` and `report` use the Okabe–Ito colour-blind-safe palette: `default` draws 1.3 pt lines and numbers each curve once (1, 2, 3 at the curve end or separation point, avoiding the legend, other curves and the frame); `report` draws 1.6 pt lines without curve numbers and relies on the legend alone. `plain` is all black and separates curves by line style (solid, dashed, dash-dot) and numbers, so it survives black-and-white printing. The legend picks a blank corner of the axes that touches no curve, or moves to the right of the axes when none fits; the y range is rounded to cover the data and the x range is the full model run; non-background pixels cover about 94% of the canvas (thresholds in [RESULT_PLOTS.md](skills/vensim-skill/references/RESULT_PLOTS.md) (Chinese)). Single-variable minimal example (`--style default`): [docs/assets/style_default.png](docs/assets/style_default.png).

All three plots above, the phase plot, the small multiples and the structure diagrams below are generated at 4K (`--size 4k`, 3840×2160) and rendered with the bundled Source Han Sans SC Regular; the `goal` report flow defaults to 4K with the report style.

| Phase plot (4K, adaptive axes with a unit note when units differ, open start marker, direction arrows) | Small multiples (4K, `--plot-style grid --panel-labels`) |
| --- | --- |
| ![phase](docs/assets/phase_report.png) | ![grid](docs/assets/grid_report.png) |

Phase plots force equal axes only when both axes share the same unit; when the units differ (here `件/Month` against `件`) the axes fill the canvas adaptively and a unit note is drawn inside the top-right corner; see [RESULT_PLOTS.md](skills/vensim-skill/references/RESULT_PLOTS.md) (Chinese).

Structure diagrams: `preview` renders SVG/HTML/PNG from the MDL sketch geometry; PNG supports 1080p/2k/4K, `--view NAME` exports one view and `--view all` exports an overview of all views; shadow variables are written `<name>` without inner spaces. Text widths are estimated and differ slightly from Vensim. Left: `ev_adoption_zh` at `preview --size 4k` (3840×2160); right: `health_model` three-view overview at `preview --view all --size 2160x3840` after re-layout under the 2.11.0 rules (`visual --strict` passes on all three views). `--view all` trims each view to its content bounding box and stacks the views with one shared scale (so text is the same size in every view) and uniform margins; the overview only lays out the views and never moves model coordinates. In the right image the `Productivity Ratio` / `Workyear Ratio` group at the bottom left of the Delivery view is already detached from its main cluster in `health_model` (`layout` places that unconnected group below the main cluster), so a blank gap remains between the two.

| ![EV adoption 4K structure diagram](docs/assets/ev_adoption_zh_4k.png) | ![health_model overview](docs/assets/health_overview_4k.png) |
| --- | --- |

Two close-ups after the re-layout: flow labels beside valves are given their real single-line width, so arrows no longer cut through `Rate C1 to C2/C3/C4`; the two links into `Discrepancy` stop outside the text with `+`/`-` clear of it.

![health_model rate label close-up](docs/assets/health_rate_labels_crop.png)

![health_model Discrepancy close-up](docs/assets/health_discrepancy_crop.png)

## Install

Python 3.10+. Building, layout, checks and the built-in engine use only the standard library.

```bash
# skills CLI (skills.sh)
npx skills add 1837620622/vensim-system-dynamics-skill --skill vensim-skill

# GitHub CLI
gh skill install 1837620622/vensim-system-dynamics-skill vensim-skill --scope user
```

Or clone it:

```bash
git clone https://github.com/1837620622/vensim-system-dynamics-skill.git
cd vensim-system-dynamics-skill/skills/vensim-skill
./skill.sh doctor          # Windows: skill.cmd doctor
```

`doctor` reports the interpreter, optional packages, a local Vensim install and plot fonts. Optional extras (run from `skills/vensim-skill`):

| Feature | Install |
| --- | --- |
| Result plots | `python -m pip install -r requirements/plots.txt` |
| PySD comparison | `python -m pip install -r requirements/pysd.txt` |
| Calibration and policy search | `python -m pip install -r requirements/analysis.txt` |
| Layout planarity check | `python -m pip install -r requirements/layout.txt` |

## Quick start

Once installed, describe the task to your agent, e.g. "build an inventory model in Vensim and plot three scenarios". To run the commands yourself (from `skills/vensim-skill`):

```bash
./skill.sh build assets/templates/inventory_zh.json --output work/inventory.mdl
./skill.sh visual work/inventory.mdl --strict
./skill.sh check work/inventory.mdl --strict
./skill.sh simulate work/inventory.mdl --var 库存 --output results/base.csv
./skill.sh diagnose work/inventory.mdl --dt-check --output results/diagnose.json
./skill.sh graph work/inventory.mdl --var 库存 --output figures/stock_4k.png --size 4k --style report
./skill.sh experiment work/inventory.mdl --spec assets/templates/inventory_scenarios.json \
  --output-dir results/scenarios --plot figures/scenarios.png

# Tidy an existing model into a new file; the original is untouched
./skill.sh check old.mdl --strict
./skill.sh fix old.mdl --apply-polarity --output old_signed.mdl   # write derivable link signs
./skill.sh layout old_signed.mdl --output old_layout.mdl
./skill.sh visual old_layout.mdl --strict
./skill.sh check old_layout.mdl --strict
```

Commands refuse to overwrite existing outputs; use a new name when re-running. `./skill.sh --version` prints the version and `./skill.sh --help` lists every command. Environment variables: `VENSIM_SKILL_WORKERS` sets the number of parallel layout processes; `VENSIM_SKILL_LAYOUT_SECONDS` caps layout time per view (default 180 s, 0 for no limit) and returns the best layout found so far.

## Commands and features

| Step | Commands | What it does |
| --- | --- | --- |
| Build | `build` `fix` | Generates an MDL from a JSON spec of stocks, flows, equations and units, then lays it out and checks polarity, signing every information link `+/-` (constant and stock-initial links included) and listing pasteable `links` entries for any it cannot derive; draws R/B loop markers for the declared loops it can verify, or suggests pasteable loop entries when none are declared; splits views by subsystem with automatic shadow variables; `fix` fills units, drops broken arrows and marks unused outputs as Supplementary on explicit options, and `fix --apply-polarity` writes derivable `+/-` signs onto unsigned arrows of an existing model; `build` and `cld` exit with code 1 when any arrow lacks a sign (`--allow-unsigned` for drafts) |
| Causal loop diagrams | `cld` | From the same model JSON, one causal loop diagram per subsystem plus an overall one: plain-text variables, `+/-` links, R/B markers on verified loops, laid out like `build` |
| Check | `inspect` `audit` `check` `units` | Sketch objects, broken references, undefined variables, initialisation loops, missing units; `check --strict` also requires no Vensim USE FLAG (variables nothing uses) and a polarity sign on every information link, failing on any unsigned one |
| Diagnose | `diagnose` (alias `debug`) | Structured JSON report: parsing/syntax, undefined variables, cycles, time settings, missing units and definite dimensional mismatches, unsigned arrows, broken arrows, non-native clouds, base-run failures and non-finite values / extreme magnitudes / negative stocks; `--dt-check` runs dt convergence; every issue carries a suggestion and the matching fix command |
| Layout | `layout` `visual` `preview` | Four modes (below); `visual --strict` checks crossings, text overlap, too-short arrows and the `<Time>` slot; `preview` writes sketch SVG/HTML or renders PNG from the sketch geometry (`--size 1080p|2k|4k|WxH`, `--view` for multi-view models); text widths are estimated, for locating problems and structure previews |
| Feedback | `feedback` | Signs of partial derivatives from the equations, checked against arrow `+/-` and declared R/B loops; unsigned arrows get a suggested sign with its source (equation or numeric) |
| Simulate | `simulate` `crosscheck` `convergence` | Built-in Euler engine; `simulate` exports wide/long CSV (`--long`) or structured JSON (`--format json`, with all run settings); point-by-point comparison with PySD; dt, dt/2, dt/4 convergence |
| Experiments | `experiment` | Named scenarios, one-at-a-time perturbation, grid, Monte Carlo |
| Calibration and policy | `calibrate` `optimize` | SciPy differential evolution with bounds, constraints and a simulation budget |
| Plots | `graph` `compare` `plot-data` `vensim-script` | PNG at 300 dpi in Vensim DSS style, `--size 1080p\|2k\|4k\|WxH`, `--style default\|plain\|report`, `--plot-style lines\|band\|phase\|grid`, plus optional PDF and SVG; `vensim-script` writes native Vensim graph and run scripts; a manifest records data hashes, fonts, pixel size and every setting |
| Vensim desktop (Windows) | `vensim-info` `capture` `manual` `vensim-selftest` | Detect the local Vensim install, version and edition and gate on Ventana's official feature matrix; capture a Vensim window as PNG; run a procedure JSON step by step on Vensim, screenshot each step and assemble a Markdown/HTML/JSON manual; one-command self-test (open example → Check Model → Units Check → simulate → screenshots → mini manual) |

Every run writes a `.run.json` with the model hash, backend version, integration method and time settings. Plotting checks it and refuses to plot stale data from a model that has since changed.

## Diagnose

`diagnose` writes a structured JSON report (`--output`) grouping static, unit, polarity, sketch and numeric problems, each with a suggested command:

```bash
./skill.sh diagnose work/inventory.mdl --output results/diagnose.json --dt-check
```

- Static: MDL readability/parsing, expression syntax and unknown functions, undefined variables (including names in untaken branches), cycles, missing time controls and time settings.
- Units: missing units; definite dimensional mismatches (addition/IF branches with different units, INTEG flow × time ≠ stock unit); unknown functions are skipped rather than guessed.
- Sketch: unsigned arrows (object ID and direction listed, pointing to `fix --apply-polarity`), broken arrows, non-native clouds.
- Numeric: whether the base run completes; non-finite values, extreme magnitudes (\|value\| > 1e12), negative stocks; `--set name=value` diagnoses parameter overrides; `--dt-check` runs dt, dt/2, dt/4 convergence.
- Native checks (Check Model / Units Check screenshots): this command does not replace Vensim; run `vensim-selftest` or `manual` on a Windows machine with Vensim to keep the screenshots.

## Goal-driven workflow: give the goal, run the whole chain

Write the goal as one JSON file (template [goal_template.json](skills/vensim-skill/assets/templates/goal_template.json); fields and stage criteria in [GOAL.md](skills/vensim-skill/references/GOAL.md)) and one command runs fixed stages: build / instantiate a template → diagnose and strict checks → calibration (optional) → scenarios and plots (up to 4K) → parameter and data export → report → optional real-Vensim manual.

```bash
./skill.sh goal run goal.json --output-dir results/goal [--resume]
```

`vensim-goal` is an alias of `goal`.

- The model can come from an existing MDL, a model JSON, or one of the standard structures in `assets/molecules/` (first-order decay, S-shaped diffusion, inventory control, third-order delay; sources and parameter tables in [molecules/README.md](skills/vensim-skill/assets/molecules/README.md)).
- Every stage has deterministic artifacts and pass criteria (`stages.*.checks` in `goal_summary.json`); it stops at the first failure and keeps finished artifacts, and `--resume` reuses passed stages while inputs are unchanged.
- Output directory: `stages/model/model.mdl`, evidence such as `stages/validate/diagnose.json`, `stages/study/` experiments and figures, `stages/export/parameters.json`, `base.csv` and run manifest, `report.md`, `report.html`.
- An AI agent follows the SKILL.md protocol: collect the goal, time range, data/parameter sources, acceptance criteria and deliverables first (asking only for the missing item), then run and verify stage by stage; nothing unchecked in Vensim is written as passed.

## Vensim desktop manual and screenshots (Windows)

Requires a local Vensim install (PLE, PLE+, Professional or DSS). `vensim-info` sources: Windows uninstall registry keys (optional; missing keys are not an error), executables under `Vensim*` in Program Files / Program Files (x86) / %LOCALAPPDATA%\Programs (including `venPLE64.exe`), registration files `%PUBLIC%\Vensim\PLE\*.vrf` (product code 0x270f = Academic Use Only, 0x63 = Limited Time Evaluation, serial, user name, registered-to, checksum) and `%APPDATA%\Vensim\venple.ini`, plus executable version resources; gating follows Ventana's official comparison chart (matrix, shortcuts, detection format and observed differences: [VENSIM_EDITIONS.md](skills/vensim-skill/references/VENSIM_EDITIONS.md)):

```bash
./skill.sh vensim-info                                        # installs, versions, editions, capabilities/missing features
./skill.sh vensim-selftest --output-dir results/selftest      # open example → Check → Units → simulate → screenshots → mini manual
./skill.sh capture --output figures/vensim_window.png         # capture the current Vensim window
./skill.sh manual assets/procedures/quickstart_inventory_zh.json --output-dir results/manual
./skill.sh manual assets/procedures/quickstart_inventory_zh.json --check --edition ple   # static check + gating on any platform
```

- A procedure JSON ([assets/procedures/README.md](skills/vensim-skill/assets/procedures/README.md)) declares each step's action (launch with the model path, `dismiss` to click startup dialogs by button text, hotkeys, typing, button clicks, screen-coordinate clicks, waiting for windows, Check Model, Units Check, Simulation Setup, run, switch view, command script, quit), instruction and expected result; after each step a PNG screenshot is saved by step number. On real Vensim PLE 11.1.0 each start shows an update-check prompt (click No) and an About window (Close) after about 4–8 s, and models with a `*.3vmfx` autosave get an extra prompt; procedures begin by dismissing them.
- Screenshot backends are replaceable: PrintWindow(PW_RENDERFULLCONTENT) → PrintWindow(0) → BitBlt, each checked pixel-wise; all-black or uniform images are discarded and the next backend tried, and if none is usable the step fails (a black image is never accepted as a screenshot); `manual.json` records `backend` and `attempts`.
- `manual` writes `manual.md`, `manual.html`, `manual.json` and `images/NN_*.png`, with a model parameter table (time settings, stock initials, numeric constants, units), the model SHA-256 and the environment. It stops at the first failing step and names it.
- Edition gating: DSS-only actions (command scripts) fail on PLE/PLE+/Professional with the official source quoted; `.cin` changes files and standalone `.vgd` graphsets carry the same official edition limits. Bundled quick-start and self-test procedures use only keyboard/tool actions and run on PLE.
- Verified scope: real Vensim PLE 11.1.0 x64 under Wine 11.23 was used to verify About/registration, opening a Chinese model from the command line, Ctrl+T/U/R, Causes Strip, saving the graph window as PNG with Ctrl+S and the startup dialogs; a real Windows desktop has not been verified yet, and repository CI uses a fake driver to verify orchestration, gating, screenshot checks and manual assembly. Run `vensim-selftest` first on a real machine. The optional real-Vensim smoke script `tools/ci_smoke_windows.py` is described in [docs/SMOKE_WINDOWS.md](docs/SMOKE_WINDOWS.md) (Chinese); `.github/workflows/` currently contains only `validate.yml`, and the smoke workflow file is not in the repository yet — a maintainer must add it in the GitHub web UI.

### Cross-architecture runtime (x86_64 / ARM64) and Personal Agent deployment

Headless Linux: **x86_64 uses native Wine 11.x** (measured with Wine 11.23 + Vensim PLE 11.1.0: `vensim-selftest` 11/11, **11.9 s** wall clock, 4.1× faster than v2.11.2's 48.5 s); **ARM64 uses Hangover 12.0-rc3 (or 11.16 for Debian 12 / Ubuntu 22.04 / 25.10) + FEX 2612.1**, with fallbacks Box64EC → Linux Box64 0.4.6 → qemu-x86_64 (not run on an ARM64 host here — stated honestly); Windows uses `skill.cmd` directly.

```bash
./skill.sh runtime probe            # arch/pagesize/ntsync/display/Wine/emulator DLLs + recommendation and fallback chain (JSON)
./skill.sh runtime install-plan     # BYO plan: official URLs, sizes, SHA-256 and verify commands (JSON; downloads nothing)
./skill.sh runtime check            # Xvfb + wineserver -p + Wine + Windows Python + vensim-info smoke (JSON)
runtime/wine-run.sh vensim-selftest --output-dir 'Z:\out\selftest' --edition ple --quiet
```

- `runtime/wine-run.sh`: no root; starts its own Xvfb display, keeps `wineserver -p` resident, takes a per-prefix `flock`, sets `WINEDEBUG=-all`, `WINEDLLOVERRIDES=mscoree,mshtml=`, `PYTHONUTF8=1`, and cleans up only its own PIDs; on ARM64 it defaults to FEX and records a fallback to Box64EC on a crash.
- `runtime/manifest.json` only records official download URLs, sizes and SHA-256 (Hangover 12.0-rc3 / 11.16, Box64 0.4.6, FEX 2612.1, the Vensim PLE 11.1.0 installer); the repository ships no closed-source binaries, installers, Microsoft fonts or third-party DLLs.
- **Call contract**: `vensim-info` / `capture` / `manual` / `vensim-selftest` / `runtime` print a single JSON object on stdout (logs and `[PASS]` lines go to stderr), with `--out-json`, `--quiet` and `manual|selftest --timeout`; unified exit codes 0 success / 1 failure / 2 usage / 3 no Vensim or edition gate / 4 runtime unavailable / 5 timeout / 130 interrupt. MCP / Claude Code / Codex wrappers, container limits, golden prefix and troubleshooting are in [RUNTIME_WINE.md](skills/vensim-skill/references/RUNTIME_WINE.md) and [DEPLOY_PERSONAL_AGENT.md](docs/DEPLOY_PERSONAL_AGENT.md) (both Chinese).

## Layout rules

| Mode | Behaviour |
| --- | --- |
| `auto` (default) | Leaves a clean original alone; with one or two text clashes it moves only those variables or only re-routes arcs; rebuilds only when problems are widespread |
| `natural` | Full rebuild; used by `build` for new models |
| `refine` | Moves auxiliaries only; stocks, valves and flow names stay put |
| `preserve` | Keeps coordinates and re-routes arcs only |

Main rules and their sources:

- Stock boxes are at least 96×48 (median about 104×56 in Vensim's own examples) and Chinese names of up to ten characters stay on one row (longer ones wrap into two rows of similar length); cloud to valve is 80 px, valve to stock at least 120 px (medians of 76 px and 124 px in Vensim's own examples).
- Information links are straight (`shape=0`) by default; only feedback-loop links, bidirectional/parallel edges, obstacle avoidance (where a straight line would cross text, a pipe or another arrow) and long cross-region links (chord ≥ 260 px) are drawn as three-point arcs (one control point; target bow 0.12 for loops/avoidance, a slight arc with sagitta ≤ 26 px for long links). In the `.mdl` file straight links use the official `shape=0` record and arcs use equivalent `shape=3` Polyline Arrows (4–16 sampled points) for compatibility with the Vensim 11 default sketch renderer; `layout --arrow-encoding arc` writes the legacy `shape=1` single-control-point arc instead.
- Stock chains run horizontally with at least 200 px between rows (textbook median about 180 px). Flows that skip a stock become a detour branch or a right-angle bypass pipe, both taken from Duggan's diagrams.
- R/B loop markers are placeholder nodes during layout: pulled to the centre of their own loop, kept inside it, with other variables arranged around them, and the circle turns the way the loop runs; hidden variables are skipped together with their arrows (Vensim Hide/unhide).
- Every link carries a polarity sign, as a rule (since 2.6.0). Signs the equations cannot give come from numeric partial derivatives along the base run; any still unknown (time switches, smoothing times, ratios whose denominator can change sign) are written in `links` by the modeller with the conditions under which they hold; for an existing MDL, `fix --apply-polarity` writes the derivable signs and lists the rest; tightly packed `+/-` signs must not crowd or sit on lines (mark centres at least 15 px apart), which `visual --strict` and the layout check and repair; see [FEEDBACK.md](skills/vensim-skill/references/FEEDBACK.md) (Chinese).
- New models avoid the USE FLAG notice Vensim shows on opening: unused outputs are marked Supplementary and unused constants are rejected (per the Vensim documentation, unused variables are a notice that does not stop simulation, and marking them Supplementary clears it).
- Zero crossings. Where the structure is non-planar (K3,3), a shadow variable carries the link, and each such split is listed in the report.
- Large models are split into views by subsystem, with views linked by variables or shadow variables (Vensim, *How Views Work*). The 6–40 defined variables per view is this tool's design range, and fragment views are avoided.

Full rules: [APPEARANCE.md](skills/vensim-skill/references/APPEARANCE.md) (Chinese).

## Reference models

[reference_models](skills/vensim-skill/assets/reference_models/README.md) holds seven real textbook models: five from Duggan's *System Dynamics Modeling with R* and two from the SDXorg test suite, all MIT licensed and byte-identical to upstream. They cover single chains, aging chains, detours, multiple views and shadow variables, and serve two purposes: showing how the authors drew similar structures, and guarding layout and simulation against regressions. The built-in engine and PySD agree on every scalar variable of all seven models, with a scaled error below 1e-15; lookup functions cannot be exported on their own and are checked through the variables that call them.

## Layout of the repository

```text
skills/vensim-skill/
├── SKILL.md              entry point: hard rules, workflow, commands
├── skill.sh / skill.cmd  macOS, Linux and Windows launchers
├── scripts/              parsing, layout, checks, simulation, plotting
├── references/           rule documents loaded on demand
├── assets/templates/     JSON templates for models, experiments, layout, plots
├── assets/examples/      three Chinese example MDLs
├── assets/molecules/     standard structure templates (first-order decay, S-shaped diffusion, inventory control, third-order delay)
├── assets/procedures/    desktop procedure JSON (self-test, quick start)
├── assets/reference_models/  seven textbook models and their licences
├── assets/fonts/         bundled Source Han Sans SC (SIL OFL 1.1), licence and provenance
├── runtime/              cross-architecture runtime: probe.py, manifest.json, wine-run.sh
└── requirements/         optional dependencies and version floors
tests/                    regression tests
docs/                     development notes, Personal Agent deployment guide and README images
```

## Known limits

- The built-in engine covers common scalar functions; use PySD or Vensim for arrays, macros and external data.
- Agreement between the two Python backends does not prove agreement with Vensim.
- PySD cannot parse some older official examples or models with arrays.
- Text widths and wrapping are estimates; Vensim has the final say on appearance.
- Result SVG/PDF files carry their glyphs; sketch preview SVG/HTML and `manual.html` are browser documents that rely on CJK fonts on the viewing machine (CSS fallback stack) and do not embed fonts.
- Without Vensim installed you can deliver the MDL and the check report only, and must state that it was not verified in Vensim; native Vensim result graphs and Check Model / Units Check need a machine with Vensim.
- The command script (`.cmd`) written by `vensim-script` runs only in Vensim DSS, and `.cin` changes files are not supported in PLE or PLE Plus (Ventana documentation); on those editions use `graph` / `plot-data` instead.
- The real window driver behind `capture`/`manual`/`vensim-selftest` is a Windows implementation; this repository's test environment has no Vensim, so real-machine behaviour (window responses, screenshot content) must be verified with `vensim-selftest` on the target machine; on CI hosts without an interactive desktop the screenshot may be all black or uniform, which `vensim-selftest` reports honestly.
- Procedure hotkeys follow Ventana's Keyboard Shortcuts page (Ctrl+O/R/T/U/E, PageUp/PageDown, Alt+F4); custom key settings or some versions may need adjustments.

## Development

```bash
python -m pip install -r skills/vensim-skill/requirements/dev.txt
python -m pytest -q
python -m ruff check . && python -m ruff format --check .
python -m bandit -r skills/vensim-skill/scripts -q
```

The CI configuration covers Ubuntu, macOS and Windows with Python 3.10–3.12; locally on macOS the full suite passes on Python 3.12 with PySD, matplotlib and SciPy installed, and the core suite (no optional packages) passes on 3.10 and 3.14. See [DEVELOPMENT.md](docs/DEVELOPMENT.md). Sources and known limits are listed in [REFERENCES.md](skills/vensim-skill/references/REFERENCES.md).

## Author and licence

Author: 传康KK (万能程序员) · GitHub [1837620622](https://github.com/1837620622)

The source is public. Personal learning, coursework, theses and non-commercial academic research are free; copies, modifications and non-commercial redistribution must keep the attribution and the licence.

Any commercial use needs a paid commercial licence from the author first. That covers paid modelling or consulting, deliverables for paying clients, paid products or services, and selling copies. For a licence, email chuankangkk1@gmail.com or open an issue on GitHub [1837620622](https://github.com/1837620622). Full terms are in [LICENSE](LICENSE); copies of earlier versions stay under the licence that came with them. Third-party models in `reference_models` keep their own MIT licences.
