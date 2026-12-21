# Changelog

All notable changes to `hongyan-mcp` are documented in this file.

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
