# 图面与视图规则

本页规定 MDL 草图怎么画。规则来自三处：Vensim 官方约定、Sterman 等人的系统动力学绘图建议、对 256 个公开 MDL 的统计（Vensim 官方手册示例 25 个、Duggan 教材 59 个、SDXorg 测试模型 149 个、研究模型 23 个）。数值都写在代码常量里，排版命令会自动执行，不需要也不允许手写坐标。

## 图元

| 对象 | 画法 | 依据 |
| --- | --- | --- |
| 存量 | 方框，最小 96×48；中文名 10 个字以内按字数加宽、一行写完，更长的折成长度相近的两行；西文名在框内最多折成两行 | Vensim Conventions：Level 用方框；官方示例存量框中位数约 104×56；教材里 Teacup Temperature 这类长名都是 80×40 的框内折行；中文没有空格，按字折行会把词拆开（“新能源汽车保 / 有量”），所以尽量一行写完 |
| 流量 | 双线管道加阀门，流量名在阀门正下方或正上方 30px | Vensim Conventions；研究模型中位数 30px |
| 源与汇 | 云图标，记录写成 `12,id,48,...,10,8,...` | 写成 0 的源汇在 Vensim 中不显示云 |
| 辅助变量、常量 | 只有文字，不加圆圈或其他框；名字按记录宽度折行，碰撞检查按折行后的实际高度算 | Vensim Conventions；Sterman（*Fine-Tuning*，Part II）：变量周围不加圆圈、六边形等符号 |
| 影子变量 | 灰色 `<名称>`，只引出连线 | Vensim Defined & Shadow Variables |
| 信息线 | 默认用直线（`shape=0`，与 Vensim 另存写回的直线记录一致）；只有反馈回路、平行/双向边、避障和跨区域长连线用三点圆弧（单控制点），写进 `.mdl` 用官方 `shape=3` Polyline Arrow（沿裁剪后的可见圆弧取 4–16 个中间点），兼容 Vensim 11.1.0 默认草图渲染器 | 官方 Sketch Object Detail：`shape=3` 为 Polyline Arrow，`nc` 最多 16 个中间点；Sterman 教材与 Ventana 示例图的直/弯习惯；Vensim 11.1.0 实测见 VENSIM_EDITIONS.md |
| 隐藏对象 | 隐藏层级不为 0 的变量不画，进出它的箭头也不画、不参与检查 | Vensim Hide/unhide：隐藏变量时连同进出箭头一起隐藏 |

## 间距与弧度

| 项目 | 取值 | 官方示例实测 |
| --- | --- | --- |
| 云中心到阀门 | 80px | 中位数 76px |
| 阀门到存量中心 | 不少于 120px，流量名较长时加宽 | 中位数 124px |
| 直/弯规则 | 默认直线；反馈回路、平行/双向边、避障、跨区域长连线才弯曲 | 官方示例与教材图中的因果输入大多为直线，回路与绕行才画弧 |
| 弧度 k（矢高/弦长） | 回路/平行边/避障目标 0.12，可选 0.06、0.18；跨区域长连线目标 0.05 且拱高封顶 26px | 中位数 0.14，四分位 0.08–0.22，各弦长区间基本一致 |
| 直线占比 | 默认直线，只有需要时才弯（不再为了“柔和”把每条线都拐成弓形） | 研究、教材、官方示例的每模型直线占比中位数分别为 14%、16%、13%（测试模型多为直线，不参与统计） |
| 箭头可见长度 | 检查时低于 20px 判为不合格；退火仍偏好 38px 以上，但短直连不会为凑长度硬弯 | 官方示例最短的 5% 约 12px，教材约 30px |
| 极性符号间距 | 两个 `+/-` 符号中心至少 15px，不压文字、管道和其它箭头线 | Vensim 在箭头末端沿线往回 16px、垂直偏 9px 画极性字（实测误差约 5–7px） |
| 连线与文字净距 | 生成时 6px；检查时 3px；阀门旁的流量名按单行实际字宽裁边与避让 | 官方示例约 10% 的连线离其他文字不到 5px |

`preview` 导出的 SVG 把单控制点圆弧写成真正的圆弧命令，圆心和半径与 Vensim 的三点圆相同，线端为圆头；直线和 `shape=0` 直箭头直接写直线命令，排版和碰撞检查内部用 0.5px 容差的折线近似曲线。解析 `.mdl` 时会把本技能写出的 `shape=3` 共圆折线归一化回等价单控制点圆弧（`source_shape=3`），用户手绘的折线、垂直箭头保持原样。`preview --output 图.png [--size 1080p|2k|4k|宽x高] [--view 视图名|all]` 用 matplotlib 按同一套草图几何渲染结构图 PNG（方框存量、双线管道与阀门、云、弧线/直线箭头与极性、R/B 环标、`<Time>` 预留区）：

- `--view 视图名` 按 Vensim 视图分别导出；`--view all` 导出「全部视图一览」：每个视图裁到内容包围盒，所有视图共用同一比例尺（px/单位，各视图字号一致）与统一边距纵向排列并标出视图名，总览只排版视图、不改模型坐标（视图内部原有的留白照样保留）；默认画布按内容收紧，指定 `--size` 时严格按像素尺寸，比例尺取能同时放下最宽视图与全部视图高度的最大值，余量均分到边距与视图间距。
- 影子变量写 `<名称>`，尖括号内侧不加空格（`wrap_label` 对尖括号、括号、标点不插入空格）。
- 流向以左→右为主、多行时从上到下；同一张图内线宽一致（存量框 1.4、阀门 1.2、云 1.1、信息箭头 1.3、回路弧 1.1，按画布等比缩放）。
- 指定 `--size` 时保持真实长宽比（等比例缩放，宁可一个方向留白）；默认（不写 `--size`）按内容收紧。PNG 的字体同样逐字检查字形。

两端文字框贴得很近时，弧线的可见部分只剩一小段，20px 下限用来拦住这种情况。方程直接引用 Time、又没有画出 Time 箭头的变量，Vensim 会在它正下方约 29px 处自动加灰色 `<Time>`，排版时要预留这块位置。

### 直箭头与弯箭头的选择规则（`arc_routing.py`）

每条信息线先按图结构分类，再在候选弧度 k（带符号矢高/弦长，k=0 为直线）里选代价最低者：

| 场景 | 画法 | 说明 |
| --- | --- | --- |
| 普通单向因果输入、短连接、布局紧密处 | **直线（`shape=0`）** | 默认选择；无中间障碍、不穿过文字/管道/其它箭头时保持直线，不为“好看”硬拐成弓形 |
| 反馈回路（闭环）上的信息线 | **圆弧**，沿回路方向向圈外微弯，目标 k=0.12（可选 0.06/0.18） | 一眼看出 R/B 环；两节点回路（存量—流量）以管道中点为圈内参考，三节点以上用节点中心平均定外凸方向 |
| 双向 / 平行边（A↔B 或同一对节点多条线） | **圆弧**，向两侧对称微弯错开（目标 k=0.10） | 共线重叠会让两条线看起来只有一根 |
| 避障（直线会穿过变量框、文字标签、管道或另一条箭头） | **圆弧**，选弯度最小且不交叉的一侧绕开 | 硬约束优先于造型偏好；实在绕不开时宁可回到直线或较小弧度 |
| 跨区域长连线（弦长 ≥ 260px） | **轻微圆弧**，目标 k=0.05 且拱高封顶 26px | 减少与中间节点的擦碰，不画夸张大弧 |

- 回路/平行边若向外弯会压到文字、极性符号或交叉，依次退到较小弧度（0.06）或直线；普通直线箭头只在硬障碍或交叉时才弯，不为了挤开极性符号而弯曲——极性符号间距由节点排版负责（`polarity_conflicts` 是 `visual --strict` 的一项，退火/精修会挪节点消除）。
- 直线箭头写成官方 `shape=0`（`1|(0,0)|`），Vensim 11.1.0 默认渲染器与另存回写都保持这一形式；实测 `shape=1` 共线控制点同样干净且 Vensim 另存也会规范成 `shape=0`，所以直接写 `shape=0`。弯箭头仍写 `shape=3` 折线（`--arrow-encoding arc` 时才写 `shape=1`）。
- 极性符号 `+/-` 由 Vensim 自动画在箭头末端附近（沿线往回约 16px、垂直偏约 9px），本技能用同一估算位置检查：两符号中心距 ≥ 15px，不压文字框、管道或其它箭头线；`ev_adoption_zh.mdl` 的 `购买意愿`、`充电桩缺口` 与 `health_model` 的 `Rate C1 to C2`、`Discrepancy` 都在重建/重排后逐张实拍核对。
- 阀门附着的流量名不折行，碰撞与裁边按估算的单行字宽（按字号）取实际范围（如官方 `Rate C1 to C2` 记录半宽 20、实际约 40px 半宽），避免箭头指进文字中间。

## 布局

- 存量—流量链是骨架。单条链从左到右水平排列；几条链按原图的上下顺序成行，行间按跨行连线对齐。相邻两行中心至少隔 200px，两行流量名之间至少留 100px 放辅助变量（教材模型行距中位数约 180px）。
- 主链上跳过中间存量的流量分两种画法：只跳过一个存量、且原图画在主链旁边的（如“留级”），把被跳过的那段改成绕行支路，支路存量画在主链上方或下方，拐角阀门的名字放在夹角内侧；跨过整条主链的（如接种直接从易感到康复），画成主链外侧的直角折线管道，阀门在折线中段。两种画法都取自 Duggan 教材原图。
- 首尾相连的存量环（不少于 4 个存量）排成矩形回路：上排从左到右，下排从右到左，两端竖直连接，物料循环、人员流转这类结构常这样画。
- 参数放在它直接影响的变量旁边；只用于存量初值的参数放在存量正上方或正下方。
- 重要回路沿圆形或椭圆路径走，连线尽量不交叉（Sterman，*Fine-Tuning Your Causal Loop Diagrams*）。
- 回路标记 R/B 留在所属回路内部。排版时标记是退火里的一个节点：占一块空间，被所属回路的中心吸引，三个以上节点的回路要求落在多边形里，其他变量围绕它排布；只有存量和自己的流量组成的两节点回路，标记贴在管道旁边（离管道中点不超过 70px）。新建模型的回路由 `feedback_loops` 给出，已有模型先找出包住标记的最小回路。弧线定下来以后标记还压线或压字时，才在附近找空位，并且不越过管道。
- 图内只放模型对象、极性、延迟标记和回路标记，不加标题、图号、水印、彩色底或说明文字。

官方示例里交叉数为 0（全部视图），教材中位数 1，研究模型中位数 2、90% 分位 19。本 Skill 的标准是零交叉；结构上不可平面时（例如 K3,3），用影子变量引出连线来消除，影子拆分在报告中逐条列出。

## 极性、回路标记与未使用变量

- 箭头极性：`build` 默认给变量之间的因果链接标 `+`/`-`（方程推得出的按偏导；乘积等推不出的按基准运行逐时刻数值求偏导，只在该次运行的取值范围内成立），常量引出的链接不标，因为参数是外生输入、不在反馈结构里。有极性标注的 5 个参考模型里，作者标出了约 70% 的变量间链接和约 60% 的参数链接；要全标时用 `sketch.polarity: "all"`。
- 回路标记：只给核对过的回路画（方程推出、`links` 声明或数值偏导一致，整条回路在同一视图里），编号按 R、B 分别递增。圈的方向按回路在屏幕上的走向设定，参考模型里作者画的回路标记全部与此一致（测试覆盖）。
- 没有被任何方程使用的变量，Vensim 的 Check Model 会报 USE FLAG（只是提示，不影响仿真）。新建模型里没人用的常量直接报错，其他变量写 `~ :SUPPLEMENTARY` 作为输出指标；已有模型用 `check` 查，`fix --mark-supplementary` 标。交付前 `check --strict` 要零警告。

## 视图

Vensim 官方说明：视图像书的各页，每个视图讲模型的一部分，可以按生产、财务、客户这类部门划分，视图之间通过变量或影子变量连接（*How Views Work*）。Sterman 指出一次呈现复杂因果图会难以看清回路，应拆开画（*Fine-Tuning*，Part II）。

| 情况 | 做法 |
| --- | --- |
| 定义变量约 40 个以内 | 一个视图（官方示例每视图中位数 9 个变量，教材中位数 12 个，教材 90% 分位 34 个） |
| 更大的模型 | 按子系统分视图，每个视图对应一条主要存量链或一组紧密相关的机制，6–40 个定义变量（设计取值；研究模型每视图中位数 26 个、90% 分位 146 个，需要分视图） |
| 跨视图引用 | 在使用处放影子变量，不重复定义 |
| 不要做的 | 每个变量一个视图、只有两三个变量的碎视图、上百个变量挤在一个视图 |

`build` 的 JSON 里给变量写 `"view": "子系统名"` 即可分视图，引用其他视图的变量时会自动生成影子。流量和它两端的存量必须在同一个视图。`audit` 和 `visual` 会给出视图划分建议：少于 6 个定义变量提示合并，多于 40 个提示拆分，视图总数明显多于"定义变量数 / 10"时提示合并。

## 排版模式

| 模式 | 行为 | 适用 |
| --- | --- | --- |
| `auto`（默认） | 原图合格就不动；否则先试两种小改动：只挪开出问题的个别变量（弧线不动），或只重排弧线（坐标不动）。小改动后合格，或没有交叉、只剩零星文字问题，就保留作者版面并在报告中列出；问题多时才局部避让或整体重建，取缺陷少的结果 | 处理任何已有模型 |
| `natural` | 整体重建：骨架重排、退火、圆弧、必要时影子拆分 | 新建模型（`build` 默认）、原图很乱、用户要求重画 |
| `refine` | 只移动辅助变量和影子，存量、阀门、流量名不动；同时比较“只挪出问题的变量”和“整体避让”，缺陷一样多时取挪动少的 | 想保留大体版面 |
| `preserve` | 坐标不动，只重排弧线 | 只想改弧线或颜色 |

作者画得好的图应该保留。在 Duggan 教材的 Overshoot、SIR Policy 模型上实测，整体重建的效果不如原图，所以 `auto` 只在原图确实有问题时才重建。Overshoot 原图有两处文字相压，另有两条箭头穿过变量名。`auto` 挪开 2 个变量后，文字相压全部消除，穿字只剩作者原来的一条弧线（列在报告中），其余坐标和弧线不动。这些模型收在 [reference_models](../assets/reference_models/README.md)，遇到同类结构时可以先看作者的画法。

`--style monochrome` 把信息线统一成黑色，`native-blue` 统一成 Vensim 传统的纯蓝，`preserve` 保持原色。整体重建默认黑色。教材和测试模型的视图默认箭头色是蓝色（0-0-255），新版官方示例是灰色；论文印刷常用黑色。

## 配置

从 [layout_config.json](../assets/templates/layout_config.json) 开始改。常用键：

| 键 | 作用 |
| --- | --- |
| `view` / `skip_views` | 只处理某个视图，或跳过若干视图 |
| `node_positions` | `{变量名: [x, y]}`，人工固定个别变量，其他变量绕开它 |
| `lock_node_names` / `lock_object_ids` | 锁定变量（按名字或按对象 ID，后者适合同名影子） |
| `split_shadows` / `max_shadow_splits` | natural 是否用影子消除必然交叉（默认开启，最多 6 处） |
| `shadow_visibility` | `preserve`（默认，影子变量一律显示，符合 SKILL.md 与 NOTATION.md 的默认规则）、`orphan`（只隐藏没有连线的重复影子，旧默认，仅显式指定时使用）、`all`（显式强隐藏，只用于逐步展开演示） |
| `seed` | 退火随机种子，同一输入同一种子结果相同 |
| `max_allowed_crossings` | 允许保留的交叉数，默认 0 |
| `arrow_encoding` | 弧度写法：`polyline`（默认，`shape=3` 圆弧采样折线，兼容 Vensim 11 默认草图渲染器）或 `arc`（传统 `shape=1` 单控制点圆弧；Vensim 9/10 与 11 的 Compatible graphics 可用）。命令行 `layout --arrow-encoding` 同义 |

未知的键会直接报错。

## 字体与排版规范

### 字体来源与回退

| 顺序 | 字体 | 说明 |
| --- | --- | --- |
| 1（默认） | **Source Han Sans SC Regular**（思源黑体简体） | 随技能分发：`assets/fonts/SourceHanSansSC-Regular.otf`（SIL OFL 1.1，Adobe 官方 Release 2.005R，SHA-256 与覆盖统计见 [assets/fonts/README.md](../assets/fonts/README.md)）。自带拉丁字形，中西文同一字体、同一基线；只用 Regular 一个字重。 |
| 2（Windows 后备） | Microsoft YaHei、SimHei、SimSun、DengXian | 内置字体缺失或某个字符缺字时按序逐字回退 |
| 2（macOS 后备） | PingFang SC、Songti SC、STHeiti | 同上 |
| 2（Linux 后备） | Noto Sans CJK SC、WenQuanYi Zen Hei、WenQuanYi Micro Hei | 同上 |
| 3（兜底） | 其它已安装的 CJK 字体 | 排除 Last Resort / Unifont / Symbola / 彩色 emoji 这类占位或非文字字体 |

- 每次出图前用 matplotlib 的字体字符表（`FT2Font.get_charmap`）**逐字符**检查正文、轴标题、刻度标签、图例、情景名、标题与图内注释（含 `--xlabel/--ylabel/--title`）。
- 缺字时先按上表换字体；仍缺字就明确列出缺的字符并报警：`font_settings` 发 `UserWarning` 并写 stderr；`audit` 打印 `WARNING 字形覆盖: 字体缺少以下字形…`；`visual --strict` 判不通过（各视图记录 `glyph_missing`，报告含 `font_coverage`）；绘图/预览/手册导出把缺字写入清单的 `glyph_coverage`（`missing_chars`、`warning`）。
- 结果图导出：SVG 用 `svg.fonttype='path'` 把文字转成路径，PDF 用 `pdf.fonttype=42` 嵌入字体子集，PNG 按指定像素与 DPI 输出——没装该字体的机器打开也不乱码。
- 草图 `preview` 的 SVG/HTML 与 `manual.html` 是浏览器文档：CSS 字体栈为 `"Source Han Sans SC","Noto Sans CJK SC","PingFang SC","Microsoft YaHei","SimHei",sans-serif`，不含嵌入字体，依赖查看机器的中文字体；`manual` 的截图直接来自真实 Vensim 窗口。

### 样式 × 尺寸的字号与版式（`typography_spec`，写入 `.plot.json` 的 `typography`）

三种样式 `default` / `plain` / `report` 共用同一套字号比例，只有配色、线宽、编号开关与标记大小不同；字号随画布宽度相对 6.3 in 等比缩放（`scale = 宽 / 6.3 in`，0.6–4.0 封顶）：1080p@300dpi（6.4 in）1.0159 倍、2K（8.533 in）1.3545 倍、4K（12.8 in）2.0317 倍，默认尺寸（不写 `--size`，6.3 in）1.0 倍。

| 元素 | 字号（pt） | 默认 @scale=1 | 1080p | 2K | 4K | 字重 |
| --- | --- | --- | --- | --- | --- | --- |
| 标题（`--title` / suptitle） | 正文 + 1 | 13.0 | 13.19 | 17.25 | 25.38 | Regular |
| 轴标题（xlabel / ylabel） | 正文字号 | 12.0 | 12.19 | 16.25 | 24.38 | Regular |
| 刻度标签 | 正文 × 0.9 | 10.8 | 10.97 | 14.63 | 21.94 | Regular |
| 图例 / 曲线编号 | `legend_font_size` | 11.0 | 11.18 | 14.90 | 22.35 | Regular |
| 面板编号 `(a)(b)` | 正文 × 0.95 | 11.4 | 11.58 | 15.44 | 23.16 | Regular |
| 图内注释（相位图量纲提示） | max(7.0, 7.2 × scale) | 7.2 | 7.31 | 9.75 | 14.63 | Regular |

| 版式项 | 规范 |
| --- | --- |
| 字重 | 全部 Regular（不内置 Bold 字重，标题用 +1 pt 区分；省下约 17 MB） |
| 行距 | 多行文字 1.25 倍行高；图内默认不折行，轴标题单行 |
| 边距 | `tight_layout(pad=0.4 in)`；图例与坐标区净距 6 px；非背景像素包围盒 ≥ 画布宽 90%、高 85%、面积 75%（小多图 78%，相位图 75%） |
| 刻度与边框 | 刻度朝内，长度 3.5×scale pt，刻度文字与轴间距 4×scale pt；边框 0.8×scale pt；无网格 |
| 中西文混排 | 同一字体同一基线（不混用 Times / DejaVu）；负号用 ASCII hyphen（`axes.unicode_minus=False`）；数字刻度不用偏移量和科学计数 |
| 样式差异 | `default`：Okabe–Ito 配色 + 曲线编号，线宽 1.3，标记 7；`plain`：全黑 + 4 种线型 + 曲线编号；`report`：Okabe–Ito、线宽 1.6、标记 6、无编号、图例 11 pt |
| 单栏可读性 | 画布缩到 3.5 in（1/4 页宽）时最小有效字号 ≥ 6.0 pt（`effective_font_points` 写入清单） |

### Vensim 自身的字体（只读调查，不改 Vensim 文件）

| 用途 | 来源与设置 | skill 能否控制 |
| --- | --- | --- |
| 草图变量/阀门/注释文字 | MDL 词对象记录 `n,id,name,x,y,w,h,sh,bits,hid,hasf,tpos,bw,nav1,nav2,box,fill,font` 的 `font` 字段（`hasf` 位决定是否覆盖默认；官方帮助 Sketch Object Detail `24305.htm`）；默认字面来自 Vensim 的 Default Fonts / `DefaultVariableFace`；右键变量 Word Options 对话框可改（`23010.htm`），底部工具栏可改字号/粗体（`20135.htm`） | **能**：`build` 的 `sketch.font_family`（默认 `Vensim Sans SC`）与 `font_size`（默认 12），`layout` 保持原字段 |
| 图表标题与刻度 | 自定义图（`.vgd`）**没有**字体字段，必须在 Vensim Tools → Options 的 **Fonts** / **Graphs** 页设置（官方帮助 `24165.htm`、`24180.htm`）；`venple.ini` 的 `GraphFonts`（标题 48、刻度 16…）、`GraphLegendFonts`、`PrintFonts`、`DefaultFonts`、`DefaultFont2` 由 Vensim 自己读写（本机 Wine 实测的默认值） | 只读诊断（`vensim-info` 的 `font_diagnostics`），不代改 `venple.ini` |
| 界面控件（菜单、对话框、`Select View`） | Windows 用系统界面字体；Wine 的 wxWidgets 控件（MS Shell Dlg / Tahoma）缺中文字形时显示方块，需在 Wine 注册表 `HKCU\Software\Wine\Fonts\Replacements` 把 `MS Shell Dlg`、`MS Shell Dlg 2`、`Tahoma`、`Microsoft Sans Serif`、`Arial`、`Segoe UI` 映射到 `Vensim Sans SC` | 只读检测是否已配置；**不改用户注册表**（Wine 前缀级设置，真实 Windows 不需要） |
| Vensim 自带字体 | 安装包把 `VensimSansSC-Regular.otf` / `VensimSansSC-Bold.otf`、`VensimSans`、`VensimSerif` 等装进 `Windows\Fonts` | 只读列出（`vensim-info`） |

`vensim-info` 的 `font_diagnostics` 字段：`vensim_bundled_fonts`、`system_cjk_fonts`、`wine_font_replacements`（是否 Wine、是否已配置、映射表）、`venple_ini.font_keys` 与 `sketch_default_slot` / `graph_title_slot` / `graph_tick_slot`、`skill_defaults`、`controllable_by_skill`、`official_basis`、`wine_note`。真实 Windows 上若 Vensim 界面或图表出现乱码，按官方帮助在 Tools → Options 的 Fonts / Graphs 页选择中文字体（Vensim 自带 Vensim Sans SC，或系统的微软雅黑等）；不要照搬 Wine 的注册表做法。

## 交付前检查

1. `visual --strict` 通过：无交叉、无压字、无文字重叠、无过短箭头、无极性符号拥挤/压线、`<Time>` 预留区空着、云图标能显示。
2. `audit` 不再出现 `Vensim 11 渲染风险` 警告（`legacy_arc_arrows` 为空）。旧模型里 `shape=1` 的非共线单控制点圆弧在 Vensim 11.1.0 默认草图渲染器下会被画成横穿画布的长直线；`layout`（默认 `arrow_encoding=polyline`）会把这些箭头改写为 `shape=3` 折线。若必须保留 `shape=1`（`--arrow-encoding arc`），在 Vensim 11 中用 View → Compatible graphics 或 `venple.ini` 的 `[vensim] Renderer=1` 查看。
3. 用 Vensim 打开输出文件，逐个视图查看，运行 Check Model 和 Units Check。
4. 结构图从 Vensim 导出。`preview` 生成的 SVG/HTML/PNG 用的是估算字宽，只用来定位问题和交付前的结构示意，不能替代 Vensim 原生导出的结构图。
5. 字形覆盖：`audit` 不应出现 `字形覆盖` 缺字警告，`visual --strict` 因 `glyph_missing` 不通过时，换成内置思源黑体覆盖的字或在 `font_family` 里指定含这些字的字体。
