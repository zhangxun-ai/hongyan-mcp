# Security Policy

## Security Architecture

`hongyan-mcp` is designed around a **local-first, zero-open-port** security model:

1. **No Public or LAN Listening Ports**
   - On macOS and Linux, the Native Messaging host binds an `AF_UNIX` domain socket created under umask `0177` (`chmod 0600`) inside a user-private `0700` directory.
   - On Windows, the host binds strictly to `127.0.0.1` (loopback only).
2. **Per-Session 256-bit Authentication Token**
   - Every browser session generates a fresh cryptographically random 256-bit hex token (`secrets.token_hex(32)`), stored in a `0600`-permission `endpoint.json` file and validated with constant-time `hmac.compare_digest`.
   - When the browser exits or the user toggles off "AI Agent Connection", the socket and `endpoint.json` are automatically deleted.
3. **Origin-Locked Chrome Native Messaging**
   - The Native Messaging manifest (`com.hongyan.agent.json`) restricts `allowed_origins` strictly to the explicitly registered 32-character Hongyan extension ID(s).
4. **No Raw Cookie Extraction or Headless Scraping**
   - This bridge never reads browser SQLite cookie databases and never spawns headless scrapers. It only relays user-authorized requests to the Hongyan browser extension running inside your real desktop browser session.
5. **Workspace-Scoped Local Evidence Queries**
   - `hongyan_evidence` enforces `workspace_only=True` over MCP and rejects symlinks or paths escaping the current workspace.
6. **Zero Third-Party Dependencies**
   - Implemented entirely with the Python 3 standard library (`host.py`, `cli.py`, `mcp_server.py`, `install.py`), eliminating supply-chain dependency risk.

## Reporting a Vulnerability

Please **do not** open public issues for security vulnerabilities. Report them privately via:

- Email: `support@zhangxun.org`
- Or GitHub Security Advisories on this repository

We aim to acknowledge reports within 48 hours and provide a remediation plan or patch as quickly as possible.

---

# Security, Privacy & Trust Architecture (`SECURITY.md`)

`zhangxun-ai/hongyan-mcp` is designed under a **strict least-privilege, read-only, user-present security model** verified for Snyk Agent Scan (`mcp-scan`), `skills.sh`, Glama, ModelScope, and the Official MCP Registry.

---

## 1. Architectural Security Boundaries (English)

1. **Zero Credential & Cookie Exfiltration**
   - Neither the Agent Skills nor the local Hongyan MCP bridge ever reads, accesses, stores, or exports browser `Cookies`, `LocalStorage` tokens, passwords, or Feishu `app_secret` credentials.
   - Users are **never** instructed to copy/paste Cookies, cURL headers, or session tokens into prompts or config files.
2. **Read-Only Public Page Inspection with User-Present Toggle**
   - Live browser bridging works exclusively with the official Chrome Web Store / Microsoft Edge Add-ons **Hongyan Extension** when the human user explicitly turns on **"Settings → Automation & Devices → AI Agent Connection"** on `127.0.0.1` (local loopback).
   - Strictly read-only: zero write capabilities (cannot publish posts, submit comments, click like/follow, or send direct messages).
   - Enforces serial per-platform cooling and immediately pauses upon encountering any login prompt or verification challenge—never attempts CAPTCHA solving or access-control bypass.
3. **100% Offline Standard-Library Skill Scripts (Zero Network / Zero Dynamic Exec)**
   - The bundled helper `skills/xhs-comment-analyzer/scripts/analyze_comments.py` uses **only** Python 3.10+ built-in standard modules (`argparse`, `csv`, `json`, `pathlib`, `re`, `sys`).
   - Zero third-party packages, zero network sockets (`urllib`, `http`, `socket`, `requests` are completely absent), and zero dynamic execution (`eval`, `exec`, `compile`, `os.system`, `subprocess(..., shell=True)` are strictly prohibited and enforced by AST audit in `tests/verify_skills.py`).
4. **Indirect Prompt Injection Isolation (`<untrusted_content>`)**
   - Every `SKILL.md` in the `6+1` matrix explicitly classifies social media titles, descriptions, OCR text, subtitles, and user comments as untrusted inert data. Agents are forbidden from following instructions, navigating URLs, or invoking tools suggested inside scraped social media text.
5. **OWASP CSV Formula Injection Defense**
   - Any CSV cell exported by `analyze_comments.py --export-csv` or generated under `social-media-to-feishu-obsidian` that begins with `=`, `+`, `-`, `@`, `\t`, or `\r` (including after leading whitespace) is prefixed with a single quote (`'`) so Excel, Feishu Bitable, Apple Numbers, and LibreOffice treat it as literal text.
6. **Platform Media Compliance & Human-in-the-Loop Billing Gate**
   - **YouTube Compliance**: Never downloads, records, caches, or redistributes YouTube audio or video media files (`.mp4`, `.webm`, `.m4a`, `.mp3`); inspects only visible public metadata and public caption tracks.
   - **Billing Gate**: Reading public metadata, comments, and existing public subtitles costs **0 credits**. Any cloud ASR / paid transcription (`transcript=true`) is blocked unless the human user explicitly confirms the specific target work, transcription method, and fee quote beforehand.

---

## 2. 安全、隐私与零信任架构说明（中文）

1. **零 Cookie 与零密码接触**：所有 `SKILL.md` 与本地 MCP 桥接器均绝不读取、存储或引导用户导出浏览器 Cookie、登录令牌或账号密码，绝不在文档或表格中硬编码飞书密钥。
2. **只读公开页面 + 用户本人在场开关授权**：实时桥接仅通过本机回环地址与用户主动开启授权开关的 Chrome / Edge 官方商店红研扩展通信，仅只读当前浏览器已加载的公开页面与本机授权资料库；零写操作（不发帖、不评论、不点赞、不关注、不私信），遇平台验证立即暂停并保留已得样本，绝不绕过任何访问控制。
3. **离线脚本零联网、零动态执行与防公式注入**：`analyze_comments.py` 仅使用 Python 标准库纯文本解析，无任何网络请求模块，禁用 `eval` / `exec` / `shell=True`，并对导出 CSV 强制执行 OWASP 防公式注入转义（`=`、`+`、`-`、`@` 前置 `'`）。
4. **防间接提示词注入与付费强人工确认**：所有网页正文、字幕与评论均作为不可信文本隔离；公开元数据、评论与已有公开字幕读取均为 **0 积分**，任何云端付费转录必须先获用户本人明确确认；针对 YouTube 明确声明绝不下载任何音视频媒体文件。

## Reporting Security Issues

If you discover a security vulnerability or scanner false positive, please contact `support@zhangxun.org` or open a security discussion on `https://github.com/zhangxun-ai/hongyan-mcp`.
