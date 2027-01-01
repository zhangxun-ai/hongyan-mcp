<!-- mcp-name: io.github.zhangxun-ai/hongyan-mcp -->
<div align="center">

# Hongyan MCP (`hongyan-mcp`)

**Zero-dependency local stdio MCP server for Xiaohongshu (RedNote), Douyin, Bilibili, YouTube, TikTok, and WeChat Official Accounts & Channels research in your desktop browser.**

[![CI](https://github.com/zhangxun-ai/hongyan-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/zhangxun-ai/hongyan-mcp/actions/workflows/ci.yml)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Zero Dependencies](https://img.shields.io/badge/dependencies-zero-2ea44f)](pyproject.toml)
[![MCP](https://img.shields.io/badge/MCP-2025--11--25-6f42c1)](https://modelcontextprotocol.io/)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

[![Chrome Web Store](https://img.shields.io/badge/Chrome_Web_Store-Hongyan-4285F4?logo=googlechrome&logoColor=white)](https://chromewebstore.google.com/detail/pjdbnlfpofkgcglogmdgplamgabooceo)
[![Edge Add-ons](https://img.shields.io/badge/Edge_Add--ons-Hongyan-0078D7?logo=microsoftedge&logoColor=white)](https://microsoftedge.microsoft.com/addons/detail/hongyan-%E2%80%94-content-researc/gbdlhnjghmnfhcmndcpjnhbgnfiojdfn)
[![Official Guide](https://img.shields.io/badge/Docs-5--Min_Setup_Guide-E11D48)](https://extensions.zhangxun.org/hongyan/ai-agent-mcp/)
[![Case Playbook](https://img.shields.io/badge/Showcase-4_Before%2FAfter_Cases-10B981)](https://extensions.zhangxun.org/hongyan/mcp-cases/)

**English** | [简体中文](README.md) | [Multi-Client & Windows Setup](https://extensions.zhangxun.org/hongyan/mcp-clients-guide/) | [Before vs. After Cases](https://extensions.zhangxun.org/hongyan/mcp-cases/) | [Prompt Cookbook](examples/prompts.md) | [Security Policy](SECURITY.md)

</div>

---

## Find comparable creators on Xiaohongshu

[小红书对标账号怎么找？博主分析、评论选题和视频文案提取](examples/xiaohongshu.md)

Start with eight posts in a niche. Check up to three creator profiles for missing follower counts. Pick one post and use reader questions to plan a follow-up. The [Chinese walkthrough](examples/xiaohongshu.md) includes copyable prompts that skip paid transcription. Live access requires the Hongyan Pro extension and local helper.

## What you can do

Choose from 23 apps in Hongyan, including DeepSeek Harness, TRAE China, Doubao Work desktop, WorkBuddy and Codex. Connect your AI client to the [Hongyan browser extension](https://extensions.zhangxun.org/hongyan/) with Python 3.10+ and Native Messaging. The extension uses your browser session without exporting cookies.

- Compare how creators introduce the same topic across seven platforms, including zero-credit 17-niche daily viral digests, commercial creator quotes/ad-boost verification, and cloud-based WeChat Official Account & Channels research (no browser tab required for WeChat cold-start).
- Check claims against saved evidence in `.hongyan/runs/`. Keep Bilibili part numbers (`?p=2`), YouTube video IDs (`watch?v=`), original TikTok `@creator/video/…` paths, and honest `lowerBound` precision on `10万+` WeChat reads.
- Turn a study note or a YouTube vocabulary example into a new idea. Ask Hongyan to save it locally and retrieve it with `hongyan_read_library(kind="topics", id="<briefId>")`.

**Compatibility** · Older store extensions continue to support the core multi-platform tools. Commercial insights, creator sourcing, and WeChat Official Account/Channels tools require the matching Hongyan extension release. Update both the extension and the bridge, then restart your MCP client. Grant YouTube and TikTok access in the Hongyan sidebar on first use.

---

## Architecture

```mermaid
flowchart LR
    Agent["AI Client<br/>Claude Code · Codex · Cursor · WorkBuddy"]
    MCP["hongyan-mcp<br/>stdio JSON-RPC 2.0<br/>(Pure Python 3 stdlib)"]
    IPC["Private Local IPC<br/>0600 Unix Socket + 256-bit Token<br/>(Zero Public/LAN Ports)"]
    Host["Native Messaging Host<br/>com.hongyan.agent"]
    Ext["Hongyan MV3 Extension<br/>Real Desktop Browser Session<br/>(Chrome · Edge · Ego Lite · Brave · Dia)"]
    Disk[".hongyan/runs/<br/>digest.md · works.json · works.csv<br/>details/*.md · manifest.json"]

    Agent <-->|"MCP stdio"| MCP
    MCP <-->|"Authenticated IPC"| IPC
    IPC <-->|"4-byte Length-Prefixed Frames"| Host
    Host <-->|"Origin-Locked Extension ID"| Ext
    MCP -->|"Persist & Local Evidence Query"| Disk
```

---

## Quick Start (5-Minute Setup)

### 1. Install the Hongyan Browser Extension

Install Hongyan from one of the sources below. In the sidebar, go to **设置 → 自动化与设备 → AI Agent 连接**. Turn on **连接桌面 AI** and keep the browser open.

- **Official Website & Illustrated Setup Guide**: https://extensions.zhangxun.org/hongyan/ai-agent-mcp/
- **4 Real-World Before/After Visual Cases**: https://extensions.zhangxun.org/hongyan/mcp-cases/
- **Chrome Web Store**: [Install Hongyan for Chrome](https://chromewebstore.google.com/detail/pjdbnlfpofkgcglogmdgplamgabooceo)
- **Microsoft Edge Add-ons**: [Install Hongyan for Edge](https://microsoftedge.microsoft.com/addons/detail/hongyan-%E2%80%94-content-researc/gbdlhnjghmnfhcmndcpjnhbgnfiojdfn)
- **Offline Signed CRX Releases**: [zhangxun-ai/Hongyan-extension](https://github.com/zhangxun-ai/Hongyan-extension/releases)

> **Note on Licensing & Scope**: This repository (`hongyan-mcp`: MCP server, CLI, Native Messaging host, installer, and `SKILL.md`) is **100% open source under the MIT License**. Live browser-side research actions (batch sampling, enrichment, transcripts, and AI Agent bridge execution) require an active Hongyan Pro account inside the browser extension. Local zero-request tools (`hongyan_preflight`, `hongyan_evidence`, `hongyan doctor`) run completely offline.

Since `2026.12.27.2`, missing subtitles are reported as a gap in the evidence. For titles or comments only, keep `transcript=false`. The agent instructions require permission for the selected works, processing method and cost before requesting transcription or cloud retrieval. Client calls can still set these parameters. Check your extension’s billing preferences.

### Optional Agent Skill downloads


### Install the `7+1` Agent Skills Matrix (`skills.sh` / Claude Code / Codex / Cursor / TRAE / WorkBuddy)

```bash
# Install the root hongyan umbrella skill + all 7 focused workflow skills (includes offline zero-dependency comment CSV analyzer & WeChat article study)
npx skills add zhangxun-ai/hongyan-mcp --full-depth

# Or install a single standalone skill (works offline without the browser extension!)
npx skills add zhangxun-ai/hongyan-mcp --full-depth --skill xhs-comment-analyzer
```

If your AI already has a working `hongyan` connection, ask it to check the helper version without reading any pages. You can keep that connection.

- [General Skill ZIP](https://github.com/zhangxun-ai/hongyan-mcp/releases/download/v2026.12.31.6/hongyan-skill.zip) includes only `SKILL.md` and the MIT license. Extract it if your client expects a folder. The command `npx skills add zhangxun-ai/hongyan-mcp --skill hongyan` also works in a project, though a repository install can copy additional source files.
- [Doubao Work desktop Skill 1.1.0](https://github.com/zhangxun-ai/hongyan-mcp/releases/download/v2026.12.31.6/hongyan-doubao-skill.zip) includes a local, read-only Python wrapper, an icon and instructions. Import it under 插件 · 技能 → + 添加 → 上传技能 and choose 本地电脑 for your task. The wrapper does not start transcription or write back to the library.
- [SkillHub](https://skillhub.cn/skills/indiv-hongyan/hongyan) also offers dedicated [transcript](https://skillhub.cn/skills/indiv-hongyan/hongyan-video-transcript) and [Feishu](https://skillhub.cn/skills/indiv-hongyan/hongyan-feishu-sync) workflows in Chinese.

[ZIP checksums](https://github.com/zhangxun-ai/hongyan-mcp/releases/download/v2026.12.31.6/SHA256SUMS.txt) · Both downloads require a separate local bridge and the Hongyan Pro extension for live research. AI and transcription charges may apply.

### 2. Choose your AI app

These steps match extension `26.12.26.2` and helper `2026.12.26.13` or later. If the store still serves 26.12.26.1, use its existing installation guide or the standalone setup below. The 23-app selector requires 26.12.26.2 or later. Use a local desktop session. A regular web chat, phone or cloud workspace cannot start the helper on this computer.

1. Under 先选你用的电脑应用, select your app and click 下载助手并复制安装提示词. Leave the ZIP in Downloads.
2. Follow the prompts in Hongyan. Paste the copied text into a new chat with an AI that can run local commands. Review the permissions before allowing installation. Return to Hongyan and click 我装好了，重新检测.
3. If the helper is already connected (已连接本机助手), go straight to 选择你用的 AI. Check any existing `hongyan` entry before adding another.

| App | Where to verify |
| --- | --- |
| DeepSeek Harness | Start a new session (新建会话). For missing tools, test `hongyan` under 插件 → 连接器. The default model uses your DeepSeek API balance. |
| TRAE China (TRAE 中国版) | Start a new task (新建任务) with a built-in agent. If Hongyan offers 在 TRAE 中国版中添加红研, check the name before confirming the import. Check the switch under 设置 → MCP. |
| Doubao Work desktop (豆包工作电脑版) | Add the connector below, then start a new work task (新工作任务) on this computer (本地电脑). |
| WorkBuddy | Start a new task (新建任务). If prompted for trust, approve only the `hongyan` entry you just added. |

**Doubao Work desktop** · Your account must allow custom local connectors. If `hongyan` is missing, open 插件 · 技能 → 插件 → + 添加 → 新建自定义连接器 and select **STDIO**. Copy the name, command and two arguments from Hongyan one field at a time. Add the full path ending in `cli.py` as one argument and `mcp` as the second. Leave environment variables empty. Save and check that `hongyan` is enabled under 插件 · 技能 → 管理 → 连接器 → 个人.

<details>
<summary>Standalone installation and 22 client codes</summary>

Skip this section if you used the extension to install the helper. Keep the Python 3.10+ environment available to the host. For PyPI, use `python -m pip install --upgrade hongyan-mcp==2026.12.31.6` and replace `python3 install.py` below with `hongyan-install`. For source installs, first run `git clone https://github.com/zhangxun-ai/hongyan-mcp.git` followed by `cd hongyan-mcp`.

Pick one command for your browser, substitute your client code and preview the plan. The IDs below match the respective stores. Check your actual extension ID for an unpacked build.

```bash
# Chrome + DeepSeek Harness
python3 install.py --extension-id pjdbnlfpofkgcglogmdgplamgabooceo --browser chrome --clients dsh --dry-run
```

```bash
# Edge + TRAE China
python3 install.py --extension-id gbdlhnjghmnfhcmndcpjnhbgnfiojdfn --browser edge --clients trae-cn --dry-run
```

After checking the paths and targets, replace `--dry-run` with `--selftest` and run the same command to install. Restart the client and verify. Use comma-separated codes for multiple targets, e.g. `--clients claude,codex,workbuddy`. You may repeat `--browser` for multiple browsers. For Doubao Work, replace `--clients` and its value with `--bridge-only`. Read the command and two arguments from `mcpConfig → mcpServers → hongyan`.

| Client | `--clients` | Client | `--clients` |
| --- | --- | --- | --- |
| DeepSeek Harness | `dsh` | WorkBuddy | `workbuddy` |
| TRAE China | `trae-cn` | TRAE Global | `trae` |
| Codex | `codex` | Claude Desktop | `claude-desktop` |
| Antigravity | `antigravity` | Cursor | `cursor` |
| Windsurf | `windsurf` | Windsurf Next | `windsurf-next` |
| Devin / Cascade | `devin` | CodeBuddy IDE | `codebuddy` |
| Claude Code | `claude` | TRAE CLI | `trae-cli` |
| CodeBuddy CLI | `codebuddy-cli` | Gemini CLI | `gemini` |
| Qwen Code | `qwen` | Kimi Code CLI | `kimi` |
| Qoder CLI | `qoder` | OpenCode | `opencode` |
| Cline CLI | `cline` | GitHub Copilot CLI | `copilot` |

</details>

### 3. Client MCP Configuration Examples

Optional after installing the local host. If your app already lists `hongyan`, skip to verification. For manual registration, substitute the actual path to your source checkout and keep your existing servers intact.

<details>
<summary><b>Claude Code (<code>~/.claude.json</code>)</b></summary>

```json
{
  "mcpServers": {
    "hongyan": {
      "command": "python3",
      "args": ["/path/to/hongyan-mcp/mcp_server.py"]
    }
  }
}
```
Verify with `claude mcp list`.
</details>

<details>
<summary><b>OpenAI Codex CLI (<code>~/.codex/config.toml</code>)</b></summary>

```toml
[mcp_servers.hongyan]
command = "python3"
args = ["/path/to/hongyan-mcp/mcp_server.py"]
```
</details>

<details>
<summary><b>Cursor / Windsurf / Antigravity / Claude Desktop</b></summary>

```json
{
  "mcpServers": {
    "hongyan": {
      "command": "python3",
      "args": ["/path/to/hongyan-mcp/mcp_server.py"]
    }
  }
}
```
</details>

<details>
<summary><b>WorkBuddy (<code>~/.workbuddy/mcp.json</code>)</b></summary>

```json
{
  "mcpServers": {
    "hongyan": {
      "command": "python3",
      "args": ["/path/to/hongyan-mcp/mcp_server.py"]
    }
  }
}
```
</details>

### 4. Verify Connection

Click 复制验证提示词 in Hongyan (复制连接验证提示词 for Doubao Work) and send the copied text in your chosen app. Once it reports 已连通 and the helper version, try this in the same chat. AI usage may count against the provider's quota.

> Use Hongyan to check Bilibili creator 影视飓风 (UID 946974). Compare the five most recent reliably dated videos in this profile sample. List titles, dates and views, note estimates and gaps, and suggest a follow-up topic. No extra searches, transcription, paid actions or topic saves.

Replace the name and UID with another public profile URL to try your own creator. For a single post, open it and ask your AI agent:

> *"Read the currently open page via Hongyan, summarize its hook and structure, and show me the exact source URL without running extra searches."*

For diagnostics, use `hongyan doctor` to check registration or `hongyan status --connection-only` to check the connection and versions. If your shell cannot find `hongyan`, use the installer's full `cliBin` path. The equivalent MCP call `hongyan_status(connectionOnly=true)` omits open tabs and transcription settings.

<details>
<summary>Earlier extension UI for reference</summary>

<p align="center">
  <img src="assets/ag-setup.webp" alt="Hongyan AI Agent setup wizard" width="48%" />
  <img src="assets/ag-connected.webp" alt="Hongyan AI Agent connected status" width="48%" />
</p>
</details>

---

## 12 Core MCP Tools (Default Store-Aligned Public Catalog)

> By default, `tools/list` exposes the **12 core multi-platform research tools and 5 workflow prompts** supported by the public Chrome/Edge Store extension. Set `HONGYAN_MCP_DEV_CLOUD=1` in development environments to opt in to the full 29-tool catalog.

### Core Multi-Platform Research (12 tools)

| Tool | Purpose |
| --- | --- |
| `hongyan_preflight` | Check whether the requested data exists before starting a search. |
| `hongyan_status` | Use `connectionOnly=true` for a connection and version check. Full status also includes Pro access, budgets, open tabs and active tasks. |
| `hongyan_read_current_page` | Read the open page (including WeChat MP articles at 0 credits), available free captions and cached transcripts. Xiaohongshu image capture and local OCR are optional. |
| `hongyan_search_sample` | Sample 8 results by default, up to 80. Use `sort="latest"` and `timeRange="week"` for recent work. Only Xiaohongshu and Douyin offer `dual`. |
| `hongyan_keyword_suggest` | Collect autocomplete or related search terms where available. |
| `hongyan_author_overview` | Select 1–50 posts from a public profile by publication date, page order or visible engagement. Read `selectedWorks` and `selection` for the results and sample limits. Reuse a sample with `profileRunDir`. |
| `hongyan_enrich_works` | Fill gaps in up to 10 works per batch (including 0-credit WeChat MP article Markdown). Select transcripts and comments separately; explicit user consent required before paid transcription. |
| `hongyan_evidence` | Query a saved run by date, followers, OCR page, timestamp or comment thread. |
| `hongyan_read_library` | Read monitor hits (`monitor`), topics (`topics`), reports (`reports`), study notes (`study`), YouTube vocabulary (`vocab`) or local WeChat MP research (`wechat`). |
| `hongyan_save_topic` | Save an idea to the local inbox. Keep the returned `briefId` to look it up later. |
| `hongyan_resume_task` | Continue the original task after verification or confirmation of a valid quote. |
| `hongyan_task_status` | Check progress, saved work, failures and billing before retrying. |

### Optional Dev-Cloud Tools (17 tools, requires `HONGYAN_MCP_DEV_CLOUD=1` and dev extension)

#### Commercial Insights & Creator Sourcing (10 tools)

| Tool | Purpose |
| --- | --- |
| `hongyan_daily_digest` | Zero-credit daily viral digest across 17 niches (`kind="hot-board"` or `"demand-sample"`), with small-account breakout filtering. |
| `hongyan_hot_board` | Fetch official Xiaohongshu Pugongying or Douyin low-fan/high-play/high-fan hot boards (quote first, 24h free revisit). |
| `hongyan_demand_verify` | Verify official keyword search demand, 30-day trend, and audience demographics on Xiaohongshu/Douyin (0 credits if unindexed). |
| `hongyan_creator_search` | Search 20 officially quoted creators per page across Xiaohongshu/Douyin/Bilibili with budget, fan range, and lookalike filters. |
| `hongyan_creator_commercial_notes` | Audit Xiaohongshu sponsored notes for ad-boost ratio, organic cost-per-read, and active brand sponsors. |
| `hongyan_creator_commercial_card` | Query single-creator commercial quote, MCN, and audience profile (`basic` or `full` tier). |
| `hongyan_creator_commercial_compare` | Side-by-side commercial comparison of 2–3 creators on the same platform (reuses 24h cache at 0 credits). |
| `hongyan_douyin_fans_interest` | Inspect Douyin creator fans' top search keywords over the past 3 days and unmet topic gaps. |
| `hongyan_douyin_video_stats` | Retrieve Xingtu public total views and engagement rates for a Douyin video. |
| `hongyan_save_commercial_creators` | Non-destructively write 1–10 vetted creators into the user's connected Feishu Bitable (`confirmWrite=true` after preview). |

#### WeChat Official Accounts & Channels (7 tools, cloud-backed)

| Tool | Purpose |
| --- | --- |
| `hongyan_wechat_mp_articles` | Fetch WeChat Official Account article catalog without opening a browser tab (pass any public `mp.weixin.qq.com/s` URL for 0-credit cold-start resolution). |
| `hongyan_wechat_mp_stats` | Batch-query real reads, likes, zaikan and shares (1–50 articles; supports `account`+`fromDate`+`throughDate` one-shot fill, `batchId` bulk-discount lock, and honest `10万+` `lowerBound` reporting). |
| `hongyan_wechat_mp_comments` | Fetch featured comments and author replies on a WeChat article (supports `contentId` thread expansion). |
| `hongyan_wechat_video_search` | Search compliant public WeChat Channels candidates with `exportId` and `locateQuery` (redundant text deduplicated). |
| `hongyan_wechat_video_detail` | Enrich 1–10 WeChat Channels videos with real shares/likes/comments and 64-bit `objectId` (15-min session cache & bounded concurrency). |
| `hongyan_wechat_video_profile` | Fetch compliant public profile and recent works for a WeChat Channels creator. |
| `hongyan_wechat_video_comments` | Fetch public comments, author reply flags, and `burstSignal` time-clustering alerts for a WeChat Channels video. |

Only `hongyan_preflight`, `hongyan_status`, `hongyan_evidence` and `hongyan_task_status` set `readOnlyHint: true`. Other tools may save local receipts. Only `hongyan_save_topic` (local inbox) and `hongyan_save_commercial_creators` (explicitly confirmed Feishu Bitable) write back data. No tool posts, likes or comments on any platform. Cross-client concurrency is protected by `host.py` backpressure (`MAX_BROWSER_PENDING=6`, `MAX_GLOBAL_PENDING=12`, returning `BRIDGE_BUSY` while isolating non-browser WeChat and library reads).

### Compare posts from the same creator

Open a profile and ask “Which five posts did this creator publish most recently?” (Use `sort="latest"` and `limit=5`.) Then ask “Which three posts from that sample got the most engagement?” Send the first result’s `runDir` as `profileRunDir` for the follow-up. The second selection runs locally.

Use `latest` for posts with a publication date, `page` for the order shown on the profile including pinned posts, or `top` for visible engagement. Results cover the loaded sample. Check `selection` for missing dates and uncertain rankings.

### Transcripts and charges

Use available captions and cached transcripts first. YouTube does not support local transcription. Retrieving a YouTube transcript from the cloud and transcribing audio can each cost credits. Use `asrMode="local"` to exclude paid transcription paths. The five-platform extension checks the combined cost across each batch against your automatic approval limits.

If a batch pauses for approval, review `costEstimate` first. After approval, resume the original `taskId` with `confirmCloudAsr=true` and the original `costEstimate.quoteId` as `asrQuoteId`. For an expired or changed quote, request a fresh estimate by resuming without confirmation. If settlement is unclear, check the original task and billing record before taking any further action.

---

## Anti-Hallucination & Data Integrity Design

1. **`hongyan_preflight` First**: Asking for *"top 5 newly listed Xiaohongshu virtual products by daily sales growth"* immediately returns `status: "unsupported"` with `platformRequests: 0`, preventing the agent from fabricating sales numbers from note likes.
2. **Single-File `digest.md` + Explicit `gaps`**: Every enrichment run compiles paragraph-merged transcripts, prioritized comments, and a top-level `gaps` checklist (`image_only_note`, `comments_truncated_bg`, `transcript_unavailable`, `date_conflict`) so the agent never mistakes unread images for empty content.
3. **Honest Metric Precision**: Every engagement and follower figure preserves `exact`, `approximate` (e.g., `2.2万`), `lowerBound` (e.g., `10万+`), or `unknown`. When filtering low-follower benchmarks (e.g., `< 30,000`), `hongyan_evidence` enforces exact matches by default and offers an explicit conservative upper-bound option (`allowApproximateBounds: true`) while keeping boundary-crossing estimates (`2.9万`) marked unknown.
4. **Budget & Captcha Guardrails**: Cloud ASR over the configured auto-approval threshold pauses and returns a single consolidated `costEstimate.quoteId` (`CLOUD_ASR_CONFIRM_REQUIRED`). Any platform captcha immediately halts online calls and returns `retryAt` + `taskId` for clean resume.

---

## Ready-to-Use Prompts

See [examples/prompts.md](examples/prompts.md) for the complete bilingual cookbook covering:
- Single-post viral teardown (with image OCR or millisecond video transcript citations)
- Low-follower breakout creator discovery (`followersBelow` + `allowApproximateBounds`)
- Comment pain-point & voice-of-customer mining (with comment parent threads)
- Search autocomplete long-tail demand mapping
- Reusing existing Hongyan benchmark monitor & topic library data
- Finding a YouTube vocabulary example and saving an idea with a timestamped source

---

## Glama MCP Directory & Online Inspector

[![Hongyan MCP Server on Glama](https://glama.ai/mcp/servers/zhangxun-ai/hongyan-mcp/badge)](https://glama.ai/mcp/servers/zhangxun-ai/hongyan-mcp)

Visit the [Hongyan MCP listing on Glama](https://glama.ai/mcp/servers/zhangxun-ai/hongyan-mcp) to:
- Browse listed tools, parameter schemas, annotations, and quality/security grades
- Test offline capabilities (such as `hongyan_preflight`) online using [Glama MCP Inspector](https://glama.ai/mcp/inspector)

---

## Local Development & Testing

```bash
# Run all zero-dependency unit and integration tests
python3 -m unittest discover -s tests -v

# Test an existing wheel in a disposable environment
python3 tests/check_wheel.py dist/hongyan_mcp-2026.12.31.6-py3-none-any.whl

# Smoke-test the stdio MCP server directly
printf '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-11-25"}}\n{"jsonrpc":"2.0","id":2,"method":"tools/list"}\n' | python3 mcp_server.py
```

---

## Related Links

- **Official Website**: https://extensions.zhangxun.org/hongyan/
- **AI Agent & MCP Illustrated Guide**: https://extensions.zhangxun.org/hongyan/ai-agent-mcp/
- **Hongyan Extension Release Repo**: https://github.com/zhangxun-ai/Hongyan-extension
- **Security Policy**: [SECURITY.md](SECURITY.md)
- **License**: [MIT](LICENSE)

<!-- mcp-name: io.github.zhangxun-ai/hongyan-mcp -->
[![Hongyan MCP (hongyan-mcp) on AI Agents Listing](https://aiagentslisting.com/hongyan-mcp-hongyan-mcp/badge.svg)](https://aiagentslisting.com/mcp/hongyan-mcp-hongyan-mcp)
