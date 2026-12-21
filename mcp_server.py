#!/usr/bin/env python3
"""Zero-dependency MCP (JSON-RPC 2.0 over stdio) server for Hongyan.

Compatible with WorkBuddy, Claude Code, and Codex MCP connectors.
Uses the same local preflight, evidence, and browser bridge functions as the
`hongyan` CLI.
"""
import json
import sys
from pathlib import Path

try:
    from cli import (DEFAULT_SEARCH_LIMIT, DEFAULT_SEARCH_SORT, HELPER_VERSION, RANKABLE_WORK_METRICS,
                     RESEARCH_GOALS, BridgeError, execute_command, normalize_platform, read_run_evidence, research_preflight)
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from cli import (DEFAULT_SEARCH_LIMIT, DEFAULT_SEARCH_SORT, HELPER_VERSION, RANKABLE_WORK_METRICS,
                     RESEARCH_GOALS, BridgeError, execute_command, normalize_platform, read_run_evidence, research_preflight)

SERVER_INFO = {
    "name": "hongyan-agent-bridge",
    "version": HELPER_VERSION,
}

TOOLS = [
    {
        "name": "hongyan_preflight",
        "description": "在任何复杂调研、商品榜单、低粉对标、评论需求、本人作品复盘或不确定红研能否核实的需求前最先调用。无需浏览器或历史数据；返回 unsupported 时立刻停止该目标的红研在线采集，不编造也不改用笔记代替销量。",
        "annotations": {
            "title": "Research Capability Preflight",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "goal": {"type": "string", "enum": list(RESEARCH_GOALS)},
                "platform": {"type": "string", "enum": ["xhs", "douyin"]},
            },
            "required": ["goal"],
            "additionalProperties": False,
        },
    },
    {
        "name": "hongyan_status",
        "description": "检查本机红研浏览器扩展连接、专业版权限状态、本地 Whisper 与云端直传 ASR 能力（含单批自动放行上限），以及当前已打开的小红书/抖音标签页列表。",
        "annotations": {
            "title": "Check Browser Bridge & Tab Status",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "hongyan_read_current_page",
        "description": "读取当前已打开的小红书或抖音页面（首页榜单、搜索列表、博主主页、作品详情）中已加载的数据，并将完整明细落盘到本地 .hongyan/runs/ 目录。展示小红书作品链接时必须原样使用返回的 sourceMarkdown / sourceUrl（保留全部查询参数），严禁按 noteKey 自行拼接 /explore/<id>。",
        "annotations": {
            "title": "Read Currently Open Page",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": False,
            "openWorldHint": True,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "tabId": {"type": "integer", "description": "可选，指定从 hongyan_status 获取的标签页 ID"},
                "images": {"type": "boolean", "description": "保存当前小红书作品的原图证据"},
                "ocr": {"type": "boolean", "description": "保存图页并用本地助手识别文字"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "hongyan_search_sample",
        "description": "通过红研在后台标签页采集小红书或抖音关键词搜索结果（探索阶段默认只用 1 个核心词、sort='general'、limit=8 最小采样，最多 80 篇）。涉及商品销量、上架日期、多日增长、低粉对标或复杂多条件筛选时，必须先调用 hongyan_preflight 核对能力边界；返回 unsupported 时停止在线采集。平台在后台停止加载时返回已确认的部分样本，保留精确、约数、下限口径并落盘。展示小红书链接时必须原样使用返回的 sourceMarkdown 或完整 sourceUrl，严禁按 noteKey 自行拼接 /explore/<id>（无 xsec_token 必 404）。",
        "annotations": {
            "title": "Search Xiaohongshu / Douyin Sample",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": False,
            "openWorldHint": True,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "platform": {"type": "string", "enum": ["xhs", "douyin"], "description": "平台：xhs（小红书）或 douyin（抖音）"},
                "query": {"type": "string", "description": "搜索关键词"},
                "mode": {"type": "string", "enum": ["topics", "accounts"], "default": "topics", "description": "保留旧版选题或对标采样方式"},
                "sort": {"type": "string", "enum": ["auto", "general", "top", "dual"], "default": DEFAULT_SEARCH_SORT, "description": "默认只采综合池。确有对照需要时再指定高赞或双池"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 80, "default": DEFAULT_SEARCH_LIMIT, "description": "采样篇数上限（1-80）"},
            },
            "required": ["platform", "query"],
            "additionalProperties": False,
        },
    },
    {
        "name": "hongyan_keyword_suggest",
        "description": "从已打开且可见的对应搜索页读取小红书或抖音搜索框的原生下拉长尾联想词，直接返回原词供 Agent 分析。",
        "annotations": {
            "title": "Read Native Search Autocomplete Suggestions",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": False,
            "openWorldHint": True,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "platform": {"type": "string", "enum": ["xhs", "douyin"]},
                "query": {"type": "string", "description": "根搜索词"},
                "az": {"type": "boolean", "default": False, "description": "是否按 A-Z 展开长尾联想"},
                "tabId": {"type": "integer", "description": "可选，复用已打开的对应搜索标签页 ID"},
            },
            "required": ["platform", "query"],
            "additionalProperties": False,
        },
    },
    {
        "name": "hongyan_author_overview",
        "description": "读取小红书或抖音博主公开主页作品样本与红研确定性统计总览（按已加载样本统计点赞中位数、有效分母、10 万赞数量及发布时间）。涉及低粉稳定对标或商品转化分析前，应先调用 hongyan_preflight 核对可用证据边界。展示小红书作品链接时必须原样使用返回的 sourceMarkdown / sourceUrl，严禁自行拼接 /explore/<id>。",
        "annotations": {
            "title": "Inspect Creator Profile & Stats",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": False,
            "openWorldHint": True,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "博主主页链接"},
                "platform": {"type": "string", "enum": ["xhs", "douyin"]},
                "authorId": {"type": "string", "description": "博主 ID（与 platform 配合）"},
                "tabId": {"type": "integer", "description": "优先直读已打开的博主页标签 ID（0 额外请求）"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "hongyan_enrich_works",
        "description": "对单篇或小批量（最多 10 篇）小红书/抖音作品补采完整正文、评论（0-100 条）和视频逐字稿，并生成整批合并的 digest.md 与信息缺口 gaps。批量调研前须先通过 hongyan_preflight 确认目标字段可核验，严禁为不支持的商品销量榜单补采笔记。整批视频统一预估费用，未超单批上限自动放行、超限仅确认 1 次。",
        "annotations": {
            "title": "Enrich Works (Body, Comments, Transcript, OCR)",
            "readOnlyHint": False,
            "destructiveHint": False,
            "idempotentHint": False,
            "openWorldHint": True,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "targets": {
                    "type": "array",
                    "items": {"type": "string"},
                    "minItems": 1,
                    "maxItems": 10,
                    "description": "作品链接或 noteKey（如 xhs:... / dy:...）",
                },
                "comments": {"type": "integer", "minimum": 0, "maximum": 100, "default": 0, "description": "按任务需要指定每篇评论数，默认不补读评论"},
                "transcript": {"type": "boolean", "default": False, "description": "是否提取视频逐字稿"},
                "sourceLinks": {"type": "boolean", "description": "当次实时采集的小红书作品会自动返回可直接打开的官方 webshare 链接（sourceMarkdown / sourceUrl）；选 1–3 篇补采时也会自动做独立页强核验。此项可显式要求核验。展示链接必须原样保留全部参数，缺失时用 fallbackMarkdown / sourceSearchUrl / sourceFallbackUrl，严禁拼接 /explore/<id>。"},
                "images": {"type": "boolean", "description": "保存指定小红书作品的原图，最多 3 篇"},
                "ocr": {"type": "boolean", "description": "保存图页并用本地助手识别文字"},
                "asrMode": {"type": "string", "enum": ["auto", "local", "cloud"], "default": "auto", "description": "auto 复用已有稿，超过用户在红研设置的时长阈值（默认 3 分钟，hongyan_status 的 cloudAsr.agentOfficialAfterMinutes）用官方积分，较短视频沿用插件设置。local 只用本地 Whisper、绝不扣积分；cloud 指定已配置的云端通道。"},
                "asrQuoteId": {"type": "string", "description": "本批费用报价 costEstimate.quoteId；确认云转录时与 confirmCloudAsr 一起提交"},
                "confirmCloudAsr": {"type": "boolean", "default": False, "description": "整批超出自动放行预算时确认执行云端转录"},
            },
            "required": ["targets"],
            "additionalProperties": False,
        },
    },
    {
        "name": "hongyan_evidence",
        "description": "查已落盘作品的正文、图页、口播时间段和评论父链，或按日期、粉丝数、来源及精确互动指标筛选排序本地样本。使用红研回执的工作区内 runDir。零平台请求。",
        "annotations": {
            "title": "Query Local Evidence & Filter Runs",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "runDir": {"type": "string"},
                "noteKey": {"type": "string", "description": "查看单篇作品时必填"},
                "section": {"type": "string", "enum": ["works", "body", "images", "transcript", "comments"]},
                "page": {"type": "integer", "minimum": 1},
                "atMs": {"type": "integer", "minimum": 0},
                "commentId": {"type": "string"},
                "contains": {"type": "string"},
                "fromDate": {"type": "string"},
                "throughDate": {"type": "string"},
                "followersBelow": {"type": "integer", "minimum": 1},
                "allowApproximateBounds": {"type": "boolean", "description": "配合 followersBelow 使用：允许用平台约数（如小红书 1 万粉以上 2.2万）的保守数学上界判定低于阈值，跨边界仍记未知"},
                "requireSource": {"type": "boolean", "description": "仅纳入链接与作品编号相匹配的作品"},
                "rankBy": {"type": "string", "enum": list(RANKABLE_WORK_METRICS), "description": "对已保存且有精确指标的合格样本降序排序"},
                "offset": {"type": "integer", "minimum": 0},
                "limit": {"type": "integer", "minimum": 1, "maximum": 50},
            },
            "required": ["runDir"],
            "additionalProperties": False,
        },
    },
    {
        "name": "hongyan_read_library",
        "description": "读取红研插件中已有资料：对标监控达标/未读作品（monitor）、选题库收藏简报（topics）、历史单篇拆解报告（reports）。即使未提「红研」，只要回顾已收藏选题、对标动态或历史拆解即可零平台请求调用。",
        "annotations": {
            "title": "Read Local Hongyan Library (Monitor / Topics / Reports)",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "kind": {"type": "string", "enum": ["monitor", "topics", "reports"]},
                "cursor": {"type": "string", "description": "上一页返回的 nextCursor"},
                "id": {"type": "string", "description": "读取单条选题或拆解记录的 ID"},
                "query": {"type": "string", "default": "", "description": "可选按标题或关键词过滤"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 30},
            },
            "required": ["kind"],
            "additionalProperties": False,
        },
    },
    {
        "name": "hongyan_resume_task",
        "description": "仅在确需继续的任务中，等到 retryAt 并完成平台验证后，使用返回的 taskId 从断点续跑。冷静期内查原回执。",
        "annotations": {
            "title": "Resume Checkpointed Task",
            "readOnlyHint": False,
            "destructiveHint": False,
            "idempotentHint": False,
            "openWorldHint": True,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "taskId": {"type": "string", "description": "任务 ID"},
                "retryFailed": {"type": "boolean", "description": "只补未拿到详情的失败项"},
                "confirmCloudAsr": {"type": "boolean", "description": "确认原任务的有效报价"},
                "asrQuoteId": {"type": "string", "description": "原任务的 costEstimate.quoteId"},
            },
            "required": ["taskId"],
            "additionalProperties": False,
        },
    },
    {
        "name": "hongyan_task_status",
        "description": "核对原补采任务、等待确认、已保存作品、逐项失败及计费状态。领取云转录报价后先查原任务，避免重复提交。",
        "annotations": {
            "title": "Inspect Task & Billing Status",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {"taskId": {"type": "string", "description": "任务 ID 或 latest"}},
            "required": ["taskId"],
            "additionalProperties": False,
        },
    },
]


def dispatch_tool(name, arguments, runtime_dir=None):
    args = arguments if isinstance(arguments, dict) else {}
    if name == "hongyan_preflight":
        return research_preflight(args["goal"], args.get("platform"))
    if name == "hongyan_status":
        return execute_command("status", {}, runtime_dir=runtime_dir, timeout_seconds=20.0)
    if name == "hongyan_read_current_page":
        payload = {"tabId": args["tabId"]} if isinstance(args.get("tabId"), int) else {}
        if args.get("images") or args.get("ocr"):
            payload.update(images=True, ocr=bool(args.get("ocr")))
        return execute_command("current_page", payload, slug="current", runtime_dir=runtime_dir,
                               timeout_seconds=75.0 if payload.get("images") else 30.0)
    if name == "hongyan_search_sample":
        platform = normalize_platform(args.get("platform"))
        query = str(args.get("query") or "").strip()
        mode = args.get("mode") if args.get("mode") in ("topics", "accounts") else "topics"
        limit = max(1, min(80, int(args.get("limit") or DEFAULT_SEARCH_LIMIT)))
        res = execute_command(
            "search_sample",
            {"platform": platform, "query": query, "mode": mode, "limit": limit, "sort": args.get("sort") or DEFAULT_SEARCH_SORT},
            slug=f"{platform}-{query}",
            runtime_dir=runtime_dir,
            timeout_seconds=240.0,
        )
        if any(term in query for term in ("销量", "日销", "增长", "成交", "转化", "上架", "销售额")):
            notice = "当前为公开作品样本，不含商品实际上架时间与逐日销量，不可据此替代商品销量榜单。请先对照 hongyan_preflight 声明边界。"
            if isinstance(res, dict):
                res["capabilityNotice"] = notice
                warnings = res.setdefault("warnings", [])
                if isinstance(warnings, list) and notice not in warnings:
                    warnings.append(notice)
        return res
    if name == "hongyan_keyword_suggest":
        platform = normalize_platform(args.get("platform"))
        query = str(args.get("query") or "").strip()
        payload = {"platform": platform, "query": query, "az": bool(args.get("az"))}
        if isinstance(args.get("tabId"), int):
            payload["tabId"] = args["tabId"]
        return execute_command("keyword_suggest", payload, slug=f"suggest-{platform}-{query}", runtime_dir=runtime_dir, timeout_seconds=180.0)
    if name == "hongyan_author_overview":
        payload = {}
        if args.get("url"):
            payload["url"] = str(args["url"])
        if args.get("platform"):
            payload["platform"] = normalize_platform(args["platform"])
        if args.get("authorId"):
            payload["authorId"] = str(args["authorId"])
        if isinstance(args.get("tabId"), int):
            payload["tabId"] = args["tabId"]
        return execute_command("author_overview", payload, slug=payload.get("authorId") or "author", runtime_dir=runtime_dir, timeout_seconds=90.0)
    if name == "hongyan_enrich_works":
        targets = [str(item) for item in (args.get("targets") or [])[:10]]
        if (args.get("images") or args.get("ocr")) and len(targets) > 3:
            raise BridgeError("TOO_MANY_TARGETS", "原图证据每批最多 3 篇，请明确选择目标。")
        comments = max(0, min(100, int(args.get("comments", 0))))
        asr_mode = args.get("asrMode") if args.get("asrMode") in ("auto", "local", "cloud") else "auto"
        return execute_command(
            "work_enrich",
            {
                "targets": targets,
                **({"sourceLinks": True} if args.get("sourceLinks") else {}),
                "comments": comments,
                "transcript": bool(args.get("transcript")),
                "asrMode": asr_mode,
                "confirmCloudAsr": bool(args.get("confirmCloudAsr")),
                **({"images": True, "ocr": bool(args.get("ocr"))} if args.get("images") or args.get("ocr") else {}),
                **({"asrQuoteId": args["asrQuoteId"]} if args.get("asrQuoteId") else {}),
            },
            slug="enrich",
            runtime_dir=runtime_dir,
            timeout_seconds=360.0,
        )
    if name == "hongyan_evidence":
        return read_run_evidence(args["runDir"], section=args.get("section", "works"), note_key=args.get("noteKey"),
                                 page=args.get("page"), at_ms=args.get("atMs"), comment_id=args.get("commentId"),
                                 contains=args.get("contains"), start_date=args.get("fromDate"), end_date=args.get("throughDate"),
                                 followers_below=args.get("followersBelow"),
                                 allow_approximate_bounds=bool(args.get("allowApproximateBounds")),
                                 require_source=args.get("requireSource", False),
                                 rank_by=args.get("rankBy"), offset=args.get("offset", 0),
                                 limit=args.get("limit", 10), workspace_only=True)
    if name == "hongyan_read_library":
        kind = str(args.get("kind") or "monitor")
        query = str(args.get("query") or "")
        limit = max(1, min(100, int(args.get("limit") or 30)))
        return execute_command("library_read", {"kind": kind, "query": query, "limit": limit, **{key: args[key] for key in ("cursor", "id") if args.get(key)}}, slug=f"library-{kind}", runtime_dir=runtime_dir, timeout_seconds=30.0)
    if name == "hongyan_resume_task":
        task_id = str(args.get("taskId") or "").strip()
        return execute_command("task_resume", {"taskId": task_id, **{key: args[key] for key in ("retryFailed", "confirmCloudAsr", "asrQuoteId") if key in args}}, slug=f"resume-{task_id[:12]}", runtime_dir=runtime_dir, timeout_seconds=240.0)
    if name == "hongyan_task_status":
        return execute_command("task_status", {"taskId": args["taskId"]}, runtime_dir=runtime_dir, timeout_seconds=20.0)
    raise BridgeError("UNKNOWN_TOOL", f"未知工具：{name}")


MCP_VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
TOOL_BY_NAME = {tool["name"]: tool for tool in TOOLS}
for tool in TOOLS:
    tool["outputSchema"] = {
        "type": "object",
        "properties": {"ok": {"type": "boolean"}, "status": {"type": "string"}},
        "required": ["ok", "status"],
    }


def validate_arguments(schema, arguments):
    if not isinstance(arguments, dict):
        raise BridgeError("INVALID_INPUT", "arguments 必须是对象")
    fields = schema["properties"]
    for key in schema.get("required", []):
        if key not in arguments:
            raise BridgeError("INVALID_INPUT", f"缺少参数 {key}")
    types = {"integer": int, "boolean": bool, "string": str, "array": list}
    for key, value in arguments.items():
        spec = fields.get(key)
        if spec is None:
            raise BridgeError("INVALID_INPUT", f"不支持参数 {key}", {"allowed": sorted(fields)})
        if type(value) is not types[spec["type"]]:
            raise BridgeError("INVALID_INPUT", f"参数 {key} 应为 {spec['type']}", {"field": key, "expectedType": spec["type"]})
        if "enum" in spec and value not in spec["enum"]:
            raise BridgeError("INVALID_INPUT", f"参数 {key} 不在支持范围", {"field": key, "allowed": list(spec["enum"])})
        if isinstance(value, list) and (not spec["minItems"] <= len(value) <= spec["maxItems"]
                                       or any(not isinstance(item, str) or not item.strip() for item in value)):
            raise BridgeError("INVALID_INPUT", f"参数 {key} 的作品数量或标识无效")
        if type(value) is int and not spec.get("minimum", value) <= value <= spec.get("maximum", value):
            raise BridgeError("INVALID_INPUT", f"参数 {key} 超出范围", {"field": key, **{bound: spec[bound] for bound in ("minimum", "maximum") if bound in spec}})


def tool_result(request_id, result, protocol):
    payload = {
        "content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}],
        "isError": not result["ok"] or not result.get("persistence", {}).get("ok", True),
    }
    if protocol in MCP_VERSIONS[:2]:
        payload["structuredContent"] = result
    return {"jsonrpc": "2.0", "id": request_id, "result": payload}


def handle_rpc(message, runtime_dir=None, state=None):
    if not isinstance(message, dict):
        return None
    if state is None:
        state = {}
    req_id = message.get("id")
    method = message.get("method")
    params = message.get("params") if isinstance(message.get("params"), dict) else {}

    if method == "notifications/initialized" or req_id is None:
        return None
    if method == "initialize":
        client_version = params.get("protocolVersion") or "2024-11-05"
        state["protocol"] = client_version if client_version in MCP_VERSIONS else MCP_VERSIONS[0]
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": state["protocol"],
                "capabilities": {"tools": {}},
                "serverInfo": SERVER_INFO,
            },
        }
    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}
    if method == "tools/list":
        modern = state.get("protocol") in MCP_VERSIONS[:2]
        tools = TOOLS if modern else [{k: v for k, v in tool.items() if k != "outputSchema"} for tool in TOOLS]
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": tools}}
    if method == "tools/call":
        name = params.get("name")
        arguments = params.get("arguments", {})
        try:
            tool = TOOL_BY_NAME.get(name) if isinstance(name, str) else None
            if tool is None:
                raise BridgeError("UNKNOWN_TOOL", "未找到请求的红研工具")
            validate_arguments(tool["inputSchema"], arguments)
            result = dispatch_tool(name, arguments, runtime_dir=runtime_dir)
        except BridgeError as exc:
            result = {"ok": False, "status": "failed", "code": exc.code, "error": exc.message, **exc.extra}
        except Exception:
            # One malformed local file must not end the connector for the rest of the session.
            result = {"ok": False, "status": "failed", "code": "INTERNAL_ERROR",
                      "error": "红研连接器处理这次调用时出错，其他工具仍可使用。",
                      "hint": "涉及补采或转录时先用 hongyan_task_status 核对原任务，不要直接重发。"}
        return tool_result(req_id, result, state.get("protocol"))
    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"Method not found: {method}"},
    }


def run_mcp_server(runtime_dir=None, stdin=None, stdout=None):
    in_stream = stdin or sys.stdin
    out_stream = stdout or sys.stdout
    state = {}
    for raw_line in in_stream:
        line = raw_line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            resp = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
        else:
            resp = handle_rpc(message, runtime_dir=runtime_dir, state=state)
        if resp is not None:
            out_stream.write(json.dumps(resp, ensure_ascii=False) + "\n")
            out_stream.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(run_mcp_server())
