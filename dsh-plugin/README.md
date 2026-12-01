# 题眼 LitRadar · DSH 插件

把 LitRadar 挂进 DeepSeek Harness 左侧栏。插件自带一份 Windows 引擎，市场装完即用，不需要另装 Python。

输入一句研究方向，输出证据简报、单篇卡片、跨文献聚合和一份按规范排好版的开题报告 Word。

## 环境要求

| 项 | 要求 |
|---|---|
| 系统 | Windows 10 / 11（引擎是 Windows 可执行文件） |
| DeepSeek Harness | 0.1.5-rc 或更高 |
| Node | 20 以上（DSH 自带） |
| Python | 不需要 |
| 网络 | 首次检索需要联网；未配 Key 时用 DSH 里的模型凭据 |

## 安装

市场里搜 `LitRadar` 点安装，或者命令行装 npm 包：

```powershell
dsh plugin add litradar-dsh-plugin
```

从 Release 装本地包：

```powershell
dsh plugin add .\litradar-dsh-plugin-0.15.0.tgz
```

从源码装（先克隆仓库）：

```powershell
git clone https://github.com/culturedupright/litradar.git
dsh plugin add link:.\litradar\dsh-plugin
```

装完完全退出并重开 DeepSeek Harness，左侧栏「新会话」下面出现「题眼 LitRadar」，状态点变绿即为引擎已就绪。

## 使用

1. 面板里填研究方向（可选平台、预算、周期）。
2. 选报告结构与 Word 排版：GB/T 7713.2 学术论文式 / 学位论文式 / 开题报告式 / 国际 proposal 式。
3. 点「开始分析」，右侧实时显示阶段进度。
4. 结果区的「证据简报 / 开题报告 / 交接元数据」各开一个独立窗口，关掉不影响面板；「开题报告 Word」直接下载 docx。

## 配置

模型 Key 默认沿用 DSH 凭据（`~/.dsh/.credentials.yaml` 里的 `DEEPSEEK_API_KEY`），面板里不用填。

| 环境变量 | 作用 |
|---|---|
| `LITRADAR_ENGINE_EXE` | 指定引擎可执行文件，优先于包内引擎 |
| `LITRADAR_PORT` | 端口，默认 `8899` |
| `LITRADAR_HOME` | 运行数据目录，默认 `~/.litradar` |

## 卸载

```powershell
dsh plugin remove litradar-dsh-plugin
```

引擎进程随 DSH 退出而停；运行数据留在 `~/.litradar`，要一起清掉就手动删这个目录。

## 目录

| 文件 | 作用 |
|---|---|
| `lib/index.js` | 宿主侧：探活 `127.0.0.1:8899`，没跑就拉起包内引擎，随 DSH 退出而停 |
| `lib/client.js` | 浏览器侧：左侧栏图标 + 主面板 |
| `cordis.patch.yml` | 挂载行 `id: litradar` |
| `engine/litradar-engine.exe` | Windows 引擎，Python 运行时已打包进去 |
| `assets/icon-180.png` | 市场卡片图标 |

`cordis.patch.yml` 负责把插件插进 Loader 树，`dsh.client` 声明负责把 `lib/client.js` 发布成浏览器 bundle。改完任何一侧都要重启 DSH 才会重组插件树。

## 故障排查

| 现象 | 处理 |
|---|---|
| 左侧栏没有入口 | 确认 DSH 已完全退出重开；`dsh plugin list` 里能看到 `litradar-dsh-plugin` |
| 面板能开、状态点是灰的 | 端口 8899 被别的进程占着，或引擎被杀软拦了；设 `LITRADAR_PORT` 换端口后重启 |
| 检索阶段报 Key 无效 | DSH 凭据里的 `DEEPSEEK_API_KEY` 过期，重登 DSH 或换 Key |
| Word 打不开 | 需要 Word 2016 及以上或 WPS；文件本身是标准 docx |

## License

MIT，见 [LICENSE](LICENSE)。仓库其余部分见 [README](../README.md)。
