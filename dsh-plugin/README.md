# 题眼 LitRadar · DSH 插件

把 LitRadar 挂进 DeepSeek Harness 左侧栏，插件自带一份 Windows 引擎，装完即用，不需要另装 Python。

- 宿主侧（`lib/index.js`）：DSH 启动时探活 `127.0.0.1:8899`，没跑就拉起包内的 `engine/litradar-engine.exe`，随 DSH 退出而停。
- 浏览器侧（`lib/client.js`）：左侧栏入口 + 主面板，面板内嵌引擎界面。
- 模型 Key 沿用 DSH 凭据（`~/.dsh/.credentials.yaml` 里的 `DEEPSEEK_API_KEY`），面板里不用再填。

## 安装

市场里搜 `LitRadar` 点安装，或者命令行：

```powershell
dsh plugin --profile web add litradar-dsh-plugin
```

从源码装：

```powershell
dsh plugin --profile web add "link:D:/Projects/LitRadar/dsh-plugin"
```

`cordis.patch.yml` 负责把插件插进 Loader 树，`dsh.client` 声明负责把 `lib/client.js` 发布成浏览器 bundle。改完任何一侧都要重启 DSH 才会重组插件树。

## 目录

| 文件 | 作用 |
|---|---|
| `lib/index.js` | 宿主侧：探活 + 拉起引擎，随 DSH 退出而停 |
| `lib/client.js` | 浏览器侧：左侧栏图标 + 主面板 |
| `cordis.patch.yml` | 挂载行 `id: litradar` |
| `engine/litradar-engine.exe` | Windows 引擎，Python 已打包进去 |

## 可调环境变量

| 变量 | 作用 |
|---|---|
| `LITRADAR_ENGINE_EXE` | 指定引擎可执行文件，优先于包内引擎 |
| `LITRADAR_PORT` | 端口，默认 `8899` |
| `LITRADAR_HOME` | 运行数据目录，默认 `~/.litradar` |

## 验证

1. 启动 DSH，左侧栏出现「题眼 LitRadar」，状态点变绿；
2. 面板里填方向、选 Word 排版，点「开始分析」；
3. 结果区的「证据简报 / 开题报告 / 交接元数据」各开一个独立窗口，关掉不影响面板；「开题报告 Word」直接下载 docx。
