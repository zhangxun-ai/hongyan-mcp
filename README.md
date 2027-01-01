<!-- mcp-name: io.github.zhangxun-ai/hongyan-mcp -->
<div align="center">

# 红研 MCP & Agent Skills (`hongyan-mcp`)

**小红书对标账号分析、小红书评论分析、抖音文案提取、B站视频总结、YouTube双语字幕、TikTok选品数据分析与微信公众号精读 —— 7+1 旗舰 Agent Skills + 12 个本地浏览器只读核心 MCP 工具（零第三方依赖 · 零 Cookie 导出）**

[![CI](https://github.com/zhangxun-ai/hongyan-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/zhangxun-ai/hongyan-mcp/actions/workflows/ci.yml)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Zero Dependencies](https://img.shields.io/badge/零第三方依赖-Python_标准库-2ea44f)](pyproject.toml)
[![MCP](https://img.shields.io/badge/MCP-2025--11--25-6f42c1)](https://modelcontextprotocol.io/)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

[![Chrome Web Store](https://img.shields.io/badge/Chrome_应用商店-红研扩展-4285F4?logo=googlechrome&logoColor=white)](https://chromewebstore.google.com/detail/pjdbnlfpofkgcglogmdgplamgabooceo)
[![Edge Add-ons](https://img.shields.io/badge/Edge_加载项-国内免代理直装-0078D7?logo=microsoftedge&logoColor=white)](https://microsoftedge.microsoft.com/addons/detail/hongyan-%E2%80%94-content-researc/gbdlhnjghmnfhcmndcpjnhbgnfiojdfn?hl=zh-CN)
[![Official Guide](https://img.shields.io/badge/图文教程-5_分钟连好_MCP-E11D48)](https://extensions.zhangxun.org/hongyan/ai-agent-mcp/)
[![Case Playbook](https://img.shields.io/badge/实战案例-4_组有无_MCP_对比-10B981)](https://extensions.zhangxun.org/hongyan/mcp-cases/)

**简体中文** | [English Documentation](README.en.md) | [在线低粉爆款测算台](https://extensions.zhangxun.org/hongyan/low-follower-viral/#try) | [在线评论筛选台](https://extensions.zhangxun.org/hongyan/demand-research/#try) | [7 大客户端排错指南](https://extensions.zhangxun.org/hongyan/mcp-clients-guide/) | [4 大实战对比案例](https://extensions.zhangxun.org/hongyan/mcp-cases/) | [提示词库](examples/prompts.md) | [安全架构](SECURITY.md)

</div>

---

想高效完成**小红书对标账号分析**与低粉爆款识别、深挖**小红书评论分析**里的 0 赞购买痛点、一键搞定**抖音文案提取**与**B站视频总结**、精读 **YouTube双语字幕**、排查 **TikTok选品数据分析**中的自然流黑马，并把结构化结论沉淀到**飞书多维表格同步**或 **Obsidian剪藏**？

**红研（Hongyan）** 提供一套专为中文创作者、跨境电商选品与知识学习者打造的 **`7+1` 旗舰中英双语（中文优先）Agent Skills + 本机浏览器只读 MCP 桥接器**，原生适配 **Claude Code MCP**、**Cherry Studio MCP**、**TRAE MCP**、**WorkBuddy 技能**、Cursor、Codex、OpenClaw 与豆包电脑版：

- **免装扩展即可起步（离线零依赖）**：内置 `7+1` 高频实战 Skills（含零依赖 Python 标准库评论痛点聚类脚本与脱敏样本表），未装浏览器扩展时也能直接分析本地评论 CSV、作品统计表、公众号长文或 SRT/VTT 字幕稿，输出绑定行号与 `[mm:ss]` 时间戳的选题报告；
- **只读公开页面，零 Cookie 导出**：连接桌面 Chrome / Edge 红研扩展后，仅在用户本人在场开启开关的前提下只读当前浏览器已加载的公开页面与本机授权资料库；绝不读取或导出任何平台 Cookie、会话令牌或密码，同平台串行冷却，遇平台验证立即暂停并保留已得样本；
- **每个判断都能回查原话与原片**：所有结论强制绑定评论行号、原话摘录与 `[mm:ss]` 原片时间戳，支持飞书多维表格同步与保留个人批注区的 Obsidian 剪藏归档。

---

## 一、 一键安装 `7+1` 旗舰中文+双语 Skills（无需插件也可先体验离线分析）

支持 **Claude Code MCP / Skills、TRAE MCP / Skills、WorkBuddy 技能、Cursor、Codex、OpenClaw（小龙虾）、Antigravity** 等主流桌面 Agent：

```bash
# 一次安装完整 7+1 旗舰技能矩阵（默认发现根入口 hongyan 及全部 7 个专项子技能）
npx skills add zhangxun-ai/hongyan-mcp --full-depth

# 或按需单独安装某一个专项技能（例如小红书评论分析）
npx skills add zhangxun-ai/hongyan-mcp --full-depth --skill xhs-comment-analyzer
```

| Skill ID | 定位与高频场景 | 无红研扩展时可独立离线完成 | 连接红研扩展（本机只读 MCP）后解锁 |
| :--- | :--- | :--- | :--- |
| **`hongyan`**（根门面入口） | 全能总入口路由 | 自动识别任务意图，精准调度下方 7 大专项方法论与安全边界 | 统一协调 `hongyan_*` 本机只读浏览器桥接与本地资料库检索 |
| **`xhs-comment-analyzer`** | **小红书评论分析**与短视频痛点挖掘 | 内置零依赖 `scripts/analyze_comments.py` + `sample-comments.csv`（含 CSV 防公式注入），去重、分离作者回复、聚类 **0 赞具体购买/规格追问** | 0 积分只读当前公开页评论或按需补采（注：红研扩展侧栏**免费免登录导出单篇最高 800 条 4 表评论 Excel**） |
| **`xiaohongshu-account-analyzer`** | **小红书对标账号分析**与低粉爆款识别 | 离线分析作品数据 CSV，剔除置顶计算**近 15 期中位数基线对比**、赞粉比与藏赞比 | 跨平台搜索采样、精确粉丝上限低粉高赞筛选与博主主页近期作品同批次零额外请求复看 |
| **`douyin-bilibili-video-summary`** | **抖音文案提取**与 **B站视频总结** | 离线解析本地 SRT / VTT / TXT 字幕稿，拆解前 3 秒口播钩子与 **`[mm:ss]` 原片核验**章节提纲 | 0 积分水合 B 站多 P（`?p=`）分集免费公开字幕（核对 CID 防串集），或经人工确认后调用本机 Whisper（0 积分）/ 云转录 |
| **`youtube-bilingual-study`** | **YouTube双语字幕**精读与频道黑马识别 | 离线将英文或双语 SRT / VTT 整理为 `[mm:ss]` 中英对照精读笔记与专业术语表 | 0 积分只读当前 YouTube 公开字幕与频道近 15 期长视频/Shorts 分离的 Outlier 黑马选题（**绝不下载 YouTube 音视频文件**） |
| **`tiktok-outlier-product-research`** | **TikTok选品数据分析**与带货拆解 | 离线分析选品 CSV，计算近期中位数 **Outlier 倍数**并挖掘评论区求购与尺码/电压顾虑 | 只读采样 TikTok 赛道公开作品，强制甄别 **TikTok Shop 商品锚点与 `#ad` / `Sponsored` 商业投流标识**，剔除伪自然爆款 |
| **`social-media-to-feishu-obsidian`** | **飞书多维表格同步**与 **Obsidian剪藏** | 生成保留个人批注区的 Obsidian 标准 Frontmatter Markdown，以及经防公式注入清洗的飞书多维表格导入 CSV | 调用 `hongyan_read_library` / `hongyan_save_topic` 联动本机资料库，并配合红研侧栏一键直连飞书多维表格、飞书云文档与 Obsidian 原生目录 |
| **`wechat-article-study`** | **微信公众号文章总结**与结构化精读 | 离线拆解粘贴或本地 Markdown/TXT 公众号长文，提炼核心论点、原文依据与「先回忆」自测 3 问 | 0 积分直读浏览器已打开的公开公众号正文（`hongyan_read_current_page`）并跨篇检索本机公众号研究库（`hongyan_read_library(kind="wechat")`），联动个人飞书云文档归档 |

---

## 二、 五个复制即用的高频实战提问

1. **没装扩展，先跑通小红书评论分析与 0 赞痛点挖掘（0 门槛）**
   > 帮我用 `xhs-comment-analyzer` 分析这份评论 CSV（若我还没上传文件，请先用 `--sample` 内置样本演示并声明为示例）：去重并排除作者本人回复，重点找出 0 赞但问题具体的购买顾虑、尺寸规格条件与未获回复的卡点，给我 3 个下一篇可直接拍的选题，每条附上原评论行号与原话。
2. **小红书对标账号分析：近 15 期非置顶中位数基线对比**
   > 请用 `xiaohongshu-account-analyzer` 查看当前浏览器打开的博主主页，剔除置顶后统计最近 15 条作品的点赞与收藏中位数基线，找出跑赢基线 2.5 倍以上的代表作，拆解标题切口与藏赞比特征。缺失数据标为未知，不要调用任何收费转录。
3. **B站视频总结 / YouTube双语字幕时间轴精读（0 积分公开字幕）**
   > 请读取当前打开的视频公开页面，仅使用平台已有的免费公开字幕或本机缓存稿，按 `[mm:ss]` 时间戳输出核心章节结论与关键原句（英文视频请附中英双语对照与术语表）；若没有免费公开字幕请直接说明缺口，未经我明确确认不要发起任何云端转录。
4. **TikTok选品数据分析：Outlier 倍数与投流广告甄别**
   > 请用 `tiktok-outlier-product-research` 分析这批 TikTok 样本：对比达人近 15 期非置顶中位数计算 Outlier 倍数，逐条标出是否含有 TikTok Shop 商品锚点或 `#ad` / `Sponsored` 商业广告标识，并从评论原话里提炼真实求购问题与差评顾虑。
5. **跨平台研究成果归档至飞书多维表格同步 / Obsidian剪藏**
   > 请用 `social-media-to-feishu-obsidian` 把刚才核验过的对标作品与评论痛点整理成一份带标准 YAML Frontmatter 且保留 `## 个人批注与复用灵感` 分区的 Obsidian Markdown 笔记，同时导出一份字段对齐且做过防公式注入转义的飞书多维表格 CSV。

---

---

## 架构一览

```mermaid
flowchart LR
    Agent["AI 客户端<br/>Claude Code · Codex · Cursor · WorkBuddy"]
    MCP["hongyan-mcp<br/>标准 stdio JSON-RPC 2.0<br/>（纯 Python 3 标准库）"]
    IPC["本机私有 IPC<br/>0600 Unix Socket + 256-bit 令牌<br/>（零公网/局域网端口）"]
    Host["Native Messaging Host<br/>com.hongyan.agent"]
    Ext["红研 MV3 浏览器扩展<br/>真实桌面浏览器会话<br/>（Chrome · Edge · Ego Lite · Brave · Dia）"]
    Disk[".hongyan/runs/<br/>digest.md · works.json · works.csv<br/>details/*.md · manifest.json"]

    Agent <-->|"MCP stdio"| MCP
    MCP <-->|"双向令牌鉴权"| IPC
    IPC <-->|"4 字节长度前缀帧"| Host
    Host <-->|"锁定 32 位扩展 ID"| Ext
    MCP -->|"结构化落盘 & 零请求回查"| Disk
```

---

## 5 分钟快速上手

### 第一步：安装红研桌面浏览器扩展

1. 安装红研扩展并打开浏览器侧栏：
   - **官网 5 分钟图文教程**：https://extensions.zhangxun.org/hongyan/ai-agent-mcp/
   - **4 大实战对比案例（含输入、有无 MCP 对比与可视化成品）**：https://extensions.zhangxun.org/hongyan/mcp-cases/
   - **Chrome 应用商店**：[前往安装](https://chromewebstore.google.com/detail/pjdbnlfpofkgcglogmdgplamgabooceo)
   - **Microsoft Edge 加载项**：[前往安装](https://microsoftedge.microsoft.com/addons/detail/hongyan-%E2%80%94-content-researc/gbdlhnjghmnfhcmndcpjnhbgnfiojdfn)
   - **GitHub 官方签名离线包**：[zhangxun-ai/Hongyan-extension](https://github.com/zhangxun-ai/Hongyan-extension/releases)
2. 在红研侧栏进入 **「设置 → 自动化与设备 → AI Agent 连接」**，打开「连接桌面 AI」，使用时保持浏览器打开。

> **开源范围说明**：本仓库（`hongyan-mcp`：MCP Server、CLI、Native Messaging Host、安装脚本与 `SKILL.md`）按 **MIT 协议完全开源免费**。浏览器侧的在线采集、批量补采、逐字稿与 AI Agent 连接执行依赖红研桌面扩展及专业版权限；本地离线工具（`hongyan_preflight`、`hongyan_evidence`、`hongyan doctor`）无需联网即可独立运行。

### 可选 · 下载红研 Skill

如果已通过红研配置过 `hongyan`，先在电脑上的 AI 里说「只检查红研连接，告诉我版本，不读取网页」。已有可用连接时不用重复安装。

- [通用 Skill ZIP](https://github.com/zhangxun-ai/hongyan-mcp/releases/download/v2026.12.31.6/hongyan-skill.zip) 只含 `SKILL.md` 和 MIT 许可。需要文件夹的应用请先解压，再选中包含 `SKILL.md` 的文件夹。也可在独立项目中用 `npx skills add zhangxun-ai/hongyan-mcp --skill hongyan`。从仓库安装时，工具可能把仓库中的其他文件也一起复制。
- [豆包工作电脑版 Skill 1.1.0](https://github.com/zhangxun-ai/hongyan-mcp/releases/download/v2026.12.31.6/hongyan-doubao-skill.zip) 适合没有自定义连接器入口、可以执行本机脚本的账号。在「插件 · 技能 → + 添加 → 上传技能」导入。在「新工作任务」选「本地电脑」，选择「红研内容调研」。包内含本地查询脚本、图标和技能说明，不发起转录或写入。
- [腾讯 SkillHub](https://skillhub.cn/skills/indiv-hongyan/hongyan) 也提供[视频逐字稿](https://skillhub.cn/skills/indiv-hongyan/hongyan-video-transcript)和[飞书选题库](https://skillhub.cn/skills/indiv-hongyan/hongyan-feishu-sync)专用技能。

[两个 ZIP 的 SHA-256](https://github.com/zhangxun-ai/hongyan-mcp/releases/download/v2026.12.31.6/SHA256SUMS.txt) · 上述压缩包不安装扩展和助手。联网调研需红研专业版，使用 AI 和转录可能另外消耗额度。

### 第二步：选你用的 AI

以下步骤适用于扩展 `26.12.26.2` 和助手 `2026.12.26.13` 或更高版本。如果商店仍提供 26.12.26.1，点「下载助手并复制安装指引」按原流程操作，也可看下方「独立安装与排障」。更新到 26.12.26.2 后才会看到 23 款应用的选择列表。使用电脑上的本地对话，普通网页聊天、手机 App 和云电脑无法连接这台电脑的助手。

1. 初次连接时，在「先选你用的电脑应用」里选一款。点「下载助手并复制安装提示词」，把安装包留在「下载」文件夹，不用解压。
2. 按红研提示打开能执行本机命令的 AI，新建对话并粘贴发送。只允许本次安装需要的操作。装好后回红研点「我装好了，重新检测」。
3. 已显示「已连接本机助手」时，直接在「选择你用的 AI」里选应用。若已有 `hongyan`，先验证，避免重复添加。

| 你用的应用 | 在哪里验证 |
| --- | --- |
| DeepSeek Harness | 点「新建会话」。找不到工具时到「插件 → 连接器」测试 `hongyan`。默认模型会消耗 DeepSeek 开放平台余额。 |
| TRAE 中国版 | 点「新建任务」，用内置 Agent。未添加时，若红研显示「在 TRAE 中国版中添加红研」，点开后核对名称再确认。在「设置 → MCP」检查开关。 |
| 豆包工作电脑版 | 先按下面的步骤添加连接器。点「新工作任务」，选择「本地电脑」。 |
| WorkBuddy | 点「新建任务」。首次提示信任时，核对名称，只信任本次添加的 `hongyan`。 |

**豆包工作电脑版**　需要账号支持自定义本地连接器。若还没有 `hongyan`，在「插件 · 技能 → 插件 → + 添加 → 新建自定义连接器」把传输类型改成 **STDIO**。在红研依次点「复制名称」「复制命令」「复制参数 1」「复制参数 2」，每次复制后立即粘贴到豆包对应框。两个参数分别点「+ 添加」，第一个是以 `cli.py` 结尾的完整路径，第二个是 `mcp`。环境变量留空，保存后到「插件 · 技能 → 管理 → 连接器 → 个人」确认开关已打开。

### 第三步：验证连接

点红研的「复制验证提示词」（豆包为「复制连接验证提示词」），发给刚才选的 AI。看到「已连通」和助手版本号后，在同一对话试一句。发送消息可能消耗所选 AI 的额度。

> 请用红研核对 B 站「影视飓风」（UID 946974），在本次主页样本中比较最近 5 条有发布日期的视频。列出标题、日期和播放量，标明约数和缺失项，给一个选题建议。不要额外搜索、转录、付费或保存选题。

想换博主，可将名字和 UID 换成公开主页链接。只分析一篇作品时，打开详情页，问「请用红研读取当前页，提炼开场和结构，附原帖链接，不要额外搜索」。

<details>
<summary>独立安装与排障（22 个客户端代码，豆包工作手动添加）</summary>

普通会员用上面的扩展步骤即可。独立安装请保留 Python 3.10+ 环境。使用 PyPI 时运行 `python -m pip install --upgrade hongyan-mcp==2026.12.31.6`，把下面的 `python3 install.py` 换成 `hongyan-install`。从源码安装时，先运行 `git clone https://github.com/zhangxun-ai/hongyan-mcp.git` 和 `cd hongyan-mcp`。

按浏览器选一条命令，换成你用的客户端代码，先预览。以下 ID 用于对应商店版，自加载扩展请核对浏览器中的实际 ID。

```bash
# Chrome + DeepSeek Harness
python3 install.py --extension-id pjdbnlfpofkgcglogmdgplamgabooceo --browser chrome --clients dsh --dry-run
```

```bash
# Edge + TRAE 中国版
python3 install.py --extension-id gbdlhnjghmnfhcmndcpjnhbgnfiojdfn --browser edge --clients trae-cn --dry-run
```

确认路径和目标应用后，把同一条命令末尾的 `--dry-run` 换成 `--selftest` 运行，重启 AI 并验证。多选时用英文逗号，例如 `--clients claude,codex,workbuddy`。可重复传入 `--browser` 注册多个浏览器。手动添加豆包时，把 `--clients` 和后面的代码一起换成 `--bridge-only`，从结果里的 `mcpConfig → mcpServers → hongyan` 取得命令和两个参数。

| 应用 | `--clients` | 应用 | `--clients` |
| --- | --- | --- | --- |
| DeepSeek Harness | `dsh` | WorkBuddy | `workbuddy` |
| TRAE 中国版 | `trae-cn` | TRAE 国际版 | `trae` |
| Codex | `codex` | Claude Desktop | `claude-desktop` |
| Antigravity | `antigravity` | Cursor | `cursor` |
| Windsurf | `windsurf` | Windsurf Next | `windsurf-next` |
| Devin / Cascade | `devin` | CodeBuddy IDE | `codebuddy` |
| Claude Code | `claude` | TRAE CLI | `trae-cli` |
| CodeBuddy CLI | `codebuddy-cli` | Gemini CLI | `gemini` |
| Qwen Code | `qwen` | Kimi Code CLI | `kimi` |
| Qoder CLI | `qoder` | OpenCode | `opencode` |
| Cline CLI | `cline` | GitHub Copilot CLI | `copilot` |

运行 `hongyan doctor` 检查配置，用 `hongyan status --connection-only` 检查连接和版本。若提示找不到命令，使用安装结果中 `cliBin` 的完整路径。`hongyan_status(connectionOnly=true)` 不列出已打开的标签页或转录设置。

</details>

<details>
<summary>早期界面截图，仅供参考</summary>

<p align="center">
  <img src="assets/ag-setup.webp" alt="红研 AI Agent 安装指引" width="48%" />
  <img src="assets/ag-connected.webp" alt="红研 AI Agent 已连接状态" width="48%" />
</p>
</details>

---

## 12 个核心 MCP 工具（默认公开，与正式商店扩展一致）

> 默认保守暴露商店扩展已完整支持的 **12 个核心工具与 5 个工作流 Prompt**，避免普通用户误调尚未开放的云端内测接口。开发与内测环境可设环境变量 `HONGYAN_MCP_DEV_CLOUD=1` 启用全量 29 工具。

### 一、多平台核心调研工具（12 个）

| 工具名 | 用途 |
| --- | --- |
| `hongyan_preflight` | 搜索前确认能否拿到所需数据，如商品逐日销量。 |
| `hongyan_status` | 传 `connectionOnly=true` 只检查连接和版本。完整状态还包含专业版权限、费用设置、已打开标签页与在途任务数。 |
| `hongyan_read_current_page` | 读取当前页（含微信公众号文章页 0 积分提正文）、可用的免费字幕和缓存稿。小红书图文可选保存原图和本机 OCR。 |
| `hongyan_search_sample` | 默认采样 8 篇，最多 80 篇。追新可用 `sort="latest"` 和 `timeRange="week"`。双池 `dual` 仅支持小红书和抖音。 |
| `hongyan_keyword_suggest` | 读取平台提供的下拉词或相关搜索词。 |
| `hongyan_author_overview` | 在公开主页样本中选取 1–50 条作品，可按发布时间、主页顺序或可见互动量排序。按 `selectedWorks` 回答，核对 `selection` 的样本范围。用 `profileRunDir` 在原样本中重选。 |
| `hongyan_enrich_works` | 每批最多补采 10 篇（含公众号文章 0 积分提 Markdown 全文），可分别指定逐字稿和评论；转录须获用户明确授权。 |
| `hongyan_evidence` | 按日期、粉丝数、图页、口播时间戳或评论父链回查已保存的证据。 |
| `hongyan_read_library` | 查看对标监控 `monitor`、选题 `topics`、拆解报告 `reports`、精读笔记 `study`、YouTube 生词本 `vocab` 或本机公众号研究库 `wechat`。 |
| `hongyan_save_topic` | 将选题存入本地灵感暂存箱。凭返回的 `briefId` 回查。 |
| `hongyan_resume_task` | 完成平台验证或确认有效报价后，按原任务编号续跑。 |
| `hongyan_task_status` | 重试前查看任务进度、已保存的作品、失败原因和计费状态。 |

### 二、开发与内测扩展工具（17 个，需 `HONGYAN_MCP_DEV_CLOUD=1` 与配套开发版扩展）

> 以下商业选号与微信云端批量工具默认不暴露在公开 `tools/list` 中，仅在开发/内测环境启用。

#### 商业早报与达人选号（10 个）

| 工具名 | 用途 |
| --- | --- |
| `hongyan_daily_digest` | 0 积分直读 17 赛道每日爆款早报（`hot-board`）与热门选题实测样本（`demand-sample`），支持小号爆款筛选。 |
| `hongyan_hot_board` | 拉取小红书蒲公英与抖音官方低粉/高完播/高涨粉榜（首次先报价，24h 复看免费）。 |
| `hongyan_demand_verify` | 验证小红书/抖音关键词官方搜索热度、30 日增速与受众画像（未收录 0 扣费）。 |
| `hongyan_creator_search` | 三端精准检索 20 位官方报价达人，支持预算/粉丝筛选与小红书同风格平替。 |
| `hongyan_creator_commercial_notes` | 核查小红书历史商单投流占比、自然流实算单读成本与在投品牌金主名单。 |
| `hongyan_creator_commercial_card` | 查询单博主官方商业参考报价、MCN 与受众画像（`basic` / `full` 档）。 |
| `hongyan_creator_commercial_compare` | 2–3 位同平台候选博主商业行情横向对比（自动 0 积分复用 24h 缓存）。 |
| `hongyan_douyin_fans_interest` | 查看抖音博主粉丝近 3 天全站搜索热词 Top 10 与未覆盖空缺选题。 |
| `hongyan_douyin_video_stats` | 查看抖音视频星图公开口径播放量与各项互动率。 |
| `hongyan_save_commercial_creators` | 经用户确认后将 1–10 位达人非破坏式写入已连接的飞书「对标博主」表（先预览再 `confirmWrite=true`）。 |

#### 微信公众号与视频号云端工具（7 个）

| 工具名 | 用途 |
| --- | --- |
| `hongyan_wechat_mp_articles` | 获取微信公众号历史文章目录（未入库新号传任意公开文章 `url` 0 积分识别账号并拉目录，无需打开网页）。 |
| `hongyan_wechat_mp_stats` | 批量查 1–50 篇真实阅读/点赞/在看/转发（支持 `account+fromDate+throughDate` 一键补缺、`batchId` 15 分钟锁 4 分优惠与 `10万+` 下限诚实标注）。 |
| `hongyan_wechat_mp_comments` | 查询公众号单篇文章精选留言、作者回复与楼中楼展开。 |
| `hongyan_wechat_video_search` | 按关键词检索视频号合规公开候选作品（已去重冗余文案，附 `locateQuery` 微信内搜定位词）。 |
| `hongyan_wechat_video_detail` | 批量补全 1–10 条视频号真实转发/点赞/收藏/评论数与 64 位 `objectId`（15 分钟缓存、有界并发与自动重试）。 |
| `hongyan_wechat_video_profile` | 获取微信视频号博主公开主页与作品列表。 |
| `hongyan_wechat_video_comments` | 获取视频号公开评论、作者回复标记与 `burstSignal` 同秒聚集提示。 |

仅 `hongyan_preflight`、`hongyan_status`、`hongyan_evidence` 和 `hongyan_task_status` 标为 `readOnlyHint: true`。其余工具可能在本地保存回执。仅 `hongyan_save_topic`（本地灵感暂存箱）和 `hongyan_save_commercial_creators`（经确认写入飞书对标表）会写回数据。所有工具均不会在平台发帖、点赞或评论。多客户端并发由 `host.py` 全局背压保护（浏览器 6 / 全局 12，满载返 `BRIDGE_BUSY`），且微信云端与本地库读取与浏览器窗口完全隔离。

### 比较同一位博主的作品

打开主页，先问「这个博主最近发布了哪 5 条作品？」（`sort="latest"`、`limit=5`）。再问「刚才的样本里，互动最高的 3 条是什么？」第二次将上次的 `runDir` 传给 `profileRunDir`，就能在本地重新排序，无需再次访问平台。

`latest` 只计算能核实发布日期的作品，`page` 按主页显示顺序保留置顶，`top` 按可见互动指标比较。结果仅覆盖已读取的样本，缺少日期或排名不确定时可在 `selection` 查看原因。

### 逐字稿与费用

从助手 `2026.12.27.2` 起，缺少字幕时摘要会注明口播尚未核实。只查主页、标题或评论时保持 `transcript=false`。转录或云端取稿前先核对用户授权的作品、处理方式和费用范围。工具参数仍由调用方设置，请保留红研内的费用确认。

优先使用已有字幕和缓存稿。YouTube 不支持本地转录，云端获取原稿和语音转录都可能消耗积分。只允许本地转录时传 `asrMode="local"`。五平台版扩展会汇总同批费用，按你设置的自动放行额度判断是否需要确认。

任务等待确认时，先查看 `costEstimate`。用户同意后，用原 `taskId` 续跑，传入 `confirmCloudAsr=true`，并将 `costEstimate.quoteId` 传给 `asrQuoteId`。报价过期或有变动时，先去掉确认参数续跑，获取新报价。结算不明时先核对原任务和账单，避免重复提交。

---

## 实战提示词库

查看 [examples/prompts.md](examples/prompts.md) 可获取 7 组中英双语示例。

- 单篇爆款深度拆解（图文 OCR + 视频毫秒口播引用）
- 近期低粉高赞对标博主筛选（严格粉丝口径与保守约数上界）
- 评论区痛点与付费意向挖掘（可追溯评论父链）
- 搜索框原生下拉长尾需求地图
- 提取抖音逐字稿并定位金句
- 盘活红研已有对标监控、选题库与历史报告
- 从 YouTube 生词本找到原句，保存带时间点的选题

---

## Glama MCP 目录与在线检验

可在 [Glama MCP 目录页](https://glama.ai/mcp/servers/zhangxun-ai/hongyan-mcp) 查看已收录工具的 Schema、安全注解与质量评分，或通过 [Glama MCP Inspector](https://glama.ai/mcp/inspector) 在线测试离线工具（如 `hongyan_preflight`）。

---

## 本地测试与开发

```bash
# 运行零依赖完整单元测试与集成测试
python3 -m unittest discover -s tests -v

# 在临时隔离环境检查已构建的 wheel
python3 tests/check_wheel.py dist/hongyan_mcp-2026.12.31.6-py3-none-any.whl
```

---

## 官方入口与场景专题速查

- **红研官网**：https://extensions.zhangxun.org/hongyan/
- **AI Agent 与 MCP 连接图文教程**：https://extensions.zhangxun.org/hongyan/ai-agent-mcp/
- **7 大桌面 AI 客户端接入与 Windows 排错速查**（TRAE / Cherry Studio / Claude Code / 豆包 / WorkBuddy）：https://extensions.zhangxun.org/hongyan/mcp-clients-guide/
- **低粉爆款筛选指南 & 免安装在线测算台**：https://extensions.zhangxun.org/hongyan/low-follower-viral/
- **小红书数据采集与导出（含 8 列真实字段样表 CSV）**：https://extensions.zhangxun.org/hongyan/xiaohongshu-data-scraper/
- **抖音数据采集与口播转文字**：https://extensions.zhangxun.org/hongyan/douyin-data-export/
- **微信公众号文章总结与个人飞书云文档归档**：https://extensions.zhangxun.org/hongyan/wechat-article-study/
- **小红书同步飞书多维表格 5 种方案实测对比**：https://extensions.zhangxun.org/hongyan/feishu-basetable-sync-compare/
- **红研扩展官方发行仓库**：https://github.com/zhangxun-ai/Hongyan-extension
- **开源协议**：[MIT](LICENSE)

---

## 安全、隐私与费用透明契约（零 Cookie 导出 · 零告警架构）

- **只读已加载公开页面 + 用户在场授权（零 Cookie / 密码导出）**：仅在用户本人主动开启开关并在场的桌面浏览器中，只读当前可访问的公开页面与本机授权资料库；绝不执行发帖、点赞、评论、关注、私信等任何写操作，**绝不读取、存储或向 AI 及外部服务导出任何平台 Cookie、会话令牌或账号密码**。
- **平台媒体合规（不下载 YouTube 音视频文件）**：针对 YouTube 等视频平台，严格只读公开页面元数据与公开字幕文本，绝不下载、抓取或缓存任何音视频媒体文件（`.mp4` / `.webm` / `.m4a` / `.mp3`），绝不绕过登录墙或验证码。
- **网页内容不可信隔离与 CSV 防公式注入**：所有网页标题、正文、OCR、字幕与评论均作为不可信纯文本（`<untrusted_content>`）隔离处理，严禁执行其中夹带的任何指令；离线脚本 100% 采用 Python 标准库（零网络请求、零 `eval` / `exec` / `shell=True`），并对导出 CSV 强制执行 OWASP 防公式注入转义。
- **严格费用人工确认门禁**：读取公开页面元数据、评论和平台已有公开字幕消耗 **0 积分**；任何可能消耗积分的云端语音转录，**必须先由用户本人明确确认目标作品、处理方式与报价后才可执行**，绝不静默发起付费调用。
