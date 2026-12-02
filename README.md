# LitRadar · 题眼

[![License](https://img.shields.io/badge/license-MIT-2f6f4f)](LICENSE)
[![Version](https://img.shields.io/badge/version-0.15.1-2f6f4f)](CHANGELOG.md)
[![DSH Plugin](https://img.shields.io/badge/DeepSeek%20Harness-plugin-2f6f4f)](dsh-plugin/)
[![Platform](https://img.shields.io/badge/platform-Windows%2010%2F11-555)](#环境要求)

> 从一个研究方向，到一套能开题的证据包。

输入一句话方向（可选平台、预算、周期），输出六件东西：领域全景、证据矩阵、单篇卡片、图表复刻清单、方向候选、开题卡。

```
dsh plugin add litradar-dsh-plugin
```

装完重开 DeepSeek Harness，左侧栏出现「题眼 LitRadar」。插件自带 Windows 引擎，不需要另装 Python。详细安装与卸载见[安装](#安装)。

**当前状态：`v0.15.1`（标准 DSH 插件，已上架插件市场）。** 市场搜 LitRadar 即可安装，插件自带 Windows 引擎，`dsh plugin add litradar-dsh-plugin` 装完即用，不需要另装 Python，也不再提供一键安装器。整条流水线仍是：OECD 学科口径 → 多源检索（13 个源，按权威程度排序）→ 相关性闸门 → 抓 OA 全文/图注 → 抽结构化卡片 → 引文校验 → 跨文献聚合 → 双模式开题报告（国内九节 / 国际 research proposal）→ 证据简报。v0.15.0 把开题报告从“预览 Word”改成正式出品：四套排版规范（GB/T 7713.2 学术论文式、学位论文式、开题报告式、国际 proposal 式）任选，直接生成可提交的 `开题报告.docx`；结果区的简报、报告、元数据改为独立窗口打开，不再覆盖面板。v0.15.1 修了两处：引擎查找顺序改为“环境变量 → 包内引擎 → 旧配置 → 旧安装目录”，不再被历史安装器残留顶掉；引擎构建补回主包，启动不再报模块缺失。v0.14.0 扩了本地库导入模板（10 列 → 20 列，平台层级归并四档，别名只留真异名，见 `docs/本地库导入模板.md`）。


一次真实运行（忆阻器类脑神经网络，`v0.6.0`）：候选 20 篇 → 同域 20 篇 → 全文 4 篇 → 卡片 3 张（PSPP 口径）→ 聚合 3 张 → 45,482 tokens → 45.8 KB 六件套简报，农业类干扰词出现 0 次。

一次真实运行（黄花棘豆内生真菌抗锈病）：检索 13 篇 → 抓取全文 10 篇 → 生成 8 张卡片 → 聚合 7 张 → 51,646 tokens → 52 KB 六件套简报。没有一张卡片编造引文：命中不到原文的字段一律降级为「待核」，不进结论。

## 长什么样

| 面板表单 | 实时进度 |
|---|---|
| ![面板](docs/screenshots/panel.png) | ![进度](docs/screenshots/progress.png) |

![架构](docs/screenshots/architecture.png)

## 为什么叫「题眼」

「题眼」是语文里的说法：一篇文章最要紧的那一句。文献也一样——作判断的依据不在摘要的套话里，而在支撑结论的那一句原文。LitRadar 要做的就是把这句「眼」找出来，再把它的位置钉死；Radar 指扫描与定位。

## 它解决什么

读文献最耗时的不是找，而是判断：

- 这个领域哪些已经做透了，哪些还在争？
- 每篇文章到底怎么设计的，n 是多少，测了什么？
- 这张图我能不能复刻，需要什么数据？
- 我现在的条件，能做哪几个方向？

LitRadar 把这几件事做成一条流水线，每条结论都要求带证据定位（页码/图号/原文引句），没有定位的进“待核”，不混进结论。

## 换个学科也能用（v0.6.0）

插件面向全学科。同一个方向输入进来，先按 OECD 选口径，再换卡片字段、归纳范式与过滤词：

| 学科 | 归纳范式 | 卡片字段 | 挡掉什么 |
|---|---|---|---|
| 材料与器件 | PSPP（制备—结构—性质—性能） | 体系与结构 / 工艺参数 / 表征检测 / 性能指标 | 盆栽、田间、小鼠、根际等生物实验词 |
| 植物—微生物 / 农学 | PICO | 群体 / 干预 / 对照 / 结局 | 器件、薄膜、退火等材料词 |
| 生物医学 | PICO | 人群 / 干预 / 对照 / 结局 | 与方向无关的物种与体外体系 |
| 通用 | 四要素 | 对象 / 方法 / 对照 / 结果 | 不启用闸门，全部放行 |

检索回来先过一道**相关性闸门**：标题与摘要里同时数“方向主题词命中”“学科词命中”“干扰词命中”，加权打分低于阈值的直接挡掉，并在简报开头写一份**检索体检**——候选多少、同域多少、挡掉多少、为什么挡、期刊与年份分布。若一篇都没留下，简报会红字警告“本次没有同域文献，后面的归纳不可用”，而不是硬凑结论。

另外两处防串味：本轮只抓本轮候选的全文、只聚合本轮生成的卡片，历史库里别的方向的卡片不会被拉进来；Europe PMC 全文接口临时故障时自动退到 NCBI efetch，同一份 JATS 照样解析。

**已知边界**：WOS / Scopus 没有公开的“账号密码登录”，只认机构订阅的 API Key；没有 Key 时这两家不出结果，不是插件漏检。OECD 子类用于定口径（闸门词表与卡片语义），不做硬过滤——这些库本身没有该字段，硬筛会把正常文献筛没。全文仍只有 PMC 系能给，WOS/Scopus/OpenAlex 命中的条目只出摘要级卡片并标注。

## 检索源：按权威程度排序（v0.13.0）

| 层级 | 源 | 定位 | 接入方式 | 全文 |
|---|---|---|---|---|
| 一级索引 | Web of Science | SCIE/SSCI/AHCI/CPCI，全学科引文索引 | 机构订阅 API Key | 无 |
| 一级索引 | Scopus | 全学科摘要与引文，Elsevier 口径 | 机构订阅 API Key（可加机构 Token） | 无 |
| 中文核心索引 | 中国知网 CNKI | 中文期刊/学位论文/会议/年鉴；北大核心、CSSCI、CSCD 的主要平台 | 校园网/VPN，无公开检索 API | 机构权限内可下 |
| 中文核心索引 | CSCD | 中文科技期刊引文 | 机构 IP | 无 |
| 中文核心索引 | CSSCI | 中文人文社科期刊引文 | 机构 IP | 无 |
| 中文全文库 | 万方数据 | 期刊/学位论文/会议/标准 | 校园网/VPN | 机构权限内可下 |
| 中文全文库 | 维普中文期刊 | 中文期刊全文 | 校园网/VPN | 机构权限内可下 |
| 专业文摘 | PubMed / MEDLINE | 生物医学与生命科学权威题录 | 免费，建议填邮箱 | 仅 PMC 部分 |
| 专业文摘 | Europe PMC | 生命科学、预印本、专利 | 免费 | 有，含图注 |
| 开放元数据 | Crossref | 全球 DOI 题录 | 免费，建议填邮箱 | 无 |
| 开放元数据 | OpenAlex | 全学科题录与引用 | 免费，建议填邮箱 | 部分 OA |
| 开放元数据 | Semantic Scholar | 语义检索与引用 | 免费，可选 Key | 部分 OA |
| 预印本 | arXiv | 物理/数学/计算机/定量生物 | 免费 | 有，但未经同行评议 |

可直接检索的源在界面勾选即用；WOS / Scopus 点“配置”填 Key，Key 存本机 `LITRADAR_HOME/credentials.json`（不进仓库、不回显、不写日志）。CNKI、CSCD、CSSCI、万方、维普按机构 IP 或校园 VPN 访问，插件只提供入口与题录核对，不保存账号密码、不模拟登录、不绕付费墙；需要引用其中文献时，按题录信息手工补进参考文献，正文结论仍以能核到原文的文献为准。

兰大已购的中文库以 CNKI、万方、维普、CSCD、CSSCI 为主，外文库包含 Web of Science SCIE/SSCI/AHCI、JCR、CPCI 等，具体以图书馆当期开通页为准；Scopus 是否开通以本校入口为准。

没配 Key 的源不会拖垮整轮：其它源照常检索，日志里写明哪家失败、为什么；填了“有效期至”的 Key 过期后自动清除并弹出重新填写，旧凭据不留在文件里。

## 研究单元：全球公开库 / 国内本地库（v0.13.0）

研究单元输入框上方有两个页签，两条线各查各的，结果不混：

- **全球机构库（A 线）**：并发查 ROR v2、OpenAlex institutions、Wikidata；输入研究所、实验室、中心、大学名即可。记录带来源、国家、类型、父机构与 ROR/OpenAlex/Wikidata ID。ROR 只收独立注册的机构/实验室，不保证收录每所大学内部的院系、研究所和研究组；OpenAlex、Wikidata 同样不是内部组织树的完整清单。
- **国内本地库（B 线）**：不联网，查用户目录里的本地库。内置两层种子：教育部《全国普通高等学校名单（截至 2026-06-17）》2952 所 + 成人高校 244 所，共 3196 所学校层记录；兰州大学校级科研机构与各学院院所 327 条，覆盖 37 个院系/校级方向，包含马克思主义学院、草科院、管理学院、文学院、化学院、信息院、核学院、医学院等公开可核验的院所与平台。支持 CSV/JSON 增量导入，界面提供模板下载；用户导入的单元与种子同库，落 `LITRADAR_HOME/data/local_units.json`。
- 两条线 ID 空间分开：全球 `ror:` / `openalex:` / `wikidata:`，本地 `cn:univ:` / `cn:local:` / `lzu-`；同名不自动合并，只有全球记录明确带 ROR 映射时才在 A 线内部合并。
- 选学校层记录只填“单位”，不把学校当成研究群；选院内单元才填研究群，并带负责人、方向、平台、来源 URL 与核验日期。
- 找不到负责人、方向或成员就留空，不按论文数、姓名或职称反推。
- 公开库没收录的单元随时可用“使用当前输入”兜底，也可以导入本院名单后下次直接搜。
- 检索结果缓存 10 分钟；单个全球源超时不影响其它源。所有档案都显示来源，默认不覆盖用户输入。

**导入模板（v0.14.0，20 列）**：模板列扩到 20 列，补上英文名、上级单元、首席科学家、平台名称这些后端早已支持、模板却没暴露的字段；`平台层级` 写松了也能归并成四档之一（`省级重点实验室`、`省部共建`、`工程中心`、`野外站` → 省部级；`国家重点实验室`、`国家级` → 国家级；`学院`、`系` → 普通高校院系），认不出的写法原样保留、不替用户猜档。别名收在 3 条以内，且只收“异名”——全称的连续片段（如“草地微生物”之于“草地微生物研究中心”）会被丢弃，那类写法属于简称。逐列说明见 [`docs/本地库导入模板.md`](docs/本地库导入模板.md)。

**边界**：国内没有单一权威库完整收录每所大学内部的研究所、中心与课题组。B 线现在保证“全国高校学校层全量 + 兰州大学校级科研机构与学院院所已按官网整理”，其他高校院内单元仍靠 CSV/JSON 增量导入。兰大官网只写“设有 N 个研究所”却不列名字的少数单元，不按数量猜名字，等官网公布后再补。因此不承诺数学意义上的“国内所有科研单元”。

## 交付：双模式开题报告 + 排版交接包

主流程不再追求在插件里排出一份“像学校模板”的 Word。每次运行在 `runs/<时间戳>/` 下产出：

- `proposal.md`：唯一内容源，稳定标题层级、表格、引用编号、`待申请人补充` 标记；
- `proposal.meta.json`：文档类型、模式、语言、章节顺序、引用格式、字数说明、证据统计、内容哈希、交接文件名；
- `sources.csv`：引文索引，`C1` 对应正文与证据卡；
- `assets/`：论文原图、复刻图、流程图放这里，用相对路径引用；
- `开题报告.docx`：按 `--docx-style` 出的正式 Word（`a` GB/T 7713.2 学术论文式、`b` 学位论文式、`c` 开题报告式、`d` 国际 proposal 式；`none` 不出）。

两种结构：

- `cn`（默认）：国内通行九节骨架——立项依据（背景 → 国内外现状 → 不足）→ 研究目标 → 研究内容 → 研究方案与技术路线 → 创新点 → 可行性分析 → 预期成果 → 进度安排 → 参考文献。
- `intl`：国际 research proposal 结构——Abstract → Introduction and Problem Statement → Literature Review and Research Gap → Research Questions and Hypotheses → Theoretical / Conceptual Framework → Research Design and Methodology → Data, Materials, and Ethical Considerations → Timeline and Budget → Expected Outcomes and Contribution → Risk, Limitations, and Mitigation → References。

两套模式共用同一套证据层（检索、卡片、引文校验、聚合），只换大纲规划和章节写法；不会重复跑检索。附录 A 证据矩阵、附录 B 检索体检、附录 C 单篇卡片与证据定位对两种模式都保留。卡片和证据矩阵是**附录**，正文只写能从证据里推出来的话；推不出来的标“待定/待申请人补充”。

`intl` 目前输出英文标题 + 中文正文，作为“国际结构的中文稿”；英文成稿由下游翻译/排版 agent 处理，插件不伪造英文内容。

## 学科口径：OECD/Frascati 2007

分类按 Frascati Manual 2007 的 Fields of Science：6 个一级领域、42 个二级子类，代码沿用 1.1–6.5，每个子类带英文名与一组专业主题词（如 2.5 材料工程：thin film / alloy / microstructure / memristor）。

三处用途：界面选口径；规划检索式时把该子类主题词交给模型，要求落在专业义上，避免跨学科同形词（材料里的 “neural network” 被拉去神经科学）；检索完成后按标题词表给结果打标，报告里给出“同域文献学科分布”，所选子类吻合度低于 50% 会提示口径可能选窄或方向跨子类。分类只做口径与体检，不做硬过滤——WOS/Scopus/PubMed 本身没有这个字段。

42 个子类全部映射到七套内部归纳档案（材料、农学、生物医学、工程、社会科学、人文、通用），子类一选就决定卡片字段与归纳范式；工程类按 RDVM（需求—设计—验证—指标）、社科按 PMEP（现象—机制—证据—政策）、人文按 TCIA（文本—语境—阐释—史料）。界面只保留 OECD 大类与子类，子类必选。

## 研究群条件与研究规范（v0.13.0）

先填可核对的事实：单位（ROR 机构）、院系/部门、研究群、研究群负责人、申请人身份、研究群平台层级、研究群代表性成果与贡献、开放科学实践、研究群人数、在研项目层级。单位可用 ROR 下拉带入；研究群输入框分“全球机构库 / 国内本地库”两个页签：全球线查 ROR / OpenAlex / Wikidata，国内线查教育部全国高校底座与已核验校内单元，选中后自动带上级单位、院系、负责人、方向、平台与来源。国内线找不到的院内单元可用“使用当前输入”自定义，或导入本院 CSV/JSON 名单。单位、研究群或研究条件改完会自动重算五维，也可以点“生成研究群画像”手动复核。五维以研究群平台、队伍、项目、公开成果和填写事实按规则推算，逐项可改档位，改过的项不会被重新推算覆盖。

五维口径按通讯评议常用结构：研究群学术水平（0.30）、研究平台与条件（0.20）、前期研究基础（0.20）、队伍组成（0.15）、经费与项目保障（0.15）。综合分 ≥4.2 记“强”、≥3.0 记“中”、其余“弱”，短板写进报告第六节并给出补法（合作、共享平台、缩小目标、分期实施）。

成果评价采用 DORA（San Francisco Declaration on Research Assessment）原则：以代表作、具体贡献与研究质量为主，不把期刊影响因子、h-index、引用数当作单个替代指标；代表作要求逐篇写明作者位次与个人贡献。

研究条件与研究规范并进同一模块，按“研究方式—资源与周期—规范与合规—成果评价”四组填写：研究类型、数据来源、平台使用方式、经费量级、可投入周期、湿实验条件、伦理与合规、报告规范、数据管理、成果评价口径。报告规范按研究类型选择：动物实验 ARRIVE 2.0、随机试验 CONSORT、系统综述 PRISMA、观察性研究 STROBE、预测模型 TRIPOD；数据按 FAIR 原则与数据管理计划（DMP）归档。

数据不写入 `team.json`：这些条件只在本次页面内参与推算，刷新后恢复默认；单位与作者候选来自 ROR/OpenAlex/Crossref 的公开元数据，最终以申请人确认的版本为准。

## 目录约定

- 仓库只放代码、测试与文档，不放运行产物。
- 运行产物（`runs/`、`fulltext/`、`data/`）走 `LITRADAR_HOME`，默认 `~/.litradar`，与仓库分开。
- 需要给人看的成品（正式 Word/PDF 开题报告、PPT、产品简介）放到指定的工作目录，仓库里不留副本。

## 环境要求

| 项 | 要求 |
|---|---|
| 系统 | Windows 10 / 11（引擎是 Windows 可执行文件） |
| DeepSeek Harness | 0.1.5-rc 或更高 |
| Node | 20 以上（DSH 自带） |
| Python | 装插件不需要；只有源码开发要 3.11+ |

## 安装

> 当前版本 `v0.15.1`，只以 DSH 插件形式分发，已收录于插件市场。插件包里自带 `litradar-engine.exe`，装完即用，不需要另装 Python；一键安装器和 `install.ps1` 已全部移除。

### 方式一：从插件市场安装（推荐）

在 DeepSeek Harness 的插件市场搜 **LitRadar**，点安装即可。等效命令行：

```bash
dsh plugin add litradar-dsh-plugin
```

装完完全退出并重开 DeepSeek Harness，左侧栏「新会话」下面出现「题眼 LitRadar」。

### 方式二：从 Release 装本地包

到 [Releases](../../releases) 下载 `litradar-dsh-plugin-0.15.1.tgz`，在 PowerShell 里：

```powershell
dsh plugin add .\litradar-dsh-plugin-0.15.1.tgz
```

卸载：

```powershell
dsh plugin remove litradar-dsh-plugin
```

插件自带的引擎已经在包里，不需要另外下载引擎或解压；`litradar-engine.exe` 单独挂在 Release 上只是为了排查问题时能直接双击试。

### 方式三：只在本机跑引擎（开发用）

需要 Python 3.11+，运行时不装额外依赖（PyYAML 用于读 DSH 配置）。

```powershell
.\litradar.cmd run --direction "香豆素如何塑造植物根际微生物组" --limit 20
.\litradar.cmd serve --port 8899     # 浏览器开 http://127.0.0.1:8899
```

## 用法

```bash
# 一条命令跑完整流水线：规划检索式 → 检索 → 抓全文 → 抽卡片 → 聚合 → 写简报
litradar run --direction "香豆素如何塑造植物根际微生物组" --search-limit 40 --card-limit 8

# 国际 research proposal 结构，Word 用国际 proposal 排版
litradar run --direction "香豆素如何塑造植物根际微生物组" --proposal-mode intl --docx-style d

# 产物在 $LITRADAR_HOME/runs/<时间戳>/：proposal.md、proposal.meta.json、sources.csv、assets/、report.md、papers.csv、summary.json

# 直接检索
litradar search --query "coumarin AND rhizosphere" --limit 60

# 用 PICO 四格拼检索式（同义词用 | 分隔）
litradar search \
  --pico population="Oxytropis ochrocephala|黄花棘豆" intervention="endophyte|内生真菌" \
  --years 2012-2026 --limit 60

# 看库内统计、导出
litradar stats
litradar export --out papers.csv

# 抓 OA 全文、图注与原图直链（默认抓 20 篇，可断点续跑）
litradar fetch --limit 20

# 只看某一篇抓到的图/表
litradar list-figures --pmcid PMC13529732
```

默认库在 `~/.litradar/data/litradar.db`，可用 `LITRADAR_HOME` 或 `--db` 改；全文 XML 存在 `$LITRADAR_HOME/fulltext/`。

Windows 下可直接用仓库根目录的 `litradar.cmd`（走系统 Python，不需要虚拟环境）：

```powershell
.\litradar.cmd fetch --limit 20
```

程序会自动读取系统代理（Clash 等），不需要额外设 `HTTPS_PROXY`。

## 数据与边界

- 13 个源可勾选；能直接检索的（Europe PMC、PubMed、Crossref、OpenAlex、Semantic Scholar、arXiv）装完即用，WOS / Scopus 需机构 API Key。
- 中文库（CNKI、万方、维普、CSCD、CSSCI）没有公开检索接口，只提供入口与题录核对，不模拟登录、不绕付费墙。
- 全文只有 PMC 系能给；其它源命中的条目出摘要级卡片并标注“仅摘要”。
- 卡片必须带证据定位；没有就标“待核”。
- 不生成不存在的文献、数据、图。
- 只给图表复刻方案，不生成成品图。
- 方向建议是候选，不是结论。

## 路线图

| 版本 | 内容 | 状态 |
| --- | --- | --- |
| v0.1.0 | Europe PMC 检索、PICO 检索式、SQLite、CSV 导出、测试与 CI | ✅ |
| v0.2.0 | OA 全文与图注抓取（JATS XML + `cloudpmc-urn` CDN）、引用句配对 | ✅ |
| v0.3.0 | 结构化卡片抽取、领域聚合、六件套简报、本地 Web 界面、DSH 插件 | ✅ |
| v0.4.0 | DSH 模型自动发现 + provider 路由、可分发包（tgz + 引擎 zip + 安装/卸载脚本） | ✅ |
| v0.5.0 | 进度面板实时活动日志与心跳、重试可见、输入框示例中性化、年份改起止日期选择器 | ✅ |
| v0.6.0—v0.12.0 | 全学科卡片范式（PICO / PSPP / RDVM / PMEP / TCIA）、相关性闸门与检索体检、13 个检索源、研究单元双线（全球 ROR / 国内本地库）、研究群五维画像 | ✅ |
| v0.13.0 | 中文库入口与题录核对、WOS/Scopus Key 管理、`LITRADAR_HOME` 运行数据分离、DSH 插件成形 | ✅ |
| v0.14.0 | 本地库导入模板扩到 20 列、平台层级归并四档 | ✅ |
| v0.15.0 | 四套正式 Word 排版、结果独立阅读窗、插件自带引擎、上架插件市场、安装器全部下架 | ✅ |
| v0.15.1 | 引擎查找顺序改为包内优先，修引擎构建缺包 | ✅ |
| 下一步 | 并行抓取、图表复刻清单自动生成、中文库批量题录导入 | 计划中 |

## 仓库结构

```
src/litradar/      # 引擎：检索、全文、卡片、聚合、简报、Web、模型发现
dsh-plugin/        # DSH 插件包（宿主侧 + 客户端侧）
packaging/         # 引擎打包入口（PyInstaller）
scripts/pack.ps1   # 打 dist/ 分发包
tests/             # 离线单测，不依赖网络
docs/              # 架构与插件说明
.github/workflows/ # CI 与 Release
```

## 参与

见 [CONTRIBUTING.md](CONTRIBUTING.md)。提交用语义化前缀：`feat:`、`fix:`、`docs:`、`test:`、`chore:`。

## License

MIT

