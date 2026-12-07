# Changelog

All notable changes to `hongyan-mcp` are documented in this file.

## [2026.12.6.2] - 2026-12-07

### Added
- Standalone open-source release of `hongyan-mcp` (MIT License) with zero third-party Python dependencies.
- Full MCP tool `annotations` (`title`, `readOnlyHint`, `destructiveHint`, `idempotentHint`, `openWorldHint`) across all 11 tools for MCP `2025-11-25` / `2025-06-18` / `2025-03-26` / `2024-11-05`.
- Standardized MCP registry manifests: `server.json` (Official MCP Registry), `glama.json` (Glama), `smithery.yaml` (Smithery), and `pyproject.toml`.
- Standalone cross-platform `unittest` suite and GitHub Actions CI matrix (Python 3.10–3.13 on Ubuntu & macOS).
- Bilingual documentation (`README.md`, `README.zh-CN.md`) and ready-to-use prompt cookbook (`examples/prompts.md`).
- `allowApproximateBounds` support in `hongyan_evidence` for conservative upper-bound filtering on approximate platform follower counts (e.g., Xiaohongshu `2.2万`).
- `hongyan_preflight` zero-request capability boundary check to prevent hallucinated product-sales rankings.
