# 符号、布局与结果图规范（官方与文献依据）

本文件汇总 `build`、`layout`、`preview`、`graph`/`compare`/`plot-data` 所遵循的图形规范及其出处。
逐条注明来源，查阅日期 2027-01-01。

## 一、存量流量图（SFD）符号

| 元素 | 规范 | 依据 |
| --- | --- | --- |
| 存量（Level） | 矩形方框，名称写在框内居中；中文名 10 字以内一行，更长分两行 | Vensim *Vensim Conventions*（<https://www.vensim.com/documentation/20390.html>）；Sterman (2000) *Business Dynamics* 第 6 章 |
| 流量（Rate） | 双线管道 + 阀门（两个尖端相对的三角形）；阀门旁标流量名 | Vensim *Vensim Conventions*；Sterman (2000) |
| 源/汇 | 云朵图标（Vensim 原生云代码 48），只在模型边界出现 | Vensim *Vensim Conventions*；本仓库 `sketch_geometry.NATIVE_CLOUD_CODE` |
| 辅助变量/常量 | 只写变量名，不加框、不加圆圈 | Vensim *Vensim Conventions*；Sterman *Fine-Tuning Your Causal Loop Diagrams, Part II*（“不要在变量周围加圆圈或六边形”）|
| 信息箭头 | 单控制点圆弧（矢高/弦长目标 0.12，可选 0.06、0.18），直箭头只在弧线会交叉或擦字时用 | Vensim *Arrow Class*（<https://www.vensim.com/documentation/22925.html>） |
| 箭头极性 | 每条信息箭头标 `+` 或 `-`（不用 `s`/`o`），位置在箭头末端沿线回退约 16px、侧偏 9px，避开文字与管道 | Richardson (1997) *Problems in causal loop diagrams revisited*, System Dynamics Review 13(3):247–252；本仓库 `sketch_preview._polarity_spot` |
| 物质延迟 | 按阶段管道存量实现（DELAY1/DELAY3），与信息平滑（SMOOTH）分开画 | Vensim *Material and Information Delays*（<https://www.vensim.com/documentation/mgu09_material_and_information_delays.html>） |
| 影子变量 | 同一变量在一个视图定义一次，其它视图用 `<变量名>` 影子引出连线 | Vensim *Defined & Shadow Variables*（<https://www.vensim.com/documentation/22890.html>）、*How Views Work*（<https://www.vensim.com/documentation/how_views_work.html>） |

## 二、因果回路图（CLD）符号

| 元素 | 规范 | 依据 |
| --- | --- | --- |
| 变量 | 纯文字，不加框；本工具 `cld` 用 Vensim 形状 8 | Sterman *Fine-Tuning Your CLD Part II*；Vensim *Vensim Conventions* |
| 连线极性 | `+` / `-`，方向与含义按因果链写清楚 | Richardson (1997)；Sterman (2000) |
| 回路标识 | 核对过的回路中间标 `R`（增强）或 `B`（平衡）+ 编号，沿回路走向画圆箭头 | Vensim *Loop Identification*；本工具 `build`/`cld` 的 R/B 标记节点 |
| 复杂图拆分 | 一次呈现整张复杂 CLD 难以看清回路，按子系统拆成多张图 | Sterman *Fine-Tuning Your CLD Part II*；Vensim *How Views Work* |

## 三、布局规则（排版）

| 规则 | 取值与依据 |
| --- | --- |
| 视图划分 | 大模型按子系统分视图，每个视图 6–40 个定义变量（本工具设计取值）；视图对应书的一页，每页讲一段完整机制 | Vensim *How Views Work*；本仓库 `APPEARANCE.md` |
| 存量链排列 | 水平排列；相邻两行中心至少隔 200px；跳过中间存量的流量画绕行支路或直角折线管道 | 对 256 个公开 MDL 的统计（Duggan 教材、SDXorg 测试模型、官方示例、研究模型）；Duggan (2016) |
| 间距 | 存量框最小 96×48；云到阀门 80px；阀门到存量 ≥ 120px；信息线弧度目标 0.12 | 官方示例统计中位数（96–104×48–56、76px、124px、0.14） |
| 零交叉 | 结构不可平面（如 K3,3）时用影子变量引出连线，并在报告逐条列出 | Vensim *How Views Work*；Sterman (2000) 减少交叉 |
| 文字不遮挡 | 标签按实际折行后范围参与碰撞检查；几何检查 `visual --strict` 要求零交叉、零压字、零重叠、无过短箭头、`<Time>` 预留区空 | 本仓库 `visual` 实现；Sterman (2000) |
| 布局不改模型 | 只改草图坐标、弧线控制点与影子；方程区逐字节不变 | 本仓库硬性规则；Vensim *MDL Model Files* |

## 四、结果图（时间序列/比较/敏感性/相位）

| 惯例 | 本工具做法与出处 |
| --- | --- |
| 只放要讨论的内容，不加标题、网格、装饰 | 默认无标题、无网格、细边框、刻度朝内；Rahmandad & Sterman (2012) *Reporting guidelines for simulation-based research in social sciences*, System Dynamics Review 28(4):396–411 |
| 曲线在彩色与黑白打印下都能分清 | 默认颜色 + 线型同时区分，Vensim 式数字编号标在真实采样点上；颜色/线型见 `RESULT_PLOTS.md`；Rahmandad & Sterman (2012) |
| 色盲友好（报告/期刊风格） | `--style report` 用 Okabe–Ito 调色板（`#0072B2 #D55E00 #009E73 #CC79A7 #E69F00 #56B4E9 #000000 #999999`），去掉编号 |
| 黑白印刷 | `--style plain` 全部黑色，靠线型与编号区分 |
| 不确定性呈现 | 蒙特卡洛样本画 5–95% 与 25–75% 分位带 + 中位线，明确标注是抽样分位带而非置信区间；`--plot-style band` |
| 时间序列图 | 横轴 `Time (单位)`，纵轴 `变量 (单位)`；时间单位为年时只用整数刻度 |
| 相位图（x–y 图） | `--plot-style phase --x-var X`：横轴变量 X、纵轴为 `--var`，每条曲线一个情景的相轨迹；Vensim 自定义图可用 `:X-AXIS 变量名` 做同类 x–y 图（官方 *Graph Tool Keywords*）|
| 小多图 | `--plot-style grid`：每个变量一个子图、共用横轴与图例，最多 6 个变量；变量多时避免把所有曲线塞进一张图 |
| 多轴 | 本工具不在同一坐标区叠双纵轴：双轴容易误导，改用小多图或分组出图；期刊确需双轴时用 Vensim 自定义图的多个 `:SCALE` 组 |
| 矢量与高分辨率 | PNG 默认 300 dpi；`--formats png,pdf,svg` 同时导出矢量；`--size 1080p|2k|4k|宽x高` 指定像素尺寸，字号/线宽随画布宽度缩放 |
| 追溯 | 每次运行写 `.run.json`（模型哈希、参数覆盖、全部数值常量、存量初值、时间设置、后端版本）；每张图写 `.plot.json`（数据哈希、字体、全部参数、像素尺寸） |

## 五、研究报告要交代的内容

## 五、出图验收与报告要求

结果图按期刊图件通用规范与系统动力学报告指南验收（阈值与测试见 [RESULT_PLOTS.md](RESULT_PLOTS.md) 与 `tests/test_plot_quality.py`）：

- **版面**：图形铺满画布（非背景像素包围盒达到约定比例），不留大片空白；图例、面板编号与曲线编号互不相交、不压曲线、不越出画布；多子图铺满网格。依据：Rougier, Droettboom & Bourne (2014) *Ten Simple Rules for Better Figures*, PLOS Computational Biology 10(9):e1003833；PLOS、Nature 图件指南（图形使用版心、避免无关装饰、矢量或 ≥ 300 dpi）。
- **比例**：横轴为模型全程；纵轴覆盖全部数据并取整刻度，无端无故留白；相位图两轴等比例（相轨迹形状不变形）；小多图共用横轴口径。依据：Rahmandad & Sterman (2012)；Rougier et al. (2014)。
- **配色**：色盲安全调色板（Okabe–Ito）为默认推荐；黑白打印靠线型与编号区分；同一报告/目标流程内同一情景颜色固定。依据：Okabe, M. & Ito, K. (2008) *Color Universal Design (CUD): How to make figures and presentations that are friendly to colorblind people*（<https://jfly.uni-koeln.de/color/>）；Nature “Colour coding” 指南。
- **视角**：默认显示模型全程，可用 `--xlim/--ylim` 局部放大；相位图标起点与少量方向箭头；结构图可按 Vensim 视图单独导出（`--view`）或全部视图一览（`--view all`）。
- **字号与输出**：按单栏宽 3.5 in（1/4 页宽）折算，最小有效字号 ≥ 6.0 pt（PLOS、Nature 指南常见下限 5–7 pt）；PNG ≥ 300 dpi 与 SVG/PDF 矢量并存；轴标题带单位。

按 Rahmandad 与 Sterman (2012) 的 Minimum/Preferred Reporting Requirements：模型方程、全部参数与初值、
单位、数据来源；仿真算法、步长与步长敏感性；各情景参数设置；蒙特卡洛分布、抽样方法、样本数与种子；
优化目标函数、搜索空间、算法与实际仿真次数；结构图来自交付的 MDL，结果图可追溯到 CSV 与运行清单。
`simulate` 的 `.run.json` 与 `diagnose --dt-check`、`convergence`、`experiment`/`calibrate`/`optimize` 的清单按这些条目输出。

## 六、参考文献

- Sterman, J. D. (2000). *Business Dynamics: Systems Thinking and Modeling for a Complex World*. McGraw-Hill.
- Sterman, J. D. *Fine-Tuning Your Causal Loop Diagrams*, Part I & II. The Systems Thinker（<https://thesystemsthinker.com/fine-tuning-your-causal-loop-diagrams-part-i/>、<https://thesystemsthinker.com/fine-tuning-your-causal-loop-diagrams-part-ii/>）.
- Richardson, G. P. (1997). Problems in causal loop diagrams revisited. *System Dynamics Review*, 13(3), 247–252.
- Rahmandad, H., & Sterman, J. D. (2012). Reporting guidelines for simulation-based research in social sciences. *System Dynamics Review*, 28(4), 396–411.
- Okabe, M., & Ito, K. (2008). *Color Universal Design (CUD): How to make figures and presentations that are friendly to colorblind people*. <https://jfly.uni-koeln.de/color/>
- Rougier, N. P., Droettboom, M., & Bourne, P. E. (2014). Ten Simple Rules for Better Figures. *PLOS Computational Biology*, 10(9), e1003833. <https://doi.org/10.1371/journal.pcbi.1003833>
- Martinez-Moyano, I. J. (2012). Documentation for model transparency. *System Dynamics Review*, 28(2), 199–208.
- Duggan, J. (2016). *System Dynamics Modeling with R*. Springer.
- Ventana Systems. Vensim Documentation: Vensim Conventions, Sketch Format, Arrow Class, How Views Work, Graph Tool Keywords, File Format, Keyboard Shortcuts（链接见正文与 [REFERENCES.md](REFERENCES.md)）。

## 七、多视图组织与耦合（默认规则）

文献与官方依据：
- Ventana *How Views Work*（<https://vensim.com/documentation/how_views_work.html>）、*Models and Views*（<https://vensim.com/documentation/22845.html>）、*Defined & Shadow Variables*（<https://vensim.com/documentation/22890.html>）：单视图适合小模型；大模型按子系统分多视图（比作书页），跨视图用灰色 `<变量名>` 影子变量（只出不进）；**不建议把互不耦合的独立模型塞进同一 `.mdl` 的不同视图**。
- Sterman (2000) *Business Dynamics* pp. 97–102：复杂模型用「子系统总览图（Subsystem Diagram）+ 因果回路图 + 各子系统存量流量图」分层表达。
- AnyLogic *The Big Book of Simulation Modeling* Ch. 5 与 Ventana 论坛资深建模实践（<https://vensim.com/forum/viewtopic.php?t=1098>）：每个子系统 10–30 条方程，总览板块 < 8 个。

量化默认值（`SKILL.md`、`diagnose` 的 `sections.views` 与测试 `tests/test_multiview.py` 按此执行）：

| 情形 | 默认组织方式 |
| --- | --- |
| ≤ ~25–30 个定义变量，或单一主题 | 单视图（全部变量画在一个 View 里） |
| > 30 个定义变量，或明确 ≥ 3 个子系统 | 单 `.mdl` 多视图（一个文件里 3–5 个或更多 View，如 `Main`、`Demand`、`Supply`、`Finance`；每视图 6–40 个定义变量，总览 ≤ 8 板块） |
| 每个视图规模 | 6–40 个定义变量（单子系统通常 10–30 条方程）；不做 1–5 个变量的碎视图，也不把上百个变量挤在一个视图 |
| 检测到完全互不耦合的独立连通分量 | `diagnose` 给出 `disconnected_components` 提示：建议拆为独立 `.mdl` 文件，避免互不相关的系统共用时间边界 |
| 需求未说明采用哪种组织方式 | Agent 建模前先问使用者（或给出默认建议后请对方拍板） |

耦合与接口校验（`diagnose` 逐条检查）：
- 每个变量只在一个视图里定义（`Defined`），其它视图引用时用影子变量 `<变量名>`：**无内侧空格**、**只出箭头不进箭头**；违反时给 `shadow_label_spacing` / `shadow_inward_arrow` / `orphan_shadow` 警告。
- 跨视图接口清单（哪个视图导出、哪个视图引用）列在 `diagnose` 报告的 `sections.views.interfaces`，预览 `--view all` 总览同样展示各视图。
- 视图规模与碎片化：`single_view_large`（单视图 > 30 变量提示拆多视图）、`fragmented_view`（总变量 > 30 时某视图 < 6 变量）、`empty_view`（没有定义变量的视图）、`view_too_large`（视图 > 40 变量）。

## 八、影子变量默认显示（不隐藏）

- 依据：Ventana *Defined & Shadow Variables*（<https://vensim.com/documentation/22890.html>）与 MIT Sloan 15.871（Sterman, Repenning, Rahmandad）：影子变量为减少长箭头、同时保留因果透明度而设，默认**灰色、`<变量名>`（无内侧空格）、只出箭头不进箭头、始终可见**。
- Ventana *Hide/unhide*（<https://vensim.com/documentation/22955.html>）与 *View Menu*：`Hide Wand` / `Hide to Depth`（1–9 层）只用于教学或演示时逐步展开，且 **Vensim PLE 不支持**。
- 默认规则：常规模型与科研图**一律显示影子变量**（布局默认 `shadow_visibility: preserve`）；影子变量过多导致拥挤时，调整子系统划分或视图布局，而不是隐藏。只有使用者明确要求「逐步展开演示版」时才使用隐藏层级（`shadow_visibility: all` 或原生隐藏深度），并在交付说明里注明 PLE 不支持 Hide。
- `diagnose` 扫描已有模型里存在被隐藏的影子变量时给出 `hidden_shadow` 警告（提醒可能影响可读性与审稿透明度，不阻断其他检查）。
