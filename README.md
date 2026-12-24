<div align="center">

# Hongyan MCP (`hongyan-mcp`)

**Zero-dependency local stdio MCP server for Xiaohongshu (RedNote), Douyin, and Bilibili content research — powered by your real desktop browser session.**

[![CI](https://github.com/zhangxun-ai/hongyan-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/zhangxun-ai/hongyan-mcp/actions/workflows/ci.yml)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Zero Dependencies](https://img.shields.io/badge/dependencies-zero-2ea44f)](pyproject.toml)
[![MCP](https://img.shields.io/badge/MCP-2025--11--25-6f42c1)](https://modelcontextprotocol.io/)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

[![Chrome Web Store](https://img.shields.io/badge/Chrome_Web_Store-Hongyan-4285F4?logo=googlechrome&logoColor=white)](https://chromewebstore.google.com/detail/pjdbnlfpofkgcglogmdgplamgabooceo)
[![Edge Add-ons](https://img.shields.io/badge/Edge_Add--ons-Hongyan-0078D7?logo=microsoftedge&logoColor=white)](https://microsoftedge.microsoft.com/addons/detail/hongyan-%E2%80%94-content-researc/gbdlhnjghmnfhcmndcpjnhbgnfiojdfn)
[![Official Guide](https://img.shields.io/badge/Docs-5--Min_Setup_Guide-E11D48)](https://extensions.zhangxun.org/hongyan/ai-agent-mcp/)
[![Case Playbook](https://img.shields.io/badge/Showcase-4_Before%2FAfter_Cases-10B981)](https://extensions.zhangxun.org/hongyan/mcp-cases/)

**English** | [简体中文](README.zh-CN.md) | [Before vs. After Cases](https://extensions.zhangxun.org/hongyan/mcp-cases/) | [Prompt Cookbook](examples/prompts.md) | [Security Policy](SECURITY.md)

</div>

---

## Why Hongyan MCP?

Most Xiaohongshu (RedNote), Douyin, and Bilibili scrapers ask you to dump raw browser cookies, run fragile headless Playwright/Docker stacks, or rely on reverse-engineered private signatures that break overnight and risk account bans.

**`hongyan-mcp`** takes a fundamentally safer, agent-native approach: it bridges **Claude Code**, **OpenAI Codex**, **Cursor**, **Windsurf**, **Antigravity**, and **WorkBuddy** directly to your **real desktop browser** via Chrome Native Messaging (`com.hongyan.agent`) and the [Hongyan browser extension](https://extensions.zhangxun.org/hongyan/).

| Dimension | Traditional Cookie / Headless Scrapers | **Hongyan MCP (`hongyan-mcp`)** |
| --- | --- | --- |
| **Session & Risk** | Raw cookie export, headless fingerprint, high captcha/ban risk | Reuses your real desktop browser session; platform-level serial queue, cooldown guard, instant stop on captcha with checkpoint resume |
| **Network Exposure** | Often binds local/LAN HTTP or WebSocket ports | **Zero open network ports** on macOS/Linux (`0600` Unix Domain Socket + 256-bit per-session token) |
| **Dependencies** | Node/Docker/Playwright + heavy packages | **Zero third-party dependencies** — pure Python 3.10+ standard library |
| **Context Window Efficiency** | Dumps noisy raw JSON/HTML into LLM context | Persists structured datasets to `.hongyan/runs/` and compiles a single high-signal **`digest.md`** + explicit **`gaps`** report |
| **Anti-Hallucination & Metrics** | Mixes rounded estimates (`2.2万`), lower bounds (`10万+`), and missing values (`0`) | Strict metric precision (`exact` / `approximate` / `lowerBound` / `unknown`), plus zero-request **`hongyan_preflight`** & **`hongyan_evidence`** verification |
| **Audio & Image Evidence** | Usually text/metadata only | Supports video transcripts (local Whisper or cloud ASR with budget gate), original Xiaohongshu image pages, and local Apple Vision OCR |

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

Install Hongyan in your desktop browser and open **Settings → AI Agent Connection** to enable the bridge and copy your 32-character Extension ID:

- **Official Website & Illustrated Setup Guide**: https://extensions.zhangxun.org/hongyan/ai-agent-mcp/
- **4 Real-World Before/After Visual Cases**: https://extensions.zhangxun.org/hongyan/mcp-cases/
- **Chrome Web Store**: [Install Hongyan for Chrome](https://chromewebstore.google.com/detail/pjdbnlfpofkgcglogmdgplamgabooceo)
- **Microsoft Edge Add-ons**: [Install Hongyan for Edge](https://microsoftedge.microsoft.com/addons/detail/hongyan-%E2%80%94-content-researc/gbdlhnjghmnfhcmndcpjnhbgnfiojdfn)
- **Offline Signed CRX Releases**: [zhangxun-ai/Hongyan-extension](https://github.com/zhangxun-ai/Hongyan-extension/releases)

> **Note on Licensing & Scope**: This repository (`hongyan-mcp`: MCP server, CLI, Native Messaging host, installer, and `SKILL.md`) is **100% open source under the MIT License**. Live browser-side research actions (batch sampling, enrichment, transcripts, and AI Agent bridge execution) require an active Hongyan Pro account inside the browser extension. Local zero-request tools (`hongyan_preflight`, `hongyan_evidence`, `hongyan doctor`) run completely offline.

### 2. Install the Local Bridge & Register Your Clients

```bash
git clone https://github.com/zhangxun-ai/hongyan-mcp.git
cd hongyan-mcp

# Preview the installation plan first (writes nothing)
python3 install.py \
  --extension-id <YOUR_32_CHAR_EXTENSION_ID> \
  --browser chrome \
  --clients claude,codex,workbuddy \
  --with-mcp \
  --dry-run

# Install Native Messaging host, CLI (~/.local/bin/hongyan), SKILL.md, and MCP entries
python3 install.py \
  --extension-id <YOUR_32_CHAR_EXTENSION_ID> \
  --browser chrome \
  --clients claude,codex,workbuddy \
  --with-mcp \
  --selftest
```

You can register multiple browsers in one command (e.g., `--browser chrome --browser edge --browser ego`).

### 3. Client MCP Configuration Examples

If you prefer registering manually (or use **Cursor**, **Windsurf**, **Antigravity**, or **Claude Desktop**):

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

Run the built-in diagnostic command:

```bash
hongyan doctor
```

Then open any Xiaohongshu or Douyin post in your browser and ask your AI agent:

> *"Read the currently open page via Hongyan, summarize its hook and structure, and show me the exact source URL without running extra searches."*

<p align="center">
  <img src="assets/ag-setup.webp" alt="Hongyan AI Agent setup wizard" width="48%" />
  <img src="assets/ag-connected.webp" alt="Hongyan AI Agent connected status" width="48%" />
</p>

---

## Available MCP Tools (11 Tools)

All 11 tools ship with strict JSON Schema validation, MCP `2025-11-25` / `2025-06-18` `structuredContent` + `outputSchema`, and standard MCP tool `annotations` (`readOnlyHint`, `destructiveHint`, `idempotentHint`, `openWorldHint`).

| Tool | Scope | Read-Only | What It Does |
| --- | --- | :---: | --- |
| `hongyan_preflight` | Offline (0 requests) | ✅ | Checks capability boundaries before online sampling; stops hallucinated goals like daily product sales rankings (`unsupported`). |
| `hongyan_status` | Local IPC | ✅ | Inspects extension connection, Pro status, local Whisper / cloud ASR budget thresholds, and open Xiaohongshu/Douyin/Bilibili tabs. |
| `hongyan_read_current_page` | Active browser tab | ✅ | Extracts already-loaded feed, search, profile, or detail data from the current tab (optional original images & local OCR; Bilibili multi-part `?p=2` aware). |
| `hongyan_search_sample` | Background tab | ✅ | Samples Xiaohongshu, Douyin, or Bilibili keyword search results (`general`, `top`, `dual`, up to 80 items) with metric precision tags. |
| `hongyan_keyword_suggest` | Visible search tab | ✅ | Reads native Xiaohongshu/Douyin/Bilibili search dropdown autocomplete suggestions (optional A–Z expansion). |
| `hongyan_author_overview` | Profile tab | ✅ | Reads a creator's public works and deterministic stats (median likes, valid denominator, 100k+ count, publish dates). |
| `hongyan_enrich_works` | Up to 10 works | ❌* | Fetches full post bodies, comments (0–100), video transcripts (local Whisper or quote-gated cloud ASR), and writes `digest.md` + `gaps`. |
| `hongyan_evidence` | Offline (0 requests) | ✅ | Queries saved `.hongyan/runs/` by date range, follower threshold (`exact` or conservative `allowApproximateBounds`), source verification, ranking, OCR pages, millisecond transcripts, and comment parent threads. |
| `hongyan_read_library` | Local extension DB | ✅ | Reads your saved Hongyan benchmark monitor hits (`monitor`), bookmarked topics (`topics`), and historical reports (`reports`). |
| `hongyan_resume_task` | Checkpointed task | ❌* | Resumes a paused task by `taskId` after captcha cooldown (`retryAt`) or after confirming a cloud ASR quote (`asrQuoteId`). |
| `hongyan_task_status` | Local extension DB | ✅ | Inspects task progress, saved works, per-item failures, and billing/quote status before retrying. |

*\* `hongyan_enrich_works` and `hongyan_resume_task` are marked `readOnlyHint: false` only because they may create local run artifacts or invoke user-authorized cloud ASR billing after explicit quote confirmation; they never post, comment, like, or modify anything on Xiaohongshu, Douyin, or Bilibili.*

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

---

## Glama MCP Directory & Online Inspector

[![Hongyan MCP Server on Glama](https://glama.ai/mcp/servers/zhangxun-ai/hongyan-mcp/badge)](https://glama.ai/mcp/servers/zhangxun-ai/hongyan-mcp)

Visit the [Hongyan MCP listing on Glama](https://glama.ai/mcp/servers/zhangxun-ai/hongyan-mcp) to:
- Browse all 11 tools, parameter schemas, annotations, and quality/security grades
- Test offline capabilities (such as `hongyan_preflight`) online using [Glama MCP Inspector](https://glama.ai/mcp/inspector)

---

## Local Development & Testing

```bash
# Run all zero-dependency unit and integration tests
python3 -m unittest discover -s tests -v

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
