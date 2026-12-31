# Changelog

All notable changes to `hongyan-mcp` are documented in this file.

## [2026.12.31.6] - 2026-12-31

### English

- **Conservative 12-Tool Public Catalog by Default (Aligned with Store Extension)**: Default `tools/list` exposes the 12 core multi-platform research tools and 5 workflow prompts fully supported by the public Chrome/Edge Store extension (eliminating dead-end errors on unreleased cloud tools). Full 29-tool dev catalog remains available via `HONGYAN_MCP_DEV_CLOUD=1`.
- **~45%–55% Slimmer MCP Payloads (Lossless Disk Artifacts)**: Trimmed empty/default metric precision pairs, duplicate Xiaohongshu fallback URLs, and `not_requested` coverage placeholders from MCP tool responses (`hongyan_search_sample`, `hongyan_enrich_works`, `hongyan_author_overview`, `hongyan_read_current_page`, `hongyan_resume_task`) so agents read results inline without unnecessary spill files, while keeping complete raw fields on disk (`works.json`, `manifest.json`, `digest.md`).
- **Multi-Term `|` Filtering & Bare `runId`/`taskId` Lookup**: `hongyan_evidence(contains="termA|termB")` now supports OR-matching across works, body (with overlapping snippet merge), transcript, and comments; `runDir` and `profileRunDir` accept bare session `runId`/`taskId` directly.
- **Cross-Source Collaboration & Short-Link Hardening**: Added clear boundary collaboration guidance in `SERVER_INSTRUCTIONS` and `hongyan_preflight` (use Hongyan MCP for the 6 social platforms; let the host agent complement non-social official/public web sources); added SSRF-safe short-link expansion (`v.douyin.com` / `b23.tv` / `xhslink.com`), `"xiaohongshu"` platform alias acceptance, and clearer error diagnostics. Pair with extension `26.12.31.2+` for Bilibili wbi/v2 free AI subtitles, YouTube caption cache recovery, and Xiaohongshu relative-date/session-link fixes.

### 简体中文

- **默认对齐正式商店版（保守 12 核心工具目录）**：公开版默认暴露与 Chrome/Edge 正式商店版完全一致的 **12 个核心调研工具与 5 个工作流 Prompt**，避免普通用户误调尚未在商店开放的云端内测工具；开发与内测环境仍可通过 `HONGYAN_MCP_DEV_CLOUD=1` 启用全量 29 工具。
- **MCP 返回体无损瘦身（体积直降 45%–55%）**：在 MCP 返回层裁剪空值、默认 `exact` 精度标记、重复小红书兜底 URL 与未请求评论占位对象（完整数据照旧全量落盘至 `works.json`/`manifest.json`/`digest.md`），大幅减少大返回溢写与额外读文件轮次。
- **证据回查支持 `|` 多词或匹配 & 裸 `runId`/`taskId` 直查**：`hongyan_evidence(contains="就业|薪资")` 支持多词“或”过滤（正文相邻命中自动合并窗口）；`runDir` 与 `profileRunDir` 兼容直接传入同会话 `runId`/`taskId`。
- **跨源协同分工、短链解析与错误诊断升级**：明确「六端社媒统一走红研 MCP + 外部官方/法规/工商/招聘等非社媒公开数据由宿主联网协同补齐」；新增防 SSRF 短链展开（`v.douyin.com`/`b23.tv`/`xhslink.com`）、支持 `platform="xiaohongshu"` 别名与小红书长词检索缩词指引。搭配新版扩展 `26.12.31.2+` 可同时获得 B 站 wbi/v2 免费 AI 字幕、YouTube 字幕稳定性、小红书相对日期误差消解与同会话补采保留 `public_share_session`。

## [2026.12.29.10] - 2026-12-29

### English

- **29 MCP Tools Across 7 Platforms**: Added 10 commercial insights & creator sourcing tools (`hongyan_daily_digest`, `hongyan_hot_board`, `hongyan_demand_verify`, `hongyan_creator_search`, `hongyan_creator_commercial_notes`, `hongyan_creator_commercial_card`, `hongyan_creator_commercial_compare`, `hongyan_douyin_fans_interest`, `hongyan_douyin_video_stats`, `hongyan_save_commercial_creators`) and 7 WeChat Official Accounts & Channels tools (`hongyan_wechat_mp_articles`, `hongyan_wechat_mp_stats`, `hongyan_wechat_mp_comments`, `hongyan_wechat_video_search`, `hongyan_wechat_video_detail`, `hongyan_wechat_video_profile`, `hongyan_wechat_video_comments`), plus `hongyan_read_library(kind="wechat")` and 5 new MCP workflow prompts (10 prompts total).
- **WeChat Official Account Cold-Start & Honest `10万+` Precision**: Lookup unindexed WeChat accounts without opening a browser tab by passing any public `mp.weixin.qq.com/s` URL (`WECHAT_ACCOUNT_RESOLVE_NEEDED` guides cold-start cleanly); fill missing monthly stats in one call via `account` + `fromDate` + `throughDate` and preserve bulk discounts across retries with `batchId`; report `10万+` (`100001`) strictly as `lowerBound` with `shareRateIsUpperBound` and `readPrecisionNote`.
- **WeChat Channels Compaction & Cross-Client Backpressure**: Deduplicated redundant `shortTitle`/`description` text on WeChat video search items (~31% smaller agent payload) while preserving `locateQuery` and `burstSignal`; added cross-client backpressure caps (`MAX_BROWSER_PENDING=6`, `MAX_GLOBAL_PENDING=12`, `BRIDGE_BUSY`) in `host.py` while isolating non-browser WeChat and local library reads.
- **Consent & Forward Compatibility**: Preserved `v2026.12.27.2` explicit user-consent guardrails for video transcription and cloud retrieval. Earlier store extensions continue to support the core tools; commercial and WeChat tools require the matching Hongyan extension release.

### 简体中文

- **扩展至 7 平台 29 个 MCP 工具**：新增 10 个商业爆款早报与达人选号工具（0 积分 17 赛道早报 `hongyan_daily_digest`、官方热榜 `hongyan_hot_board`、关键词需求验真 `hongyan_demand_verify`、三端报价达人检索/商单验真/比价/飞书非破坏式入表、抖音粉丝热词与星图公开播放），以及 7 个微信公众号与微信视频号合规研究工具、本机公众号库 `hongyan_read_library(kind="wechat")` 与 5 个新工作流 Prompt（共 10 个）。
- **公众号无网页冷启动、一键补缺与 `10万+` 下限诚实口径**：未入库纯中文公众号遇 `WECHAT_ACCOUNT_RESOLVE_NEEDED` 可直接联网找任意公开 `mp.weixin.qq.com/s` 链接传 `url` 0 积分冷启动，无需打开网页；`hongyan_wechat_mp_stats` 支持直接传 `account+fromDate+throughDate` 一键补缺并透传 `batchId` 15 分钟锁住 4 积分/篇优惠；`10万+`（`100001`）严格标为 `lowerBound` 并附 `shareRateIsUpperBound` 与 `readPrecisionNote`，绝不当精确阅读误算转发率。
- **视频号载荷瘦身与跨客户端高并发背压**：视频号搜索去重等值重复文案（实测上下文体积瘦身 31.2%）并保留 `locateQuery` 与 `burstSignal`；`host.py` 新增跨客户端全局背压上限（浏览器在途 6 / 全局 12，满载返 `BRIDGE_BUSY`），且不占浏览器的微信云端与本地库读取与浏览器任务完全隔离。
- **保持授权守卫与向下兼容**：完整保留 `v2026.12.27.2` 的视频缺稿与转录明确授权安全约束。旧版商店扩展继续兼容既有核心工具，新增商业选号与微信生态工具需搭配对应新版红研扩展使用。

## [2026.12.27.2] - 2026-12-27

- Missing subtitles now produce a factual note in the digest. Tool descriptions, prompts and the Skill ask agents to stay within the user’s authorization for transcription or cloud retrieval. This update leaves the extension’s billing controls and the twelve-tool interface unchanged.
- Fixed the version and checksum of the registry publisher used in release automation. Added downloadable Skill archives and links to the three SkillHub workflows.
- 视频无稿时仅注明口播尚未核实。只查主页、标题或评论时默认不转录。转录或云端取稿前先核对用户授权的作品、处理方式和费用范围。扩展费用设置和 12 个工具的调用接口保持不变。
- 固定注册表发布工具版本并校验下载包。提供通用和豆包工作电脑版 Skill 压缩包及三个 SkillHub 入口。

## [2026.12.26.13] - 2026-12-27

### English

- Compare recent posts, pinned posts and high-engagement posts on the same profile. Use the original sample for follow-ups across tabs. Missing dates and uncertain rankings are marked.
- Configure 22 desktop and command-line clients, including DeepSeek Harness and TRAE China, at the user level. Doubao Work uses a manual local STDIO connector. Check the connection from another project. Use extension `26.12.26.2` and restart your MCP client after updating.
- Research YouTube and TikTok alongside Xiaohongshu, Douyin and Bilibili. Use `latest` and `timeRange` for recent samples. Preserve video IDs, Bilibili parts, TikTok creator paths and YouTube vocabulary timestamps.
- Read study notes and vocabulary. Save an idea with the new twelfth tool, `hongyan_save_topic`, then use the returned `briefId` to verify it in the local inbox.
- The matching five-platform extension checks mixed-platform costs together. Review a changed or expired quote again. If the payment status is uncertain, check the original task and billing record before retrying.
- The PyPI installer now includes the bundled skill and README. Existing command names and module entry points still work.
- Update the extension and local bridge together, restart your MCP client and grant YouTube and TikTok access in the sidebar on first use. Older extensions keep their existing capabilities.

### 简体中文

- 区分最近发布、主页置顶和高互动作品。切换标签页后可在原样本中继续比较，缺失日期和不确定的排名会单独提示。
- 支持 DeepSeek Harness、TRAE 中国版等 22 款客户端的用户级配置，豆包工作电脑版可手动添加本机 STDIO 连接器。换个项目也能检查连接。请搭配扩展 `26.12.26.2`，升级后重启 MCP 客户端。
- 在小红书、抖音和哔哩哔哩之外，新增 YouTube 和 TikTok。可按最新发布和时间范围采样，保留视频编号、B 站分集、TikTok 原作者路径和 YouTube 生词时间点。
- 支持查阅精读笔记和生词本。新增第 12 个工具 `hongyan_save_topic`，存入本地灵感暂存箱后凭 `briefId` 回查。
- 配套五平台扩展会合并核对同批转录费用。报价变更或失效后须重新核价，结算不明时先查原任务和账单。
- 修复通过 PyPI 安装时缺少技能和说明文件的问题。原有命令和模块入口继续可用。
- 请同步更新扩展和本地助手，再重启 MCP 客户端。首次使用 YouTube 和 TikTok 时需在侧栏授权。旧扩展仍按原有范围提供服务。

## [2026.12.22.13] - 2026-12-22

### Added
- **Three-Platform Core `SKILL.md` Overhaul**: Streamlined bundled `SKILL.md` for Xiaohongshu, Douyin, and Bilibili with explicit MCP-first routing, single-command CLI reference parity (`preflight --goal`, `search --sort/--mode`, `evidence` pagination/filters, `task resume/status`), prompt-injection guardrails, and creator-ready output templates.
- **Multi-Hop Custom `SKILL.md` Self-Update Protection**: `host.py` now archives every replaced managed `SKILL.md` snapshot under `previous/<sha256>/SKILL.md` so clients jumping across multiple versions preserve user customizations safely while still auto-updating unmodified official templates.

### Fixed
- **MCP `SERVER_INSTRUCTIONS`, Prompts & Schema Hardening**: Clarified `hongyan_evidence` field descriptions (`page` for image/OCR pages vs `offset`/`limit` for rows/comments/transcripts; `atMs` for single-timestamp lookup), unbound comment mining (`transcript=false`) from transcript extraction (`comments=0`) to avoid unintended ASR charges, and aligned `CLOUD_ASR_CONFIRM_REQUIRED` / `BILLING_CHANGED` / `BUDGET_CHANGED` / `QUOTE_EXPIRED` / `ASR_RESULT_UNCERTAIN` recovery rules.
- **Cross-Platform Diagnostics & Env Isolation**: Fixed empty `XDG_CONFIG_HOME` / `APPDATA` / `LOCALAPPDATA` handling, Windows launcher path detection (`AppData/Local/Hongyan/bin/hongyan.cmd`), explicit `home` directory isolation in `helper_diagnostics()`, and legacy `~/.workbuddy/.mcp.json` detection.

## [2026.12.22.10] - 2026-12-22

### Added
- **MCP 2025-11-25 Full Capabilities & Context Efficiency**: Added `initialize.instructions`, `prompts/list` & `prompts/get` (4 workflow templates), `resources/list` / `resources/read` / `resources/templates/list`, real-time `notifications/progress` heartbeats (preventing 60s client idle timeouts), non-blocking concurrent control messages (`ping` / `notifications/cancelled` while long tasks run), and inline `digestPreview` for small batches (~31.5% lower tool schema + instruction context footprint).
- **Ordered Cancellation & Transport Isolation (`asyncCancel` / `orderedCancel`)**: Per-host isolated maildrop directories, pre-registered cancel tracking, and immediate end-to-end cancellation across Unix Socket, Windows TCP, and filesystem fallback transports (including EOF, Ctrl+C, and request timeout).

### Fixed
- **Windows UTF-8 Stdio & Diagnostics Safety**: Forced UTF-8 stdio pipes across `mcp_server.py`, `cli.py`, and `host.py` so Chinese text and emoji never break under Windows CP936 / CP1252 locales.
- **Strict Local Evidence & Security Boundaries**: Hardened `read_run_evidence` and `list_recent_runs` against symlinks, hardlinks, Windows junctions/reparse points, TOCTOU directory swaps, oversized files, and read-only working directory fallbacks; preserved strict `exact` / `approximate` / `lowerBound` / `unknown` metric precision rules.
- **Accurate Tool Annotations & Light Defaults**: Aligned `readOnlyHint` honestly with local receipt persistence, defaulted search sampling to lightweight single-pool (`limit=8`), and improved Chromium Native Messaging registration diagnostics.

## [2026.12.21.2] - 2026-12-21

### Fixed
- **WorkBuddy MCP Config Path**: Write and diagnose `~/.workbuddy/mcp.json` (the active WorkBuddy MCP config file) instead of `~/.workbuddy/.mcp.json`, while keeping legacy `.mcp.json` synchronized if already present.

## [2026.12.21.1] - 2026-12-21

### Fixed
- **Xiaohongshu (RedNote) 404 / `300031` Link Reliability**: Support `public_share_session` and `public_share_verified` official `webshare` URLs (`sourceMarkdown` + full `xsec_token` parameters) across search, current page, author overview, and enrich results; automatically provide clickable `fallbackMarkdown` (title search + author profile) when no live share exists and strip bare `/explore/<id>` leaks from `candidates`, `openPlatformTabs`, and persisted `library.json`.
- **MCP Tool Descriptions & Guidance**: Embed anti-404 link rules directly into MCP tool schemas and `sourceGuidance` so MCP-only clients (WorkBuddy, Cursor, Claude, Codex) always preserve verifiable links.

### Added
- **Silent Signed Auto-Update (`selfUpdate`)**: Built-in zero-dependency RSA-3072 (RSASSA-PKCS1-v1_5 + SHA-256) verification and atomic multi-file updater in `host.py`, allowing the Hongyan browser extension to silently update installed helpers when idle while preserving customized user `SKILL.md` files and MCP configs.
- **Outdated Helper Upgrade Hint**: `hongyan_status` surfaces `upgradeHint` whenever the connected extension bundles a newer helper version.
- **Expanded Client Installer (`install.py`)**: Auto-detect and configure MCP for Antigravity, Cursor, Windsurf, Trae, and Claude Desktop alongside Claude Code, Codex, and WorkBuddy.

## [2026.12.6.2] - 2026-12-07

### Added
- Standalone open-source release of `hongyan-mcp` (MIT License) with zero third-party Python dependencies.
- Full MCP tool `annotations` (`title`, `readOnlyHint`, `destructiveHint`, `idempotentHint`, `openWorldHint`) across all 11 tools for MCP `2025-11-25` / `2025-06-18` / `2025-03-26` / `2024-11-05`.
- Standardized MCP registry manifests: `server.json` (Official MCP Registry), `glama.json` (Glama), `smithery.yaml` (Smithery), and `pyproject.toml`.
- Standalone cross-platform `unittest` suite and GitHub Actions CI matrix (Python 3.10–3.13 on Ubuntu & macOS).
- Bilingual documentation (`README.md`, `README.zh-CN.md`) and ready-to-use prompt cookbook (`examples/prompts.md`).
- `allowApproximateBounds` support in `hongyan_evidence` for conservative upper-bound filtering on approximate platform follower counts (e.g., Xiaohongshu `2.2万`).
- `hongyan_preflight` zero-request capability boundary check to prevent hallucinated product-sales rankings.
