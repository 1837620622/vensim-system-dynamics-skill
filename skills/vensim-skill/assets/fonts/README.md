# 内置字体（Source Han Sans SC / 思源黑体简体）

本目录存放技能自带的唯一字体文件，所有 Python 出图（结果图 PNG/PDF/SVG、草图预览 PNG）默认使用它；
系统字体只作为后备。`font_support.py` 在运行时用
`matplotlib.font_manager.fontManager.addfont()` 登记它，再按平台回退链逐字检查字形。

| 项目 | 内容 |
| --- | --- |
| 字体 | Source Han Sans SC Regular（简体中文黑体，含拉丁字形） |
| 文件 | `SourceHanSansSC-Regular.otf`（OpenType/CFF，16,529,832 字节 ≈ 15.8 MiB） |
| 字体内部家族名 | `Source Han Sans SC`（style `Regular`，65,535 字形，字符表 44,853 个码位） |
| 许可 | SIL Open Font License 1.1，全文见同目录 [`LICENSE.txt`](LICENSE.txt)（4,463 字节） |
| 上游仓库 | <https://github.com/adobe-fonts/source-han-sans> |
| 发布版本 | Release tag **2.005R**（2025-06-18），资产 `09_SourceHanSansSC.zip`（95,177,106 字节） |
| 官方 SHA-256（Release 资产） | `ef7364f7ac2564be1ae9c1d74276de2653fe38b73449070398c4fc0b7e032ff1`（与 GitHub Releases API 的 asset digest 一致） |
| 包内路径 | `OTF/SimplifiedChinese/SourceHanSansSC-Regular.otf` |
| 字体文件 SHA-256 | `f1d8611151880c6c336aabeac4640ef434fa13cbfbf1ffe82d0a71b2a5637256` |
| 许可文件 SHA-256 | `fcac737e761ec63dbfbdce11030a1780161920d80315edba9c8beff1c2bac5a2` |

## 覆盖范围（测试 `tests/test_fonts.py` 断言）

- GB2312 全部汉字 **6763 / 6763** 覆盖（一级字 3755 / 3755、二级字 3008 / 3008）；
- ASCII 可打印字符 95 / 95，常用标点 `− – — ± × ÷ ≥ ≤ ° ％ ‰ · … “ ” ‘ ’ （ ） 【 】 《 》 、 。 ， ； ： ？ ！ ￥` 全覆盖；
- 技能内置全部中文文案（`skills/vensim-skill/` 下的脚本、模板、过程文件、参考模型与参考文档里的 CJK 字符）100% 覆盖。

## 为什么只内置 Regular 一个字重

Regular 已占 16.5 MB；再内置 Bold（`SourceHanSansSC-Bold.otf` 16,963,428 字节）会让仓库与 Release 压缩包
再各增加约 17 MB / 14 MB。结果图的标题、轴标题、图例用字号区分（标题比正文大 1 pt），不靠粗体，
因此只内置 Regular；字重统一为 Regular，中西文同一字体、同一基线。

## 体积代价

- 仓库工作区：`SourceHanSansSC-Regular.otf` 16,529,832 字节 + 许可与说明约 5 KB；
- 打包产物 `vensim-skill-v2.12.1.zip`：字体 deflate 后 13,733,951 字节，zip 共 86 个成员、约 14.1 MB（2.10.0 为 371,459 字节，约 +13.75 MB）；
- `tools/package_release.py` 自动收录 `skills/vensim-skill/` 下 git 跟踪的发布文件（排除 `*.vdfx`/`*.vdf`/`*.3vmfx`/`*.out`/`*.log`/`*.tmp` 等仿真与临时产物），字体随 zip 一起分发；
  `.gitattributes` 将 `*.otf` 标为二进制，避免跨平台换行改写。

## 运行时行为

- 默认字体：`Source Han Sans SC`；回退顺序见 `references/APPEARANCE.md` 与 README「字体与中文显示」。
- SVG 导出 `svg.fonttype='path'`（文字转路径），PDF 导出 `pdf.fonttype=42`（嵌入 TrueType/CFF 子集），
  没装该字体的机器打开也不乱码；PNG 按像素尺寸与 DPI 输出。
- 缺字时先换回退字体，仍缺字则明确列出字符并在 `audit`、`visual --strict` 与导出清单（`.plot.json` 的
  `glyph_coverage`）和 stderr 报警（`tests/test_fonts.py` 在 Linux 环境用真实缺字场景回归）。
