<div align="center">

# 红研 MCP (`hongyan-mcp`)

**零第三方依赖的小红书、抖音 & 哔哩哔哩（B 站）本地 stdio MCP Server —— 基于你的真实桌面浏览器会话，安全接入 Claude Code、Codex、Cursor 与 WorkBuddy。**

[![CI](https://github.com/zhangxun-ai/hongyan-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/zhangxun-ai/hongyan-mcp/actions/workflows/ci.yml)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Zero Dependencies](https://img.shields.io/badge/零第三方依赖-Python_标准库-2ea44f)](pyproject.toml)
[![MCP](https://img.shields.io/badge/MCP-2025--11--25-6f42c1)](https://modelcontextprotocol.io/)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

[English](README.md) | **简体中文** | [4 大实战对比案例](https://extensions.zhangxun.org/hongyan/mcp-cases/) | [实战提示词库](examples/prompts.md) | [安全架构](SECURITY.md) | [5 分钟图文教程](https://extensions.zhangxun.org/hongyan/ai-agent-mcp/)

</div>

---

## 为什么选择红研 MCP？

传统小红书 / 抖音 / B 站采集脚本往往要求提取明文 Cookie、折腾 Docker + Playwright 无头浏览器，或者依赖脆弱的私有签名逆向：不仅环境配置复杂、接口隔三差五失效，还极易触发风控验证，且会把大量脏 JSON 直接灌爆 Agent 上下文。

**`hongyan-mcp`** 选择了一条更安全、专为 Coding Agent 与深度调研设计的工程路径：通过 Chrome Native Messaging（`com.hongyan.agent`）与本机私有通道，直接连接你正在使用的桌面浏览器中的 **[红研（Hongyan）浏览器扩展](https://extensions.zhangxun.org/hongyan/)**。

| 对比维度 | 传统 Cookie / 无头爬虫方案 | **红研 MCP (`hongyan-mcp`)** |
| --- | --- | --- |
| **账号与风控边界** | 提取明文 Cookie、无头指纹明显，容易滑块/封号 | 复用真实桌面浏览器登录态；内置平台级单队列串行锁、冷却间隔、遇验证即停与断点续跑 |
| **本地通信安全** | 常监听本地或局域网 HTTP / WebSocket 端口 | **零公网/局域网端口**：macOS/Linux 使用 `0600` 权限 Unix Domain Socket + 256-bit 随机令牌 |
| **安装与运行依赖** | 需要 Node / Docker / Playwright 与大量第三方包 | **零第三方依赖**：纯 Python 3.10+ 标准库实现，秒级安装、跨平台运行 |
| **上下文信噪比** | 原始 JSON/HTML 塞满上下文，Token 消耗极高 | 自动落盘至 `.hongyan/runs/`，整批编译为单文件高信噪比 **`digest.md`** + 顶部 **`gaps`** 信息缺口清单 |
| **防幻觉与数据口径** | 把约数（`2.2万`）、下限（`10万+`）、未知（`0`）混算 | 严格区分 `exact` / `approximate` / `lowerBound` / `unknown`；前置零请求 **`hongyan_preflight`** 拦截无法核验的目标 |
| **图文与视频口播** | 多数仅抓标题与简介 | 支持视频逐字稿（本地 Whisper 或预算门禁云转录）、小红书原图证据保存与本机 Apple Vision OCR |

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
2. 进入 **「红研设置 → AI Agent 连接」**，开启连接开关并复制页面显示的 **32 位扩展 ID**。

> **开源范围说明**：本仓库（`hongyan-mcp`：MCP Server、CLI、Native Messaging Host、安装脚本与 `SKILL.md`）按 **MIT 协议完全开源免费**。浏览器侧的在线采集、批量补采、逐字稿与 AI Agent 连接执行依赖红研桌面扩展及专业版权限；本地离线工具（`hongyan_preflight`、`hongyan_evidence`、`hongyan doctor`）无需联网即可独立运行。

### 第二步：一键安装本地桥接与注册客户端

```bash
git clone https://github.com/zhangxun-ai/hongyan-mcp.git
cd hongyan-mcp

# 先预览安装计划（不写入任何文件）
python3 install.py \
  --extension-id 你的32位扩展ID \
  --browser chrome \
  --clients claude,codex,workbuddy \
  --with-mcp \
  --dry-run

# 正式安装 Native Messaging、CLI（~/.local/bin/hongyan）、SKILL.md 与 MCP 配置并自检
python3 install.py \
  --extension-id 你的32位扩展ID \
  --browser chrome \
  --clients claude,codex,workbuddy \
  --with-mcp \
  --selftest
```

支持在一条命令里同时注册多个浏览器（如 `--browser ego --browser chrome --browser edge`）。

### 第三步：验证连接

```bash
hongyan doctor
```

在浏览器中打开任意一篇小红书笔记或抖音视频，对 Claude Code / Codex / Cursor 说：

> 「调用红研读取我当前打开的页面，提炼它的开头钩子与内容结构，并附上原帖链接，不要额外搜索。」

<p align="center">
  <img src="assets/ag-setup.webp" alt="红研 AI Agent 安装指引" width="48%" />
  <img src="assets/ag-connected.webp" alt="红研 AI Agent 已连接状态" width="48%" />
</p>

---

## 全部 11 个 MCP 工具

全部工具均通过严格 JSON Schema 校验，兼容 MCP `2024-11-05` 至 `2025-11-25`（现代客户端自动返回 `structuredContent` 与 `outputSchema`），并完整标注标准 MCP `annotations`。

| 工具名 | 执行范围 | 只读 | 核心用途 |
| --- | --- | :---: | --- |
| `hongyan_preflight` | 离线（0 请求） | ✅ | 复杂调研前置能力预检；遇到无法核验的目标（如商品逐日销量榜）直接返回 `unsupported`，杜绝 AI 编造数据 |
| `hongyan_status` | 本机 IPC | ✅ | 检查扩展连接、专业版状态、本地 Whisper / 云转录自动放行上限，以及当前已打开的小红书/抖音/B 站标签页 |
| `hongyan_read_current_page` | 当前标签页 | ✅ | 直读已打开的小红书/抖音/B 站列表、主页或详情页数据并落盘（可选保存原图与本机 OCR，保留 B 站分集 `?p=2`） |
| `hongyan_search_sample` | 后台标签页 | ✅ | 关键词小样本/双池采样（默认综合池 8 篇，最高 80 篇），保留指标精确度口径 |
| `hongyan_keyword_suggest` | 可见搜索页 | ✅ | 读取小红书/抖音/B 站搜索框原生下拉长尾联想词（可选 A–Z 展开） |
| `hongyan_author_overview` | 博主主页 | ✅ | 读取博主公开主页作品样本与红研确定性统计（点赞中位数、有效分母、10 万赞数与发布时间） |
| `hongyan_enrich_works` | 单批 ≤10 篇 | ❌* | 补采完整正文、评论（0–100 条）、视频逐字稿（本地 Whisper 或预算门禁云转录），自动编译 `digest.md` + `gaps` |
| `hongyan_evidence` | 离线（0 请求） | ✅ | 按日期区间、粉丝阈值（精确值或保守上界 `allowApproximateBounds`）、来源一致性、`rankBy`、图页、毫秒口播与评论父链精确回查本地落盘 |
| `hongyan_read_library` | 扩展本地库 | ✅ | 零平台请求读取红研已有对标监控命中（`monitor`）、收藏选题（`topics`）和历史拆解报告（`reports`） |
| `hongyan_resume_task` | 断点任务 | ❌* | 冷静期结束完成验证，或确认云转录报价（`asrQuoteId`）后，按 `taskId` 从断点续跑 |
| `hongyan_task_status` | 扩展本地库 | ✅ | 查询补采任务进度、已保存作品、逐项失败原因及计费状态，避免重复提交收费任务 |

*\* `hongyan_enrich_works` 与 `hongyan_resume_task` 标注 `readOnlyHint: false` 仅因涉及落盘产物写入或经用户确认后的云转录计费，绝不会对小红书/抖音/B 站账号执行发帖、评论、点赞等写操作。*

---

## 实战提示词库

查看 [examples/prompts.md](examples/prompts.md) 获取 6 组中英双语、复制即用的实战 Prompt：
- 单篇爆款深度拆解（图文 OCR + 视频毫秒口播引用）
- 近期低粉高赞对标博主筛选（严格粉丝口径与保守约数上界）
- 评论区痛点与付费意向挖掘（可追溯评论父链）
- 搜索框原生下拉长尾需求地图
- 盘活红研已有对标监控、选题库与历史报告

---

## Glama MCP 目录与在线检验

可在 [Glama MCP 目录页](https://glama.ai/mcp/servers/zhangxun-ai/hongyan-mcp) 查看全部 11 个工具的 Schema、安全注解与质量评分，或通过 [Glama MCP Inspector](https://glama.ai/mcp/inspector) 在线测试离线工具（如 `hongyan_preflight`）。

---

## 本地测试与开发

```bash
# 运行零依赖完整单元测试与集成测试
python3 -m unittest discover -s tests -v
```

---

## 官方入口

- **红研官网**：https://extensions.zhangxun.org/hongyan/
- **AI Agent 与 MCP 连接图文教程**：https://extensions.zhangxun.org/hongyan/ai-agent-mcp/
- **红研扩展官方发行仓库**：https://github.com/zhangxun-ai/Hongyan-extension
- **开源协议**：[MIT](LICENSE)
