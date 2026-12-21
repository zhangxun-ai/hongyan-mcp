#!/usr/bin/env python3
"""Hongyan local CLI for Codex, Claude Code, and WorkBuddy.

Talks to the running Hongyan browser extension through the local user-private
Native Messaging bridge (com.hongyan.agent), persists full datasets into
`<cwd>/.hongyan/runs/<run>/`, and prints a compact structured summary so
agents never overflow their context window.
"""
import argparse
from collections import Counter
import csv
from datetime import date, datetime, timedelta, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import secrets
import socket
import stat
import sys
import time
from urllib.parse import parse_qs, urlencode, urlsplit

try:
    from host import HELPER_VERSION, PROTOCOL_VERSION, endpoint_paths, helper_diagnostics, recv_line_json, send_line_json
except ImportError:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from host import HELPER_VERSION, PROTOCOL_VERSION, endpoint_paths, helper_diagnostics, recv_line_json, send_line_json

DEFAULT_SEARCH_LIMIT = 8
DEFAULT_SEARCH_SORT = "general"
RANKABLE_WORK_METRICS = ("likes", "collects", "comments", "shares", "views")
RESEARCH_GOALS = {
    "work_evidence": (
        "supported",
        (
            ("workIdentity", "作品编号与原帖", "当前页或指定作品"),
            ("content", "正文及任务要求的图页或口播", "原图、OCR 或带时间轴逐字稿，按实际覆盖核验"),
        ),
        "已打开页优先用 current。仅补指定作品缺失的证据，使用 evidence 回查落盘内容。",
    ),
    "content_search": (
        "supported",
        (
            ("workIdentity", "作品编号与原帖", "平台综合池采样"),
            ("publicationDate", "帖子发布日期", "作品日期证据，以上海自然日判断"),
            ("rankingMetric", "排序所需互动指标", "公开指标，保留精确度与原榜位置"),
        ),
        "从一个综合池开始。按任务条件筛选落盘样本，注明排序范围、原榜名次和数据缺口。",
    ),
    "low_follower_benchmarks": (
        "conditional",
        (
            ("publicationDate", "帖子发布日期", "作品日期证据"),
            ("followerCount", "观测时的精确粉丝数", "已加载的作者主页或作品证据，搜索卡片不足以核验"),
            ("authorHistory", "同一作者多篇作品表现", "已有公开作品样本，注明日期和有效分母"),
        ),
        "优先核对已取得的作者证据。缺粉丝数或历史样本时说明缺口，避免为了凑数批量打开陌生主页。",
    ),
    "comment_research": (
        "conditional",
        (
            ("commentSample", "与任务相关的原评论和样本量", "已加载或明确指定的评论样本"),
            ("commentContext", "评论编号、原帖、可取得的父链", "同一次评论快照"),
        ),
        "优先用当前页或已有评论。注明实际覆盖与截断，需求线索按原话和上下文核验。",
    ),
    "own_work_review": (
        "conditional",
        (
            ("publicWork", "原作品和公开互动", "当前页或指定作品"),
            ("privateAnalytics", "归因所需的曝光、点击或完播等后台指标", "由用户提供同口径后台数据"),
        ),
        "用公开证据比较作品表现。涉及归因时先核对用户提供的后台指标，缺失时只给观察和可验证假设。",
    ),
    "product_sales_trend": (
        "unsupported",
        (
            ("productId", "可核验的商品身份", "商品级数据"),
            ("listedAt", "商品实际上架时间", "商品级数据，笔记发布日期不能替代"),
            ("dailySales", "同一商品的逐日新增销量", "可比的历史销量，笔记互动不能替代"),
        ),
        "红研公开作品采集无法核验商品上架日及逐日销量。停止为这份榜单采集笔记。若用户已有商品级历史数据，可直接分析所提供的数据。",
    ),
}
PUBLICATION_TIME_ZONE_NAME = "Asia/Shanghai"
try:
    from zoneinfo import ZoneInfo
    PUBLICATION_TIME_ZONE = ZoneInfo(PUBLICATION_TIME_ZONE_NAME)
except (ImportError, KeyError):
    # The supported platforms were launched after Shanghai stopped DST.
    PUBLICATION_TIME_ZONE = timezone(timedelta(hours=8))


class BridgeError(Exception):
    def __init__(self, code, message, extra=None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.extra = extra or {}


def normalize_platform(value):
    raw = str(value or "").strip().lower()
    if raw in ("xhs", "xiaohongshu", "小红书"):
        return "xiaohongshu"
    if raw in ("dy", "douyin", "抖音"):
        return "douyin"
    raise BridgeError("INVALID_PLATFORM", "平台仅支持 xhs（小红书）或 douyin（抖音）")


def research_preflight(goal, platform=None):
    if goal not in RESEARCH_GOALS:
        raise BridgeError("INVALID_INPUT", "请指定受支持的调研目标。")
    status, requirements, next_step = RESEARCH_GOALS[goal]
    return {
        "ok": True, "action": "preflight", "goal": goal, "status": status,
        **({"platform": normalize_platform(platform)} if platform is not None else {}),
        "requirements": [
            {"field": field, "label": label, "source": source}
            for field, label, source in requirements
        ],
        "nextStep": next_step, "platformRequests": 0,
    }


def _safe_is_file(path):
    try:
        return path.is_file()
    except OSError:
        return False


def call_bridge_fs(meta, request_body, timeout_seconds):
    try:
        inbox = Path(meta.get("inbox") or "")
        outbox = Path(meta.get("outbox") or "")
        ready = inbox.is_dir() and outbox.is_dir()
    except PermissionError as exc:
        raise BridgeError(
            "BRIDGE_PERMISSION_DENIED",
            "当前运行环境或沙盒无权访问本机红研通信目录，请批准本机访问或使用 MCP 连接器重试。",
        ) from exc
    if not ready:
        raise BridgeError("BRIDGE_NOT_RUNNING", "红研浏览器连接通道未就绪，请确认红研设置中的「AI Agent 连接」已开启。")
    req_id = request_body["requestId"]
    req_file = inbox / f"{req_id}.req.json"
    res_file = outbox / f"{req_id}.res.json"
    tmp_file = inbox / f"{req_id}.tmp"
    try:
        tmp_file.write_text(json.dumps(request_body, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    except PermissionError as exc:
        raise BridgeError(
            "BRIDGE_PERMISSION_DENIED",
            "当前运行环境或沙盒无权写入本机红研通信目录，请批准本机访问或使用 MCP 连接器重试。",
        ) from exc
    try:
        os.chmod(tmp_file, 0o600)
    except OSError:
        pass
    os.replace(tmp_file, req_file)

    deadline = time.monotonic() + timeout_seconds + 10.0
    while time.monotonic() < deadline:
        if res_file.is_file():
            try:
                raw = res_file.read_text(encoding="utf-8")
            finally:
                try:
                    res_file.unlink()
                except OSError:
                    pass
            return json.loads(raw)
        time.sleep(0.05)
    try:
        if req_file.exists():
            req_file.unlink()
    except OSError:
        pass
    raise BridgeError("REQUEST_TIMEOUT", "等待红研扩展响应超时，请确认浏览器处于运行状态")


def call_bridge(action, payload=None, timeout_seconds=240.0, runtime_dir=None, required_capability=None):
    paths = endpoint_paths(runtime_dir)
    endpoint_file = paths["endpoint"]
    try:
        has_endpoint = endpoint_file.is_file()
    except PermissionError as exc:
        raise BridgeError(
            "BRIDGE_PERMISSION_DENIED",
            f"当前终端或沙盒无权访问本机红研连接目录（{paths['dir']}）。请在客户端批准对该目录的本机访问，或启用「hongyan」MCP 连接器后重试。",
            {"runtimeDir": str(paths["dir"])},
        ) from exc
    if not has_endpoint:
        raise BridgeError(
            "BRIDGE_NOT_RUNNING",
            "未检测到运行中的红研浏览器连接。请确认已打开安装红研的浏览器，并在「红研设置 → AI Agent 连接」开启连接开关。",
        )
    try:
        meta = json.loads(endpoint_file.read_text(encoding="utf-8"))
    except PermissionError as exc:
        raise BridgeError(
            "BRIDGE_PERMISSION_DENIED",
            f"当前终端或沙盒无权读取本机红研连接信息（{endpoint_file}）。请批准本机访问或改用「hongyan」MCP 连接器。",
            {"runtimeDir": str(paths["dir"])},
        ) from exc
    except Exception as exc:
        raise BridgeError("BRIDGE_ENDPOINT_INVALID", f"本机连接信息损坏：{exc}")

    if required_capability:
        hello = call_bridge("bridge_ping", timeout_seconds=5.0, runtime_dir=runtime_dir)
        if required_capability not in hello.get("extension", {}).get("capabilities", []):
            raise BridgeError("BRIDGE_UPDATE_REQUIRED", "当前红研扩展未确认支持此操作。请更新并重新连接，再继续。")
    request_body = {
        "protocolVersion": PROTOCOL_VERSION,
        "token": meta.get("token", ""),
        "requestId": secrets.token_hex(16),
        "action": action,
        "payload": payload or {},
        "timeoutSeconds": timeout_seconds,
        **({"requiredCapability": required_capability} if required_capability else {}),
    }

    transport = meta.get("transport")
    if transport == "unix":
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        target = meta.get("socket")
    elif transport == "tcp":
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        target = (meta.get("host", "127.0.0.1"), int(meta.get("port", 0)))
    else:
        raise BridgeError("BRIDGE_ENDPOINT_INVALID", "未知的本机连接协议")

    sock.settimeout(timeout_seconds + 10.0)
    try:
        sock.connect(target)
    except PermissionError:
        sock.close()
        reply = call_bridge_fs(meta, request_body, timeout_seconds)
    except OSError:
        sock.close()
        raise BridgeError(
            "BRIDGE_NOT_RUNNING",
            "红研浏览器连接当前未在线。请打开浏览器并确认红研设置中的「AI Agent 连接」已开启。",
        )
    else:
        try:
            send_line_json(sock, request_body)
            reply = recv_line_json(sock, max_bytes=16 * 1024 * 1024)
        except TimeoutError as exc:
            hint = "查询 hongyan task status latest 后再决定是否继续。不要重复提交收费请求。" if action == "work_enrich" else "请检查浏览器连接及任务状态。"
            raise BridgeError("REQUEST_TIMEOUT", "等待红研响应超时", {"hint": hint}) from exc
        except (OSError, ValueError) as exc:
            raise BridgeError("BRIDGE_RESPONSE_FAILED", "未能读取红研响应，请先查看任务是否仍在执行") from exc
        finally:
            sock.close()

    if not isinstance(reply, dict):
        raise BridgeError("BRIDGE_EMPTY_RESPONSE", "红研扩展未返回有效响应")
    return reply


def safe_slug(value, fallback="run"):
    cleaned = re.sub(r"[^\w\u4e00-\u9fff-]+", "-", str(value or "").strip()).strip("-")
    return (cleaned[:40] or fallback)


def safe_filename(value, fallback="item"):
    cleaned = re.sub(r"[^a-zA-Z0-9._-]+", "_", str(value or "").strip()).strip("_")
    return (cleaned[:80] or fallback)


def work_metric(item, key):
    metrics = item.get("metrics") or {}
    return metrics.get(key) if key in metrics else item.get(key)


def metric_value(metric):
    if isinstance(metric, (int, float)) and not isinstance(metric, bool):
        return metric if 0 <= metric < float("inf") else ""
    if not isinstance(metric, dict):
        return ""
    precision = metric.get("precision")
    if precision == "unknown":
        return ""
    value = metric.get("lowerBound") if precision in ("lower_bound", "lowerBound") else metric.get("value")
    return value if (precision in ("exact", "approximate", "approx", "lowerBound", "lower_bound")
                     and isinstance(value, (int, float)) and not isinstance(value, bool)
                     and 0 <= value < float("inf")) else ""


def metric_precision(metric):
    if metric_value(metric) == "":
        return "unknown"
    if not isinstance(metric, dict):
        return "exact"
    return {
        "exact": "exact", "approx": "approximate", "approximate": "approximate",
        "lower_bound": "lowerBound", "lowerBound": "lowerBound",
    }.get(metric.get("precision"), "unknown")


def metric_text(metric):
    if isinstance(metric, str):
        return metric
    value = metric_value(metric)
    precision = metric_precision(metric)
    if precision == "unknown":
        return ""
    if isinstance(metric, dict) and metric.get("display"):
        return str(metric["display"])
    if precision == "lowerBound":
        return f"≥{value}"
    if precision == "approximate":
        return f"约 {value}"
    return str(value)


def _numeric_metric(metric):
    val = metric_value(metric)
    return val if metric_precision(metric) != "unknown" else -1


def publication_day(value):
    raw = str(value or "").strip()
    try:
        if re.fullmatch(r"\d{10,13}", raw):
            stamp = int(raw)
            return datetime.fromtimestamp(stamp if stamp < 10**11 else stamp / 1000, PUBLICATION_TIME_ZONE).date().isoformat()
        if raw[:4] < "1000":
            return ""
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw):
            return date.fromisoformat(raw).isoformat()
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d{1,3})?)?(?:Z|[+-]\d{2}:?\d{2})", raw, re.I):
            offset = re.search(r"[+-](\d{2}):?(\d{2})$", raw)
            if offset and (int(offset[1]) > 23 or int(offset[2]) > 59):
                return ""
            value = raw[:-1] + "+00:00" if raw[-1:].upper() == "Z" else re.sub(r"([+-]\d{2})(\d{2})$", r"\1:\2", raw)
            parsed = datetime.fromisoformat(value)
            return parsed.astimezone(PUBLICATION_TIME_ZONE).date().isoformat()
    except (ValueError, OverflowError, OSError):
        pass
    return ""


def work_publication_date(item):
    if item.get("publishedDateStatus") in ("date_conflict", "future", "unknown"):
        return "", item["publishedDateStatus"]
    if "publishedDate" in item:
        day = publication_day(item.get("publishedDate"))
        return day, (item.get("publishedDateStatus") or "single_source") if day else "unknown"
    # Read legacy receipts without interpreting the first ten characters of an instant as a local day.
    raw = item.get("publishedAt")
    day = publication_day(raw)
    return day, ("historical_day" if str(raw).strip() == day else "historical_timestamp") if day else "unknown"


def work_publication_text(item):
    day, status = work_publication_date(item)
    message = {
        "date_conflict": "日期冲突（不用于严格日期筛选）",
        "future": "发布日期晚于采集时刻",
    }.get(status)
    if message:
        return message
    if status == "historical_day":
        return f"{day}（历史日期，来源精度无法复核）"
    return day or "日期未知"


def _engagement_key(item, primary="likes"):
    m_primary = work_metric(item, primary)
    return (
        _numeric_metric(m_primary),
        _numeric_metric(work_metric(item, "comments")),
        _numeric_metric(work_metric(item, "likes")),
        work_publication_date(item)[0],
    )


def sort_works_by_engagement(works, primary="likes"):
    return sorted(list(works), key=lambda w: _engagement_key(w, primary=primary), reverse=True)


def compact_work_entry(item):
    likes_m = work_metric(item, "likes")
    collects_m = work_metric(item, "collects")
    comments_m = work_metric(item, "comments")
    body = str(item.get("body") or item.get("desc") or "").strip().replace("\n", " ")
    duration = item.get("videoDurationSeconds") or item.get("audioDurationSeconds") or item.get("videoDuration") or item.get("durationSeconds")
    published_day, date_status = work_publication_date(item)
    entry = {
        "noteKey": item.get("noteKey") or item.get("id") or "",
        "title": str(item.get("title") or "")[:80],
        "authorName": item.get("authorName") or "",
        "authorId": item.get("authorId") or "",
        "authorUrl": item.get("authorUrl") or "",
        "type": item.get("type") or "",
        "publishedAt": item.get("publishedAt") or "",
        "publishedDate": published_day,
        "publishedDateStatus": date_status,
        "likes": metric_text(likes_m),
        "likesPrecision": metric_precision(likes_m),
        "collects": metric_text(collects_m),
        "collectsPrecision": metric_precision(collects_m),
        "comments": metric_text(comments_m),
        "commentsPrecision": metric_precision(comments_m),
        "hasTranscript": bool((item.get("transcript") or {}).get("text")),
        "commentSampleCount": len(item.get("commentItems") or []),
        "sourceUrl": report_work_links(item)[0],
    }
    if is_xhs_work(item):
        entry.update(xhs_report_fields(item))
    if date_status == "date_conflict" and item.get("publicationEvidence"):
        entry["publicationEvidence"] = item["publicationEvidence"]
    follower_metric = (item.get("authorProfile") or {}).get("followerMetric")
    if isinstance(follower_metric, dict):
        entry["followerMetric"] = follower_metric
    views = work_metric(item, "views")
    shares = work_metric(item, "shares")
    entry.update(views=metric_text(views), viewsPrecision=metric_precision(views),
                 shares=metric_text(shares), sharesPrecision=metric_precision(shares))
    if isinstance(views, dict) and views.get("reason"):
        entry["viewsUnknownReason"] = views["reason"]
    if (coverage := image_coverage(item)) is not None:
        entry["imageCoverage"] = coverage
    if (coverage := comment_coverage(item)) is not None:
        entry["commentCoverage"] = coverage
    for field in ("sourcePools", "generalRank", "topRank"):
        if field in item:
            entry[field] = item[field]
    if isinstance(duration, (int, float)) and duration > 0:
        entry["durationSec"] = round(float(duration), 1)
    if body:
        entry["snippet"] = body[:100]
    return entry


def build_dual_work_views(works, likes_limit=8, alt_limit=5):
    by_likes = sort_works_by_engagement(works, primary="likes")[:likes_limit]
    seen = {w.get("noteKey") or w.get("id") for w in by_likes}
    remaining = [w for w in works if (w.get("noteKey") or w.get("id")) not in seen]
    by_comments_or_recent = sorted(
        remaining,
        key=lambda w: (
            _numeric_metric(work_metric(w, "comments")),
            work_publication_date(w)[0],
            _numeric_metric(work_metric(w, "likes")),
        ),
        reverse=True,
    )[:alt_limit]
    return {
        "likesRankingBasis": "visible_magnitude",
        "topByLikes": [compact_work_entry(w) for w in by_likes],
        "topByCommentsOrRecent": [compact_work_entry(w) for w in by_comments_or_recent],
    }


def merge_transcript_paragraphs(segments, fallback_text="", target_chars=260, max_span_sec=60):
    if not segments:
        return str(fallback_text or "").strip()
    paragraphs = []
    buf = []
    buf_len = 0
    para_start_ms = None
    for seg in segments:
        text = str(seg.get("text") or "").strip()
        if not text:
            continue
        start_ms = int(seg.get("startMs") or 0)
        if para_start_ms is None:
            para_start_ms = start_ms
        buf.append(text)
        buf_len += len(text)
        elapsed_sec = (start_ms - para_start_ms) / 1000.0
        ends_sentence = text[-1] in "。！？.!?"
        if (buf_len >= target_chars and ends_sentence) or buf_len >= target_chars + 120 or elapsed_sec >= max_span_sec:
            mins, secs = divmod(para_start_ms // 1000, 60)
            paragraphs.append(f"`[{mins:02d}:{secs:02d}]` " + " ".join(buf))
            buf = []
            buf_len = 0
            para_start_ms = None
    if buf and para_start_ms is not None:
        mins, secs = divmod(para_start_ms // 1000, 60)
        paragraphs.append(f"`[{mins:02d}:{secs:02d}]` " + " ".join(buf))
    return "\n\n".join(paragraphs) if paragraphs else str(fallback_text or "").strip()


def is_cover_only_card(item):
    """A list or profile card carries the cover, not the work's own image pages."""
    images = item.get("imageUrls") or []
    return (len(images) <= 1 and (not images or images[0] == item.get("coverUrl"))
            and not str(item.get("body") or item.get("desc") or "").strip()
            and not item.get("imageEvidence") and not item.get("imagePageCount")
            and "commentCoverage" not in item and not item.get("transcript"))


def image_coverage(item):
    if item.get("type") == "video":
        return None
    evidence = item.get("imageEvidence")
    if evidence and evidence.get("status") != "not_applicable":
        pages = evidence.get("pages") or []
        return {
            "total": evidence.get("total"),
            "state": evidence.get("status"),
            "saved": sum(p.get("status") == "saved" for p in pages),
            "read": 0,
            "ocrRequested": evidence.get("ocr") is True,
            "ocrRead": sum(p.get("status") == "saved" and (p.get("ocr") or {}).get("status") == "complete" for p in pages),
            "ocrEmpty": sum(p.get("status") == "saved" and (p.get("ocr") or {}).get("status") == "empty" for p in pages),
            **({"code": evidence["code"]} if evidence.get("code") else {}),
        }
    images = item.get("imageUrls") or []
    if images and is_cover_only_card(item):
        return {"total": None, "read": 0, "state": "cover_only"}
    return {
        "total": len(images) or None,
        "read": 0,
        "state": "unread" if images else "unknown",
    }


def comment_coverage(item):
    coverage = item.get("commentCoverage") or {}
    reason = coverage.get("reason") or item.get("commentReason")
    if not coverage and not reason and "commentItems" not in item:
        return None
    return {
        "requested": coverage.get("requested"),
        "retrieved": len(item.get("commentItems") or []),
        "available": coverage.get("available", work_metric(item, "comments")),
        "reason": reason,
        "stopReason": coverage.get("stopReason"),
        **({"source": coverage["source"]} if coverage.get("source") else {}),
        **({"checkpoint": coverage["checkpoint"]} if isinstance(coverage.get("checkpoint"), dict) else {}),
        **({"backgroundAttempt": coverage["backgroundAttempt"]} if isinstance(coverage.get("backgroundAttempt"), dict) else {}),
        **({"hint": coverage["hint"]} if isinstance(coverage.get("hint"), str) and coverage["hint"] else {}),
    }


def describe_comments(coverage):
    checkpoint = coverage.get("checkpoint", {})
    interrupted = ""
    if checkpoint.get("possiblyIncomplete"):
        interrupted = f" · 中断前已见 {checkpoint.get('seen', '未知')} · 最后确认 {checkpoint.get('saved', '未知')} · 尾部可能未传回"
    requested = coverage["requested"]
    head = (f"当前页已加载 {coverage['retrieved']}" if coverage.get("source") == "loaded_page" and not requested
            else f"请求 {requested if requested is not None else '未知'} · 实取 {coverage['retrieved']}")
    return (
        head + f" · 平台显示 {metric_text(coverage['available']) or '未知'}"
        + (f" · {coverage['reason'] or coverage['stopReason']}" if coverage['reason'] or coverage['stopReason'] else "")
        + interrupted
        + (f" · 建议：{coverage['hint']}" if coverage.get("hint") else "")
    )


def image_evidence_lines(item, prefix=""):
    coverage = image_coverage(item)
    if not coverage or "saved" not in coverage:
        return []
    total = coverage["total"] or "未知"
    lines = [f"已保存 {coverage['saved']}/{total} 页平台配图，内容可逐页核对。"]
    if coverage["ocrRequested"]:
        lines.append(f"Apple Vision 本地识别：{coverage['ocrRead']} 页有文字，{coverage['ocrEmpty']} 页未识别出文字。")
    lines.append("")
    for page in item["imageEvidence"]["pages"]:
        if page.get("status") == "saved":
            lines.append(f"- 第 {page['index']} 页 · [本地图片]({prefix}{page['path']})")
        else:
            lines.append(f"- 第 {page['index']} 页 · 未保存")
        page_ocr = page.get("ocr") or {}
        if page_ocr.get("status") == "complete" and page_ocr.get("text"):
            lines.extend(["", *(f"> {line}" for line in page_ocr["text"].splitlines()), ""])
        elif page_ocr.get("status") == "failed":
            lines.append("  - 本地识别失败，请以图片为准。")
    return lines


IMAGE_EVIDENCE_CODES = {
    "image_sources_unconfirmed": "页面未提供可核对页序的配图地址",
    "image_page_limit": "达到本次保存页数上限",
    "image_evidence_budget": "达到本次保存容量上限",
    "image_evidence_timeout": "图片处理超时",
    "ocr_version_mismatch": "本地图片助手需要更新",
    "ocr_host_not_found": "当前浏览器未连接本地图片助手",
    "image_asset_not_saved": "部分图片在本地交接时未能完成校验或写入",
    "image_rate_limited": "图片服务限制访问",
}


def detect_work_gaps(works):
    gaps = []
    for item in works:
        key = item.get("noteKey") or item.get("id") or ""
        title = (item.get("title") or "未命名")[:30]
        _, date_status = work_publication_date(item)
        if date_status in ("date_conflict", "future"):
            gaps.append({"noteKey": key, "kind": date_status, "detail": f"《{title}》{work_publication_text(item)}，请核对作品明细。"})
        body = str(item.get("body") or item.get("desc") or "").strip()
        images = image_coverage(item)
        if images and "saved" in images:
            if images["state"] != "complete":
                reason = IMAGE_EVIDENCE_CODES.get(images.get("code"), "部分原图或文字未取得")
                gaps.append({"noteKey": key, "kind": "image_evidence_incomplete",
                             "detail": f"《{title}》已保存 {images['saved']}/{images['total'] or '未知'} 页 · {reason}"})
        elif images and images["total"]:
            gaps.append({"noteKey": key, "kind": "image_only_note" if len(body) < 20 else "image_pages_unread",
                         "detail": f"《{title}》已知 {images['total']} 张配图均未读，图中内容尚未核对"})
        coverage = comment_coverage(item)
        if coverage:
            retrieved = coverage["retrieved"]
            total = _numeric_metric(coverage["available"])
            requested = coverage["requested"]
            stop = coverage["stopReason"]
            background = "后台" in (coverage["reason"] or "") or stop == "visibility_required"
            satisfied = isinstance(requested, int) and requested > 0 and retrieved >= requested
            if not satisfied and (requested not in (None, 0) or background or retrieved > 0) and (
                background or total > retrieved or (requested is not None and retrieved < requested and total < 0 and stop not in ("end_reached", "platform_zero"))
            ):
                gaps.append({
                    "noteKey": key,
                    "kind": "comments_truncated_bg" if background else "comments_sample_only",
                    "detail": f"《{title}》" + describe_comments(coverage),
                })
        tr = item.get("transcript") or {}
        if tr.get("status") == "unavailable":
            gaps.append({
                "noteKey": key,
                "kind": "transcript_unavailable",
                "detail": f"《{title}》未取得逐字稿：{tr.get('error') or '未知原因'}",
            })
    return gaps


def is_author_comment(comment):
    return bool(comment.get("isAuthor") or comment.get("authorRole") == "author" or comment.get("role") in ("作者", "author"))


def format_comment(index, comment, positions, shown_positions):
    author = comment.get("authorName") or comment.get("author") or comment.get("userName") or "匿名"
    tags = ["[作者]"] if is_author_comment(comment) else []
    if comment.get("isPinned"):
        tags.append("[置顶]")
    meta = []
    for key, label in (("id", "评论 ID"), ("publishedAt", "时间")):
        if comment.get(key):
            meta.append(f"{label} {comment[key]}")
    parent = comment.get("parentId")
    if parent:
        position = positions.get(str(parent))
        if position is None:
            meta.append(f"父评论 {parent} 未取到")
        elif position not in shown_positions:
            meta.append(f"回复样本 #{position}（见完整明细）")
        else:
            meta.append(f"回复样本 #{position}")
    root = comment.get("rootId")
    if root and root != parent:
        position = positions.get(str(root))
        meta.append(f"讨论串起始样本 #{position}" if position else f"讨论串起始评论 {root} 未取到")
    likes = metric_text(comment.get("likeMetric") or comment.get("likes"))
    if likes:
        meta.append(f"{likes} 赞")
    text = " ".join(str(comment.get("text") or comment.get("content") or "").split())
    context = " ".join(str(comment.get("context") or "").split())
    suffix = "（" + " · ".join(meta) + "）" if meta else ""
    line = f"- 样本 #{index} {' '.join(tags)} **{author}**{suffix}：{text}"
    return line + (f" · 上下文：{context}" if context else "")


def comment_lines(comments, limit=None, selection=None):
    indexed = list(enumerate(comments, 1))
    positions = {str(c["id"]): i for i, c in indexed if c.get("id")}
    if selection is not None:
        by_id = {str(comment.get("id") or comment.get("commentId") or f"sample:{i}"): (i, comment)
                 for i, comment in indexed}
        indexed = [by_id[ref["id"]] for ref in selection if ref.get("id") in by_id][:limit]
    elif limit is not None:
        indexed.sort(
            key=lambda pair: (is_author_comment(pair[1]) or bool(pair[1].get("isPinned")), _numeric_metric(pair[1].get("likeMetric") or pair[1].get("likes"))),
            reverse=True,
        )
        indexed = indexed[:limit]
    shown_positions = {i for i, _ in indexed}
    return [format_comment(i, comment, positions, shown_positions) for i, comment in indexed]


def describe_asr(asr):
    parts = [
        f"通道 `{asr.get('effectiveMode', '')}`",
        f"服务 `{asr.get('provider', '')}`",
        f"缓存 {asr.get('cachedCount', 0)}",
        f"新增 {asr.get('transcribedCount', 0)}",
    ]
    seconds = asr.get("creditsUsedSeconds")
    estimate = asr.get("estimatedCreditsMinutes")
    if asr.get("provider") == "hongyan_official" or (estimate or 0) > 0 or (seconds or 0) > 0:
        if estimate is not None:
            parts.append(f"预计 {estimate:g} 积分")
        if seconds is not None:
            parts.append(f"已确认扣除 {seconds:g} 秒（{seconds / 60:.4g} 积分）")
        elif asr.get("creditsUsedMinutes") is not None:
            parts.append(f"已扣 {asr['creditsUsedMinutes']:g} 积分")
        else:
            parts.append("实际扣除积分未知")
        if asr.get("creditsRemainingMinutes") is not None:
            parts.append(f"单笔结算回执余额 {asr['creditsRemainingMinutes']:g} 积分")
    if (asr.get("estimatedYuan") or 0) > 0:
        parts.append(f"预估 ¥{asr['estimatedYuan']:.4f}")
    if asr.get("creditsPending"):
        parts.append(f"{asr['creditsPending']} 笔待核账")
    for key, label in (("creditsReservedSeconds", "冻结"), ("creditsRefundedSeconds", "退回")):
        if asr.get(key) is not None:
            parts.append(f"{label} {asr[key]:g} 秒")
    return " · ".join(parts)


def receipt_lines(receipt):
    lines = [f"- 状态：{receipt['status']}"]
    if browser := receipt.get("browserActivity"):
        lines.append(f"- 本次标签页 · 新开 {browser['createdTabs']} · 读取已有 {browser['reusedTabs']}"
                     f" · 新开页已关闭 {browser['closedCreatedTabs']} · 仍打开 {browser['openCreatedTabs']}"
                     f" · 状态未确认 {browser['unverifiedCreatedTabs']}")
    if receipt.get("taskId"):
        lines.append(f"- 任务：`{receipt['taskId']}`")
    if receipt.get("error"):
        lines.append(f"- 提示：{receipt.get('code', '')} {receipt['error']}")
    if receipt.get("retryAt"):
        lines.append(f"- 最早可再次尝试：{receipt['retryAt']}")
    if receipt.get("riskPersistence") == "failed":
        lines.append("- 冷静期未能持久保存，请保留回执并暂停在线读取。")
    coverage = receipt.get("coverage")
    if coverage:
        if "detailSucceeded" in coverage:
            lines.append(f"- 原目标 {coverage['requested']} 篇 · 详情成功 {coverage['detailSucceeded']} · 详情失败 {coverage['detailFailed']} · 待处理 {coverage['pending']}")
            if coverage["commentRequested"]:
                lines.append(f"- 评论覆盖：请求 {coverage['commentRequested']} 篇 · 部分 {coverage['commentPartial']} · 未知 {coverage['commentUnknown']}")
            if coverage["transcriptRequested"] or coverage["transcriptUnknown"]:
                lines.append(f"- 转录覆盖：已确认视频 {coverage['transcriptRequested']} 篇 · 有缺口 {coverage['transcriptPartial']} · 待处理 {coverage['transcriptPending']} · 未知 {coverage['transcriptUnknown']}")
        else:
            lines.append(f"- 原目标 {coverage['requested']} 篇 · 已取得作品 {coverage['withWorks']} · 失败或有缺口 {coverage['failed']} · 待处理 {coverage['pending']}")
    for failure in receipt.get("failures", []):
        lines.append(f"- 未完成 `{failure.get('target', '')}`：{failure.get('error', '')}")
    return lines


def work_link_markdown(item):
    share, fallback = report_work_links(item)
    link = f" · [原作品]({share})" if share and not is_xhs_work(item) else ""
    if source_link_status(item, share) in ("public_share_verified", "public_share_session"):
        return f" · [查看原帖]({share})"
    recovery = f" · [在小红书查找]({fallback})" if fallback else ""
    search = title_search_url(item)
    if search and search != fallback:
        recovery += f" · [按标题搜索]({search})"
    return link + recovery


def render_digest_markdown(action, data, works, gaps, receipt):
    lines = [f"# 红研 Agent 速读摘要 · {action}", "", *receipt_lines(receipt)]
    lines.append(f"- 本文含明细 {len(works)} / 已取得作品 {len(data['works'])} 篇")
    asr = data.get("asrSummary") if isinstance(data.get("asrSummary"), dict) else None
    for previous in data.get("previousAsrSummaries", []):
        lines.append("- 已完成阶段：" + describe_asr(previous))
    if asr:
        lines.append("- 转录执行：" + describe_asr(asr))
    if gaps:
        lines.append("")
        lines.append("## 信息缺口提醒 (gaps)")
        lines.append("")
        for g in gaps:
            lines.append(f"- `{g['kind']}` `{g['noteKey']}`：{g['detail']}")
    lines.append("")
    for idx, item in enumerate(works, 1):
        key = item.get("noteKey") or item.get("id") or ""
        title = item.get("title") or "未命名作品"
        pub = work_publication_text(item)
        likes = metric_text(work_metric(item, "likes")) or "未知"
        collects = metric_text(work_metric(item, "collects")) or "未知"
        comments_cnt = metric_text(work_metric(item, "comments")) or "未知"
        lines.append(f"## {idx}. {title}")
        lines.append("")
        if is_xhs_work(item):
            lines.append(f"- 作者：{item.get('authorName') or '未知'}{work_link_markdown(item)}")
        lines.append(f"- 标识：`{key}` · 平台：{item.get('platform', '')} · 发布：{pub} · 赞 {likes} · 藏 {collects} · 评 {comments_cnt}")
        body = str(item.get("body") or item.get("desc") or "").strip()
        if body:
            lines.extend(["", "**正文**：" + body])
        image_lines = image_evidence_lines(item)
        if image_lines:
            lines.extend(["", "**配图证据**", "", *image_lines])
        tr = item.get("transcript") or {}
        if tr.get("text"):
            merged = merge_transcript_paragraphs(tr.get("segments") or [], tr.get("text"))
            lines.extend(["", f"**视频逐字稿**（来源：{tr.get('source') or tr.get('model') or '未知'}）：", "", merged])
        elif tr.get("status") == "unavailable":
            lines.extend(["", f"**视频逐字稿缺失**：{tr.get('error') or '未知原因'}"])
        comment_items = item.get("commentItems") or []
        coverage = comment_coverage(item)
        if coverage:
            lines.extend(["", "**评论覆盖**：" + describe_comments(coverage)])
        if comment_items:
            shown = comment_lines(comment_items, limit=20, selection=(item.get("commentEvidence") or {}).get("selection"))
            if shown:
                lines.extend(["", f"**评论摘录（显示 {len(shown)} / 实取 {len(comment_items)} 条，编号对应完整样本）**：", *shown])
            else:
                lines.extend(["", "已取样，但没有适合摘要的评论。可查阅完整样本。"])
        lines.append("")
    return "\n".join(lines)


def write_works_csv(path, works):
    fields = [
        "platform", "noteKey", "id", "type", "title", "authorName", "authorId",
        "publishedAt", "likes", "likesPrecision", "collects", "collectsPrecision",
        "comments", "commentsPrecision", "shares", "sharesPrecision",
        "sourceUrl", "sourceFallbackUrl", "sourceSearchUrl", "sourceLinkStatus", "sourceVerifiedAt", "hasTranscript", "commentSampleCount",
        "publishedDate", "publishedDateStatus", "publicationTimeZone", "publicationEvidence",
    ]
    with open(path, "w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for item in works:
            published_day, date_status = work_publication_date(item)
            share, fallback = report_work_links(item)
            writer.writerow({
                "platform": item.get("platform", ""),
                "noteKey": item.get("noteKey", ""),
                "id": item.get("id", ""),
                "type": item.get("type", ""),
                "title": item.get("title", ""),
                "authorName": item.get("authorName", ""),
                "authorId": item.get("authorId", ""),
                "publishedAt": item.get("publishedAt", ""),
                "likes": metric_value(work_metric(item, "likes")),
                "likesPrecision": metric_precision(work_metric(item, "likes")),
                "collects": metric_value(work_metric(item, "collects")),
                "collectsPrecision": metric_precision(work_metric(item, "collects")),
                "comments": metric_value(work_metric(item, "comments")),
                "commentsPrecision": metric_precision(work_metric(item, "comments")),
                "shares": metric_value(work_metric(item, "shares")),
                "sharesPrecision": metric_precision(work_metric(item, "shares")),
                "sourceUrl": share,
                "sourceFallbackUrl": fallback,
                "sourceLinkStatus": source_link_status(item, share),
                "sourceSearchUrl": title_search_url(item),
                "sourceVerifiedAt": item.get("sourceVerifiedAt", "") if source_link_status(item, share) == "public_share_verified" else "",
                "hasTranscript": "yes" if item.get("transcript", {}).get("text") else "no",
                "commentSampleCount": len(item.get("commentItems") or []),
                "publishedDate": published_day,
                "publishedDateStatus": date_status,
                "publicationTimeZone": PUBLICATION_TIME_ZONE_NAME,
                "publicationEvidence": json.dumps(item.get("publicationEvidence") or [], ensure_ascii=False),
            })


def render_work_markdown(item):
    lines = [f"# {item.get('title') or '未命名作品'}", ""]
    metrics = item.get("metrics") or {}
    lines.append(f"- 平台：{item.get('platform', '')}")
    lines.append(f"- 作品标识：`{item.get('noteKey') or item.get('id') or ''}`")
    if item.get("authorName"):
        lines.append(f"- 作者：{item.get('authorName')} (`{item.get('authorId', '')}`)")
    lines.append(f"- 发布日期（上海）：{work_publication_text(item)}")
    for row in item.get("publicationEvidence") or []:
        source = {"search":"搜索原榜", "detail":"作品详情", "search_page":"当前搜索页"}.get(row.get("source"), "页面快照")
        kind = "编辑时间" if row.get("kind") == "edited" else "发布时间"
        run = f" · 搜索编号 {row['searchRunId']}" if row.get("searchRunId") else ""
        lines.append(
            f"- 日期依据：{source} · {kind} · 原值 {row.get('raw') or '未知'}"
            f" · 上海日 {row.get('date') or '未知'} · 观察时刻 {row.get('observedAt') or '未知'}{run}"
        )
    share, fallback = report_work_links(item)
    if share:
        status = source_link_status(item, share)
        label = "官方分享链接（交付前需验证）" if is_xhs_work(item) else "原作品链接"
        if status == "public_share_verified":
            label = f"原帖（{item['sourceVerifiedAt']} 在本机核验）"
        elif status == "public_share_session":
            label = f"原帖（{item['sourceObservedAt']} 当次实时获取）"
        lines.append(f"- {label}：{share}")
    if fallback:
        lines.append(f"- [在小红书查找作品]({fallback})")
        search = title_search_url(item)
        if search and search != fallback:
            lines.append(f"- [按标题搜索]({search})")
    followers = (item.get("authorProfile") or {}).get("followerMetric")
    if isinstance(followers, dict) and metric_text(followers):
        lines.append(f"- 作者粉丝（观测时）：{metric_text(followers)} · {followers.get('observedAt') or '时间未记录'}")
    metric_parts = []
    for key, label in (("likes", "点赞"), ("collects", "收藏"), ("comments", "评论"), ("shares", "分享")):
        m = metrics.get(key)
        text = metric_text(m)
        if text:
            prec = metric_precision(m)
            metric_parts.append(f"{label} {text} ({prec})")
    if metric_parts:
        lines.append("- 互动指标：" + " · ".join(metric_parts))
    lines.append("")

    body = str(item.get("body") or item.get("desc") or "").strip()
    if body:
        lines.extend(["## 正文", "", body, ""])

    images = item.get("imageUrls") or []
    image_lines = image_evidence_lines(item, prefix="../")
    if image_lines:
        lines.extend(["## 配图证据", "", *image_lines, ""])
    elif images:
        lines.append("## 图片链接（已有地址，图页未读）")
        lines.append("")
        for idx, url in enumerate(images, 1):
            lines.append(f"{idx}. {url}")
        lines.append("")

    transcript = item.get("transcript") or {}
    if transcript.get("text"):
        lines.append("## 视频逐字稿")
        lines.append("")
        if transcript.get("model"):
            lines.append(f"> 转录来源：{transcript.get('source') or transcript.get('model')}")
            lines.append("")
        segments = transcript.get("segments") or []
        if segments:
            for seg in segments:
                start_ms = int(seg.get("startMs") or 0)
                mins, secs = divmod(start_ms // 1000, 60)
                lines.append(f"- `[{mins:02d}:{secs:02d}]` {seg.get('text', '')} （{start_ms} ms）")
        else:
            lines.append(transcript["text"])
        lines.append("")

    coverage = comment_coverage(item)
    if coverage:
        lines.extend(["## 评论覆盖", "", describe_comments(coverage), ""])
    comments = item.get("commentItems") or []
    if comments:
        lines.extend([f"## 评论样本（实取 {len(comments)} 条）", "", *comment_lines(comments), ""])
    return "\n".join(lines)


def materialize_image_evidence(works, base, receipt):
    staging = Path.home() / "Library/Caches/Hongyan/ocr/evidence-v1"
    media = base / "media"
    file_flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    saved = 0
    for work in works:
        evidence = work.get("imageEvidence") or {}
        if not evidence or evidence.get("status") == "not_applicable":
            continue
        note_key = work.get("noteKey") or ""
        folder = media / safe_filename(note_key)
        pages = evidence.get("pages") or []
        indexes = set()
        for page in pages:
            if page.get("status") != "staged":
                continue
            page.pop("path", None)
            digest, ext, size, index = (page.get(key) for key in ("sha256", "ext", "bytes", "index"))
            try:
                if (not re.fullmatch(r"xhs:[0-9a-f]{24}", note_key)
                        or type(index) is not int or not 1 <= index <= 18 or index in indexes
                        or not re.fullmatch(r"[0-9a-f]{64}", digest or "")
                        or ext not in ("jpg", "png", "webp", "gif", "avif", "heic")
                        or type(size) is not int or not 1 <= size <= 12 * 1024 * 1024
                        or staging.is_symlink() or media.is_symlink() or folder.is_symlink()):
                    raise ValueError("invalid image evidence")
                indexes.add(index)
                with os.fdopen(os.open(staging / f"{digest}.{ext}", file_flags), "rb") as source:
                    info = os.fstat(source.fileno())
                    if not stat.S_ISREG(info.st_mode) or size != info.st_size:
                        raise ValueError("invalid staged image size")
                    content = source.read(size + 1)
                if len(content) != size or hashlib.sha256(content).hexdigest() != digest:
                    raise ValueError("invalid staged image checksum")
                folder.mkdir(parents=True, mode=0o700, exist_ok=True)
                target = folder / f"page-{index:04d}.{ext}"
                with target.open("xb") as output:
                    output.write(content)
                page.update(status="saved", path=target.relative_to(base).as_posix())
                saved += 1
            except (OSError, TypeError, ValueError):
                page.update(status="unavailable", code="image_asset_not_saved")
                evidence["code"] = "image_asset_not_saved"
        present = [page for page in pages if page.get("status") == "saved"]
        ocr_ok = not evidence.get("ocr") or all((p.get("ocr") or {}).get("status") in ("complete", "empty") for p in present)
        if present and len(present) == evidence.get("total") and ocr_ok:
            evidence["status"] = "complete"
        else:
            evidence["status"] = "partial" if present else "unavailable"
            if receipt["status"] == "complete":
                receipt["status"] = "partial"
    return saved


def _attach_profile_followers(works, profile):
    if not isinstance(works, list) or not isinstance(profile, dict):
        return works
    follower_metric = profile.get("followerMetric")
    if not isinstance(follower_metric, dict):
        return works
    profile_author_id = str(profile.get("authorId") or "")
    for work in works:
        if not isinstance(work, dict):
            continue
        existing = (work.get("authorProfile") or {}).get("followerMetric")
        if isinstance(existing, dict) and metric_precision(existing) != "unknown":
            continue
        work_author_id = str(work.get("authorId") or "")
        if profile_author_id and work_author_id and work_author_id != profile_author_id:
            continue
        author_profile = dict(work.get("authorProfile") or {})
        author_profile["followerMetric"] = dict(follower_metric)
        work["authorProfile"] = author_profile
    return works


def _sanitize_library_links(value):
    if isinstance(value, list):
        return [_sanitize_library_links(item) for item in value]
    if isinstance(value, dict):
        raw_link = value.get("sourceUrl") or value.get("url")
        if raw_link and (is_xhs_work(value) or re.match(r"^https://(?:www\.)?xiaohongshu\.com/(?:explore/|discovery/item/|search_result/)", str(raw_link))):
            value = portable_work({**value, "platform": "xiaohongshu"})
        return {key: _sanitize_library_links(item) for key, item in value.items()}
    return value


def _sanitize_library_value(value):
    if isinstance(value, str):
        if value.startswith("data:image/") and ";base64," in value[:64] and len(value) > 256:
            return "[base64_image_omitted; see library.json]"
        return value
    if isinstance(value, list):
        return [_sanitize_library_value(item) for item in value]
    if isinstance(value, dict):
        raw_link = value.get("sourceUrl") or value.get("url")
        if raw_link and (is_xhs_work(value) or re.match(r"^https://(?:www\.)?xiaohongshu\.com/(?:explore/|discovery/item/|search_result/)", str(raw_link))):
            value = portable_work({**value, "platform": "xiaohongshu"})
        cleaned = {}
        for key, item in value.items():
            if key == "evidence" and isinstance(item, list) and len(item) > 12:
                cleaned["evidence"] = [_sanitize_library_value(row) for row in item[:12]]
                cleaned["evidenceCount"] = len(item)
                cleaned["evidenceTruncated"] = True
            elif key == "markdown" and isinstance(item, str) and len(item) > 1200:
                cleaned["markdownExcerpt"] = item[:600]
                cleaned["markdownChars"] = len(item)
                cleaned["markdownTruncated"] = True
            else:
                cleaned[key] = _sanitize_library_value(item)
        return cleaned
    return value


def _compact_library_preview(items, limit=10):
    return [_sanitize_library_value(item) for item in items[:limit]]


def persist_run(action, slug, data, receipt, out_dir=None):
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    parent = Path(out_dir).expanduser().resolve() if out_dir else Path.cwd() / ".hongyan" / "runs"
    parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    base = parent / f"{stamp}-{action}-{safe_slug(slug)}-{secrets.token_hex(8)}"
    # A reused output directory gets a separate receipt.
    if out_dir and not any(parent.iterdir()):
        reservation = parent / ".hongyan-writing"
        try:
            reservation.mkdir(mode=0o700)
        except FileExistsError:
            pass
        else:
            if list(parent.iterdir()) == [reservation]:
                base = parent
            else:
                reservation.rmdir()
    if base != parent:
        base.mkdir(mode=0o700)
    files = {}

    works = data.get("works") if isinstance(data.get("works"), list) else []
    if works:
        if action == "author_overview":
            _attach_profile_followers(works, data.get("profile"))
        if materialize_image_evidence(works, base, receipt):
            files["mediaDir"] = str(base / "media")
        works = [portable_work(w) for w in works]
        data = {**data, "works": works}
        works_json = base / "works.json"
        works_json.write_text(json.dumps(works, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        files["worksJson"] = str(works_json)

        works_csv = base / "works.csv"
        write_works_csv(works_csv, works)
        files["worksCsv"] = str(works_csv)

        detail_works = [
            w for w in works
            if w.get("body") or (w.get("imageUrls") and not is_cover_only_card(w)) or w.get("imageEvidence")
            or comment_coverage(w) is not None or w.get("transcript")
        ]
        if detail_works:
            details_dir = base / "details"
            details_dir.mkdir(exist_ok=True, mode=0o700)
            detail_files = []
            for item in detail_works:
                name = safe_filename(item.get("noteKey") or item.get("id") or "work") + ".md"
                target = details_dir / name
                target.write_text(render_work_markdown(item), encoding="utf-8")
                detail_files.append(str(target))
            files["detailsDir"] = str(details_dir)
            files["detailFiles"] = detail_files

            gaps = detect_work_gaps(detail_works)
            digest_path = base / "digest.md"
            digest_path.write_text(render_digest_markdown(action, data, detail_works, gaps, receipt) + "\n", encoding="utf-8")
            files["digestMd"] = str(digest_path)

    suggestions = data.get("suggestions") if isinstance(data.get("suggestions"), list) else None
    if suggestions is not None:
        sugg_path = base / "suggestions.json"
        sugg_path.write_text(json.dumps(suggestions, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        files["suggestionsJson"] = str(sugg_path)

    library_items = data.get("items") if isinstance(data.get("items"), list) else None
    if library_items is not None:
        safe_lib = _sanitize_library_links(data)
        data = safe_lib
        library_items = data.get("items") if isinstance(data.get("items"), list) else []
        lib_path = base / "library.json"
        lib_path.write_text(json.dumps(safe_lib, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        files["libraryJson"] = str(lib_path)
        detail_md_items = [
            entry for entry in library_items
            if isinstance(entry, dict) and isinstance(entry.get("markdown"), str) and entry["markdown"].strip()
        ]
        if detail_md_items:
            details_dir = base / "details"
            details_dir.mkdir(exist_ok=True, mode=0o700)
            detail_files = list(files.get("detailFiles") or [])
            for idx, entry in enumerate(detail_md_items, 1):
                detail_obj = entry.get("brief") or entry.get("result") or entry
                rec_id = detail_obj.get("id") or detail_obj.get("reportId") or f"library-{idx}"
                target = details_dir / (safe_filename(rec_id) + ".md")
                target.write_text(entry["markdown"].rstrip() + "\n", encoding="utf-8")
                detail_files.append(str(target))
            files["detailsDir"] = str(details_dir)
            files["detailFiles"] = detail_files

    raw_path = base / "raw.json"
    raw_path.write_text(json.dumps({**data, **receipt}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    files["rawJson"] = str(raw_path)

    summary_lines = [f"# 红研数据采集摘要 · {action}", "", *receipt_lines(receipt)]
    if data.get("platform"):
        summary_lines.append(f"- 平台：{data.get('platform')}")
    if data.get("keyword"):
        summary_lines.append(f"- 关键词：{data.get('keyword')}")
    if data.get("scopeLabel"):
        summary_lines.append(f"- 采集口径：{data.get('scopeLabel')}")
    if data.get("profile"):
        prof = data["profile"]
        summary_lines.append(f"- 博主：{prof.get('name', '')}（粉丝：{metric_text(prof.get('followerMetric', prof.get('followers'))) or '未知'}）")
    if isinstance(data.get("asrSummary"), dict):
        summary_lines.append("- 转录汇总：" + describe_asr(data["asrSummary"]))
    if works:
        sorted_works = sort_works_by_engagement(works, primary="likes")
        summary_lines.append(f"- 已落盘作品数：{len(works)}")
        summary_lines.append("")
        summary_lines.append("## Top 10 作品速览（按可见点赞量级排序，约数和下限的真实名次可能重叠）")
        summary_lines.append("")
        for idx, item in enumerate(sorted_works[:10], 1):
            likes = metric_text(work_metric(item, "likes")) or "未知"
            collects = metric_text(work_metric(item, "collects")) or "未知"
            comments = metric_text(work_metric(item, "comments")) or "未知"
            pub = work_publication_text(item)
            author = item.get("authorName") or ""
            title = item.get('title') or '未命名'
            links = work_link_markdown(item)
            summary_lines.append(f"{idx}. {title} · {author} · {pub} · 赞 {likes} · 藏 {collects} · 评 {comments}"
                                 f" (`{item.get('noteKey') or item.get('id') or ''}`){links}")
    if suggestions is not None:
        summary_lines.append(f"- 原生联想词数：{len(suggestions)}")
    if library_items is not None and not works:
        kind = data.get("kind") or ""
        record_type = data.get("recordType") or ""
        summary_lines.append(f"- 资料库类型：{kind or '未知'} · 记录形式：{record_type or '列表'} · 条目数：{len(library_items)}")
        if library_items:
            summary_lines.extend(["", "## 资料库摘要", ""])
            for idx, entry in enumerate(library_items[:30], 1):
                if not isinstance(entry, dict):
                    continue
                if record_type == "detail":
                    detail_obj = entry.get("brief") or entry.get("result") or entry
                    src = detail_obj.get("source") if isinstance(detail_obj.get("source"), dict) else {}
                    title = detail_obj.get("title") or src.get("title") or "未命名记录"
                    author = src.get("authorName") or detail_obj.get("authorName") or ""
                    rec_id = detail_obj.get("id") or detail_obj.get("reportId") or ""
                    safe_source = _sanitize_library_value({**src, "title": title})
                    url = safe_source.get("sourceUrl") or safe_source.get("sourceSearchUrl") or safe_source.get("sourceFallbackUrl") or ""
                    meta_parts = [p for p in (author, f"`{rec_id}`" if rec_id else "", url) if p]
                    summary_lines.append(f"{idx}. **{title}**" + (" · " + " · ".join(meta_parts) if meta_parts else ""))
                else:
                    title = entry.get("title") or entry.get("sourceTitle") or "未命名记录"
                    rec_id = entry.get("id") or entry.get("reportId") or ""
                    author = entry.get("authorName") or ""
                    platform = entry.get("platform") or ""
                    meta_parts = [p for p in (platform, author, entry.get("stage"), f"`{rec_id}`" if rec_id else "") if p]
                    summary_lines.append(f"{idx}. {title}" + (" · " + " · ".join(meta_parts) if meta_parts else ""))
    if data.get("topDateCoverage"):
        coverage = data["topDateCoverage"]
        summary_lines.append(
            f"- 高赞作品发布日期（{data.get('publicationTimeZone', PUBLICATION_TIME_ZONE_NAME)}）：{coverage['from']} 至 {coverage['through']} 范围内 {coverage['inside']} 篇，"
            f"范围外 {coverage['outside']} 篇，未知 {coverage['unknown']} 篇。{data.get('dateScopeNotice', '')}"
        )
    if data.get("warning"):
        summary_lines.append(f"- 提示：{data.get('warning')}")
    if data.get("publicationEvidenceWarning"):
        summary_lines.append(f"- 日期证据：{data['publicationEvidenceWarning']}")
    summary_md = base / "summary.md"
    summary_md.write_text("\n".join(summary_lines) + "\n", encoding="utf-8")
    files["summaryMd"] = str(summary_md)

    manifest = {
        "runId": str(receipt.get("runId") or base.name),
        "action": action,
        "createdAt": datetime.now().isoformat(),
        "runDir": str(base),
        "files": files,
        **receipt,
        "platform": data.get("platform", ""),
        "keyword": data.get("keyword", ""),
        "count": len(works) if works else (len(suggestions) if suggestions is not None else len(library_items or [])),
    }
    manifest_path = base / "manifest.json"
    files["manifestJson"] = str(manifest_path)
    temp_manifest = base / ".manifest-pending"
    temp_manifest.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp_manifest.replace(manifest_path)
    if base == parent:
        reservation.rmdir()
    return str(base), files


def compact_works_preview(works, limit=10):
    ordered = sort_works_by_engagement(works, primary="likes")
    return [compact_work_entry(item) for item in ordered[:limit]]


def is_xhs_work(work):
    return work.get("platform") in ("xiaohongshu", "xhs") or str(work.get("noteKey") or "").startswith("xhs:")


def source_link_status(work, share):
    if not is_xhs_work(work):
        return ""
    if not share:
        return "no_share_link"
    if work.get("sourceLinkStatus") == "public_share_verified" and work.get("sourceVerifiedAt"):
        return "public_share_verified"
    if work.get("sourceLinkStatus") == "public_share_session" and work.get("sourceObservedAt"):
        return "public_share_session"
    return "public_share_unverified"


def title_search_url(work):
    keyword = re.sub(r"[^\w\u3400-\u9fff]+", " ", str(work.get("title") or "")).strip()[:100]
    return "https://www.xiaohongshu.com/search_result?" + urlencode({"keyword": keyword}) if keyword and is_xhs_work(work) else ""


def xhs_report_fields(work):
    share, fallback = report_work_links(work)
    status = source_link_status(work, share)
    search = title_search_url(work)
    fields = {"sourceUrl": share, "sourceFallbackUrl": fallback, "sourceLinkStatus": status,
              "sourceSearchUrl": search}
    if status == "public_share_verified":
        fields["sourceVerifiedAt"] = work["sourceVerifiedAt"]
        fields["sourceMarkdown"] = f"[查看原帖]({share})"
    elif status == "public_share_session":
        fields["sourceObservedAt"] = work["sourceObservedAt"]
        fields["sourceMarkdown"] = f"[查看原帖]({share})"
    else:
        parts = []
        if search:
            parts.append(f"[按标题搜索]({search})")
        if fallback and fallback != search:
            parts.append(f"[作者主页]({fallback})")
        if parts:
            fields["fallbackMarkdown"] = " · ".join(parts)
    if work.get("sourceIssue"):
        fields["sourceIssue"] = "verification_failed" if work["sourceIssue"] == "verification_failed" else "share_unavailable"
    return fields


def portable_work(work):
    if not is_xhs_work(work):
        return work
    row = {k: v for k, v in work.items() if k not in ("url", "sourceUrl", "canonicalUrl", "sourceVerifiedAt", "sourceObservedAt", "sourceIdentity", "sourceMarkdown", "fallbackMarkdown")}
    if has_matching_work_source(work):
        row["sourceIdentity"] = work["noteKey"]
    row.update(xhs_report_fields(work))
    return row


def report_work_links(work):
    source = str(work.get("sourceUrl") or work.get("url") or "")
    if not is_xhs_work(work):
        return source, ""
    share = ""
    try:
        url = urlsplit(source)
        query = parse_qs(url.query, keep_blank_values=True)
        token = query.get("xsec_token", [])
        if (url.scheme == "https" and url.netloc == "www.xiaohongshu.com" and not url.fragment
            and re.fullmatch(r"/discovery/item/[a-f\d]{24}", url.path, re.I)
            and str(work.get("noteKey") or "") == "xhs:" + url.path.rsplit("/", 1)[-1].lower()
            and len(token) == 1 and re.fullmatch(r"[A-Za-z0-9_+=/-]{1,512}", token[0])
            and query == {"source": ["webshare"], "xhsshare": ["pc_web"], "xsec_source": ["pc_share"], "xsec_token": token}):
            share = source
    except ValueError:
        pass
    author_id = str(work.get("authorId") or "")
    if re.fullmatch(r"[a-f\d]{24}", author_id, re.I):
        return share, "https://www.xiaohongshu.com/user/profile/" + author_id.lower()
    keyword = " ".join(str(work.get(key) or "").strip() for key in ("title", "authorName")).strip()[:160]
    return share, ("https://www.xiaohongshu.com/search_result?" + urlencode({"keyword": keyword})) if keyword else ""


def has_matching_work_source(work):
    key = str(work.get("noteKey") or "")
    if not any(work.get(k) for k in ("url", "sourceUrl", "canonicalUrl")):
        return bool(re.fullmatch(r"xhs:[a-f\d]{24}", key) and work.get("sourceIdentity") == key)
    try:
        url = urlsplit(str(work.get("sourceUrl") or work.get("url") or work.get("canonicalUrl") or ""))
        if url.scheme != "https" or url.username or url.password or url.port not in (None, 443):
            return False
    except ValueError:
        return False
    if url.hostname in ("www.xiaohongshu.com", "xiaohongshu.com"):
        match = re.fullmatch(r"/(?:explore|discovery/item|search_result|user/profile/[a-f\d]{24})/([a-f\d]{24})/?",
                             url.path, re.I)
        return bool(match and key == "xhs:" + match[1].lower())
    if url.hostname == "www.douyin.com":
        match = re.fullmatch(r"/(?:video|note|article)/(\d{15,25})/?", url.path)
        ids = [match[1]] if match else parse_qs(url.query).get("modal_id", [])
        return len(ids) == 1 and bool(re.fullmatch(r"\d{15,25}", ids[0])) and key == "dy:" + ids[0]
    return False


def _approximate_bounds(metric):
    """Conservative [low, high] bounds enclosing both rounding and truncation for approximate platform metrics."""
    if not isinstance(metric, dict) or metric_precision(metric) != "approximate":
        return None
    val = metric_value(metric)
    if val is None or val < 0:
        return None
    display = re.sub(r"\s+", "", str(metric.get("display") or metric.get("raw") or ""))
    match = re.fullmatch(r"(\d+)(?:\.(\d+))?(亿|万|w|千|k)", display, re.I)
    if match:
        unit_str = match.group(3).lower()
        unit = 100_000_000 if unit_str == "亿" else (10_000 if unit_str in ("万", "w") else 1_000)
        decimals = len(match.group(2) or "")
        step = max(1, int(round(unit / (10 ** decimals))))
        return (max(0, val - step), val + step)
    margin = max(1_000, math.ceil(val * 0.05))
    return (max(0, val - margin), val + margin)


MAX_SIBLING_RUNS = 200


def sibling_author_followers(folder):
    """Follower counts already saved by other local runs in the same folder, newest observation per author."""
    found = {}
    try:
        runs = sorted((entry for entry in folder.parent.iterdir() if entry != folder), key=lambda entry: entry.name, reverse=True)
    except OSError:
        return found
    for run in runs[:MAX_SIBLING_RUNS]:
        manifest_file, works_file = run / "manifest.json", run / "works.json"
        try:
            if (run.is_symlink() or not run.is_dir() or manifest_file.is_symlink() or works_file.is_symlink()
                    or not works_file.is_file() or works_file.stat().st_size > 32 * 1024 * 1024):
                continue
            manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
            works = json.loads(works_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(manifest, dict) or not manifest.get("runId") or not isinstance(works, list):
            continue
        for work in works:
            if not isinstance(work, dict) or not work.get("authorId") or not isinstance(work.get("authorProfile"), dict):
                continue
            metric = work["authorProfile"].get("followerMetric")
            if not isinstance(metric, dict) or metric_precision(metric) == "unknown":
                continue
            key = (str(work.get("platform") or ""), str(work["authorId"]))
            observed = str(metric.get("observedAt") or "")
            if key not in found or observed > found[key]["observedAt"]:
                found[key] = {"metric": metric, "observedAt": observed, "runId": str(manifest["runId"])}
    return found


def read_run_evidence(run, *, note_key=None, section="works", page=None, at_ms=None,
                      comment_id=None, contains=None, start_date=None, end_date=None,
                      followers_below=None, allow_approximate_bounds=False, require_source=False, rank_by=None,
                      offset=0, limit=10, workspace_only=False):
    """Read the two fixed files of an already completed local handoff."""
    try:
        folder = Path(run).expanduser().resolve(strict=True)
        if workspace_only and not folder.is_relative_to(Path.cwd().resolve()):
            raise BridgeError("RUN_OUTSIDE_WORKSPACE", "MCP 只能读当前工作区中的红研结果。")
        manifest_file, works_file = (folder / name for name in ("manifest.json", "works.json"))
        if any(file.is_symlink() or not file.is_file() or file.stat().st_size > 32 * 1024 * 1024
               for file in (manifest_file, works_file)):
            raise BridgeError("RUN_NOT_READABLE", "本机结果不含可读取的红研作品清单。")
        manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
        if (not isinstance(manifest, dict) or not manifest.get("runId") or not isinstance(manifest.get("files"), dict)
                or not manifest["files"].get("worksJson") or not manifest.get("action")):
            raise BridgeError("RUN_NOT_READABLE", "未找到已完成的红研落盘回执。")
        works = json.loads(works_file.read_text(encoding="utf-8"))
        if not isinstance(works, list) or not all(isinstance(work, dict) for work in works):
            raise BridgeError("RUN_NOT_READABLE", "红研作品清单格式无效。")
    except (OSError, RuntimeError, ValueError, TypeError):
        raise BridgeError("RUN_NOT_READABLE", "无法读取红研结果，请提供已完成的红研落盘目录。") from None

    if page is not None and section != "images" or at_ms is not None and section != "transcript" or comment_id is not None and section != "comments":
        raise BridgeError("INVALID_EVIDENCE_QUERY", "页码、时间点和评论编号必须与读取栏目对应。")
    if section != "works" and not note_key:
        raise BridgeError("INVALID_EVIDENCE_QUERY", "读正文、图页、口播或评论时请指定作品编号。")
    if section != "works" and (start_date or end_date or followers_below is not None or allow_approximate_bounds or require_source or rank_by):
        raise BridgeError("INVALID_EVIDENCE_QUERY", "日期、粉丝阈值、来源核对和排序用于作品清单。")
    if rank_by is not None and rank_by not in RANKABLE_WORK_METRICS:
        raise BridgeError("INVALID_EVIDENCE_QUERY", "只能对已保存的公开作品指标排序。")
    if (page is not None and (type(page) is not int or page < 1)
            or at_ms is not None and (type(at_ms) is not int or at_ms < 0)
            or not 0 <= offset or not 1 <= limit <= 50
            or followers_below is not None and followers_below < 1):
        raise BridgeError("INVALID_EVIDENCE_QUERY", "页码、时间点、粉丝阈值或分页参数不合范围。")
    for value in (start_date, end_date):
        if value and (not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value) or publication_day(value) != value):
            raise BridgeError("INVALID_EVIDENCE_QUERY", "日期必须为有效的 YYYY-MM-DD。")
    if start_date and end_date and start_date > end_date:
        raise BridgeError("INVALID_EVIDENCE_QUERY", "起始日期不能晚于截止日期。")

    wanted = [work for work in works if not note_key or work.get("noteKey") == note_key]
    if note_key and len(wanted) != 1:
        raise BridgeError("WORK_NOT_FOUND", "本次结果无法唯一核对指定作品。")
    result = {"ok": True, "status": "complete", "runId": manifest["runId"], "section": section,
              "platformRequests": 0}
    query = (contains or "").strip().casefold()

    def matches(text):
        return not query or query in str(text or "").casefold()

    if section == "works":
        qualified, unknown, outside, text_filtered = [], 0, 0, 0
        approx_followers_skipped = 0
        missing_evidence = Counter()
        joined_runs, joined_works = set(), 0
        unverified_authors = {}
        known_followers = sibling_author_followers(folder) if followers_below is not None else {}
        for work in wanted:
            if not matches(" ".join(str(work.get(key) or "") for key in ("title", "authorName", "body", "desc"))):
                text_filtered += 1
                continue
            day, certainty = work_publication_date(work)
            followers = (work.get("authorProfile") or {}).get("followerMetric") or {}
            if followers_below is not None and metric_precision(followers) == "unknown":
                saved = known_followers.get((str(work.get("platform") or ""), str(work.get("authorId") or "")))
                if saved:
                    # Joined from a local author read; the row keeps where and when it was observed.
                    followers = {**saved["metric"], "sourceRunId": saved["runId"]}
                    work = {**work, "authorProfile": {**(work.get("authorProfile") or {}), "followerMetric": followers}}
                    joined_runs.add(saved["runId"])
                    joined_works += 1
            follower_prec = metric_precision(followers)
            has_date = bool(day and certainty in ("consistent", "single_source", "historical_timestamp"))
            date_outside = has_date and (start_date and day < start_date or end_date and day > end_date)

            followers_outside = False
            followers_missing_key = None
            if followers_below is not None:
                # Excluding a count that is certainly too high is safe in every mode;
                # only including an approximate count needs the explicit bound policy.
                if follower_prec == "exact":
                    if metric_value(followers) >= followers_below:
                        followers_outside = True
                elif follower_prec == "lowerBound":
                    if metric_value(followers) >= followers_below:
                        followers_outside = True
                    else:
                        followers_missing_key = "exactFollowers"
                elif follower_prec == "approximate":
                    bounds = _approximate_bounds(followers)
                    if bounds is not None and bounds[0] >= followers_below:
                        followers_outside = True
                    elif allow_approximate_bounds and bounds is not None:
                        if bounds[1] >= followers_below:
                            followers_missing_key = "approximateFollowersBoundary"
                    else:
                        followers_missing_key = "exactFollowers"
                        approx_followers_skipped += 1
                else:
                    followers_missing_key = "exactFollowers"
                    if work.get("authorId"):
                        author_key = (str(work.get("platform") or ""), str(work["authorId"]))
                        row = unverified_authors.setdefault(author_key, {
                            "platform": author_key[0], "authorId": author_key[1],
                            "authorName": work.get("authorName") or "", "authorUrl": work.get("authorUrl") or "", "works": 0})
                        row["works"] += 1

            if date_outside or followers_outside:
                outside += 1
                continue
            missing = []
            if (start_date or end_date) and not has_date:
                missing.append("publicationDate")
            if followers_missing_key:
                missing.append(followers_missing_key)
            if require_source and not has_matching_work_source(work):
                missing.append("matchingWorkSource")
            if rank_by and metric_precision(work_metric(work, rank_by)) != "exact":
                missing.append("exactRankingMetric")
            if missing:
                unknown += 1
                missing_evidence.update(missing)
                continue
            qualified.append(work)
        if rank_by:
            qualified.sort(key=lambda work: metric_value(work_metric(work, rank_by)), reverse=True)
        rows = [compact_work_entry(work) for work in qualified]
        result["filterCoverage"] = {"candidates": len(wanted), "matched": len(rows), "unknown": unknown,
                                    "outside": outside, "textFiltered": text_filtered}
        result["scope"] = "saved_sample"
        if allow_approximate_bounds and followers_below is not None:
            result["followerPrecisionPolicy"] = "exact_or_conservative_approximate_bound"
        if missing_evidence:
            result["missingEvidenceCounts"] = dict(missing_evidence)
        if joined_works:
            result["followerJoin"] = {"joinedWorks": joined_works, "sourceRunIds": sorted(joined_runs),
                                      "basis": "同一目录下已保存的作者读取结果，保留各自观测时间"}
        if unverified_authors:
            authors = sorted(unverified_authors.values(), key=lambda row: -row["works"])
            result["missingFollowerAuthors"] = authors[:10]
            result["missingFollowerAuthorCount"] = len(authors)
            result.setdefault("hint", "这些作者尚无可核验的粉丝数。确需核验时逐位运行 hongyan author --url <authorUrl>（MCP: hongyan_author_overview，串行），"
                                      "完成后对本结果重跑同一筛选，会自动联查同目录下的作者结果，无需再次访问平台。")
        if approx_followers_skipped and not allow_approximate_bounds:
            approx_hint = (
                f"样本中有 {approx_followers_skipped} 条作品的作者粉丝为可能低于阈值的平台约数（如小红书 1 万粉以上展示 2.2万）；"
                "默认仅放行精确值。如需按保守数学上界纳入可确定低于阈值的约数账号，请加 --allow-approximate-bounds（MCP: allowApproximateBounds=true）。"
            )
            result["hint"] = approx_hint + (" " + result["hint"] if result.get("hint") else "")
        if rank_by:
            result["ranking"] = {"metric": rank_by, "precision": "exact", "direction": "descending"}
    else:
        work = wanted[0]
        result["work"] = compact_work_entry(work)
        if section == "body":
            body = str(work.get("body") or "")
            if query:
                text = str(contains).strip()
                positions = [(max(0, match.start()-160), min(len(body), match.end()+160))
                             for match in re.finditer(re.escape(text), body, re.IGNORECASE)]
            else:
                positions = [(i, min(len(body), i+1500)) for i in range(0, len(body), 1500)]
            rows = [{"startChar": start, "endChar": end, "text": body[start:end]} for start, end in positions]
        elif section == "images":
            captured = work.get("imageEvidence") or {}
            result["coverage"] = {key: captured[key] for key in ("status", "total", "code", "ocr") if key in captured}
            rows = []
            for entry in captured.get("pages", []):
                if page is not None and entry.get("index") != page:
                    continue
                if not matches((entry.get("ocr") or {}).get("text")):
                    continue
                safe = {key: entry[key] for key in ("index", "status", "ocr", "sha256", "width", "height") if key in entry}
                if isinstance(entry.get("path"), str):
                    # The page link must stay in this result and resolve to a
                    # captured image, even after a folder is moved.
                    target = (folder / entry["path"]).resolve()
                    if target.is_relative_to(folder / "media") and target.is_file() and entry.get("status") == "saved":
                        safe["path"] = str(target)
                    elif entry.get("status") == "saved":
                        safe["status"] = "missing_local_file"
                rows.append(safe)
            if not captured and not query:
                rows = [{"index": i, "status": "unread"} for i in range(1, len(work.get("imageUrls") or []) + 1)
                        if page is None or page == i]
            elif not rows and not query and page is not None and type(captured.get("total")) is int and page <= captured["total"]:
                rows = [{"index": page, "status": "unread"}]
        elif section == "transcript":
            transcript = work.get("transcript") or {}
            segments = transcript.get("segments") or []
            rows = [{"startMs": seg.get("startMs"), "endMs": seg.get("endMs"), "text": str(seg.get("text") or "")}
                    for seg in segments if matches(seg.get("text")) and (at_ms is None
                    or type(seg.get("startMs")) is int and type(seg.get("endMs")) is int
                    and seg["startMs"] <= at_ms < seg["endMs"])]
            if not segments and at_ms is None and transcript.get("text"):
                content = str(transcript["text"])
                rows = [{"text": content[i:i+1500], "startMs": None, "endMs": None}
                        for i in range(0, len(content), 1500) if matches(content[i:i+1500])]
            result["transcriptSource"] = transcript.get("source")
        elif section == "comments":
            comments = work.get("commentItems") or []
            def identity(row, index):
                return str(row.get("id") or row.get("commentId") or f"sample:{index + 1}")
            rows = [{"id": identity(row, i), **{key: row[key] for key in (
                "text", "content", "role", "authorName", "parentId", "rootId", "context", "publishedAt", "likes") if key in row}}
                for i, row in enumerate(comments) if (not comment_id or identity(row, i) == comment_id)
                and matches(row.get("text") or row.get("content"))]
            result["coverage"] = comment_coverage(work)
            if comment_id and rows:
                by_id = {identity(row, i): row for i, row in enumerate(comments)}
                for field, label in (("parentId", "parent"), ("rootId", "threadRoot")):
                    related_id = str(rows[0].get(field) or "")
                    if related_id and related_id in by_id:
                        related = by_id[related_id]
                        result[label] = {"id": related_id, "text": related.get("text") or related.get("content")}
            if not comment_id and not query and offset == 0 and work.get("commentEvidence"):
                result["selection"] = work["commentEvidence"]
        else:
            raise BridgeError("INVALID_EVIDENCE_QUERY", "不支持此证据栏目。")
    result["status"] = "complete" if rows else "empty"
    result["total"] = len(rows)
    result["rows"] = rows[offset:offset+limit]
    result["nextOffset"] = offset + limit if offset + limit < len(rows) else None
    return result


def build_compact_result(action, slug, reply, out_dir=None, should_persist=True):
    ok = bool(reply.get("ok"))
    data = reply.get("data") if isinstance(reply.get("data"), dict) else {}
    summary = {
        "ok": ok,
        "action": action,
        "status": reply.get("status") or ("complete" if ok else "failed"),
    }
    for field in ("code", "error", "taskId", "runId", "hint", "retryAt", "riskPersistence", "browserActivity", "candidates"):
        if field in reply:
            if field == "candidates" and isinstance(reply[field], list):
                cleaned_candidates = []
                for tab in reply[field]:
                    if isinstance(tab, dict):
                        row = dict(tab)
                        if is_xhs_work(row) and row.get("pageKind") == "detail":
                            row.pop("url", None)
                        cleaned_candidates.append(row)
                    else:
                        cleaned_candidates.append(tab)
                summary[field] = cleaned_candidates
            else:
                summary[field] = reply[field]
        elif field in data and field in ("taskId", "runId"):
            summary[field] = data[field]
    for field in ("coverage", "attempt", "recordType", "nextCursor", "unseenCount", "hitCount",
                  "failedAccountCount", "pool", "pools", "requestedLimit", "receivedCount",
                  "sort", "discardedCount", "relatedQueries", "relatedQueriesStatus", "accountScope",
                  "hitsTruncated", "sampleScope", "pending", "parentTaskId", "retryableTargets",
                  "observation", "observedAt", "nextRunId", "topDateCoverage", "dateScopeNotice", "warning",
                  "searchRunId", "publicationTimeZone", "publicationEvidenceWarning"):
        if field in data:
            summary[field] = data[field]
    for field in ("failures", "costEstimate", "asrSummary", "previousAsrSummaries"):
        if field in data:
            summary[field] = data[field]
    if should_persist:
        summary.setdefault("runId", secrets.token_hex(16))
        try:
            run_dir, files = persist_run(action, slug, data, summary, out_dir=out_dir)
        except OSError:
            summary["persistence"] = {"ok": False, "code": "RESULT_NOT_SAVED", "hint": "本地写入失败。请先检查本次状态及费用，有任务 ID 时先查任务。"}
        else:
            summary.update(runDir=run_dir, files=files)
    if "accounts" in data:
        accounts = data["accounts"]
        summary["accountCount"] = len(accounts)
        summary["accountsPreview"] = [
            {key: account[key] for key in ("id", "platform", "authorId", "name", "checkedAt", "status", "unseenCount", "error") if key in account}
            for account in accounts[:10]
        ]
    if data.get("platform"):
        summary["platform"] = data["platform"]
    if data.get("pageType"):
        summary["pageType"] = data["pageType"]
    if data.get("keyword"):
        summary["keyword"] = data["keyword"]
    if data.get("scopeLabel"):
        summary["scopeLabel"] = data["scopeLabel"]
    if data.get("profile"):
        summary["profile"] = data["profile"]
    if data.get("stats"):
        summary["stats"] = data["stats"]
    if isinstance(data.get("works"), list):
        works_list = data["works"]
        summary["workCount"] = len(works_list)
        if any(is_xhs_work(w) for w in works_list):
            summary["sourceGuidance"] = ("小红书原帖链接必须原样使用返回的 sourceMarkdown 或完整 sourceUrl（保留全部查询参数，严禁用 noteKey/24位ID 自行拼接 /explore/<id>，无 xsec_token 会直接 404）。"
                "缺少 sourceUrl 时使用 fallbackMarkdown / sourceSearchUrl / sourceFallbackUrl；需要独立页强核验时再用 noteKey 调用 hongyan_enrich_works（每次 1–3 篇）。遇验证或已失败请勿重试。")
        summary["topWorks"] = compact_works_preview(works_list, limit=10)
        if action in ("search_sample", "current_page", "author_overview") and works_list:
            # topWorks is already the likes view; only add works it does not show.
            summary["topWorksBasis"] = "visible_likes_magnitude"
            summary["topByCommentsOrRecent"] = build_dual_work_views(works_list, likes_limit=10)["topByCommentsOrRecent"]
        gaps = detect_work_gaps(works_list)
        if gaps:
            summary["gapCount"] = len(gaps)
            summary["gaps"] = gaps[:20]
    if isinstance(data.get("suggestions"), list):
        summary["suggestionCount"] = len(data["suggestions"])
        summary["suggestionsPreview"] = data["suggestions"][:30]
    if isinstance(data.get("items"), list):
        summary["itemCount"] = len(data["items"])
        summary["itemsPreview"] = _compact_library_preview(data["items"], limit=10)
    if action == "status":
        summary["helper"] = helper_diagnostics()
        if ok:
            # The extension deliberately strips query strings from tab listings.
            # A detail tab is selectable by ID; its stripped URL is not a share.
            if isinstance(data.get("openPlatformTabs"), list):
                tabs = [dict(tab) for tab in data["openPlatformTabs"]]
                for tab in tabs:
                    if is_xhs_work(tab) and tab.get("pageKind") == "detail":
                        tab.pop("url", None)
                data = {**data, "openPlatformTabs": tabs}
            if data.get("helperUpdateAvailable") and data.get("latestHelperVersion"):
                summary["upgradeHint"] = (
                    f"检测到本机红研 AI 连接助手有新版 v{data['latestHelperVersion']}（当前 v{data.get('helperVersion') or '未知'}）。"
                    "PyPI 安装用户运行 `pip install -U hongyan-mcp`（uvx 用户运行 `uvx --refresh hongyan-mcp`）；"
                    "插件安装包用户请在红研「设置 → AI Agent 连接」点击一键更新助手并把升级指引粘贴给当前 AI 工具，完成后重启客户端。"
                )
            summary["data"] = data
    elif action == "task_status" and data:
        summary["task"] = {key: data[key] for key in ("taskId", "kind", "createdAt") if key in data}
    return summary


def execute_command(action, payload=None, out_dir=None, slug="", runtime_dir=None, timeout_seconds=240.0):
    payload = payload or {}
    capability = None
    if action == "search_sample" and payload.get("sort") not in (None, "auto"):
        capability = "searchPools"
    elif action == "work_enrich" and payload.get("sourceLinks"):
        capability = "sourceLinks"
    elif action in ("current_page", "work_enrich") and (payload.get("images") or payload.get("ocr")):
        capability = "imageEvidence"
    elif action == "library_read" and (payload.get("id") or payload.get("cursor")):
        capability = "libraryDetails"
    elif ((action == "work_enrich" and payload.get("transcript")) or
          (action == "task_resume" and (payload.get("retryFailed") or payload.get("confirmCloudAsr"))) or
          (action == "task_status" and str(payload.get("taskId", "")).startswith(("enrich-", "latest")))):
        capability = "enrichCheckpoint"
    try:
        reply = call_bridge(action, payload=payload, timeout_seconds=timeout_seconds, runtime_dir=runtime_dir, required_capability=capability)
    except BridgeError as exc:
        reply = {"ok": False, "code": exc.code, "error": exc.message, **exc.extra}
    if action in ("work_enrich", "task_resume") and reply.get("code") in (
        "REQUEST_TIMEOUT", "BRIDGE_DISCONNECTED", "BRIDGE_RESPONSE_FAILED", "BRIDGE_EMPTY_RESPONSE", "INVALID_RESPONSE",
    ):
        reply = {**reply, "status": "unknown", "hint": "先用原任务 ID 查询状态。没有任务 ID 时可用 hongyan task status latest，并核对作品与账单。请勿直接重发转录。"}
    should_persist = action not in ("status", "task_status")
    return build_compact_result(action, slug or action, reply, out_dir=out_dir, should_persist=should_persist)


def doctor_diagnostics(runtime_dir=None):
    diag = helper_diagnostics()
    paths = endpoint_paths(runtime_dir)
    home = Path.home()
    nm_candidates = [
        home / "Library/Application Support/Google/Chrome/NativeMessagingHosts/com.hongyan.agent.json",
        home / "Library/Application Support/Microsoft Edge/NativeMessagingHosts/com.hongyan.agent.json",
        home / "Library/Application Support/BraveSoftware/Brave-Browser/NativeMessagingHosts/com.hongyan.agent.json",
        home / ".config/google-chrome/NativeMessagingHosts/com.hongyan.agent.json",
        home / ".config/chromium/NativeMessagingHosts/com.hongyan.agent.json",
    ]
    manifests = [str(p) for p in nm_candidates if _safe_is_file(p)]
    status_res = execute_command("status", {"selftest": False}, runtime_dir=runtime_dir, timeout_seconds=8.0)
    bridge_running = bool(status_res.get("ok"))
    next_step = "已就绪，可直接运行采集命令。"
    if status_res.get("code") == "BRIDGE_PERMISSION_DENIED":
        next_step = status_res.get("error") or next_step
    elif not manifests and sys.platform != "win32":
        next_step = "未检测到 Native Messaging 注册清单，请先运行安装命令 install.py。"
    elif not bridge_running:
        next_step = status_res.get("hint") or status_res.get("error") or "请打开已安装红研扩展的浏览器，并在扩展设置中开启「AI Agent 连接」。"
    running = (status_res.get("data") or {}).get("helperVersion") if bridge_running else None
    if running and running != diag["version"]:
        # Files on disk were upgraded, but the browser still runs the previous connection process.
        next_step = (f"浏览器仍在运行旧连接助手 {running}（磁盘已是 {diag['version']}）。等当前任务结束后，在「红研设置 → AI Agent 连接」关闭再打开连接，"
                     "然后重新运行 hongyan doctor。收费确认前先完成这一步。")
    return {
        "ok": True,
        "status": ("ready" if not running or running == diag["version"] else "needs_reconnect") if bridge_running else "needs_browser",
        "platformRequests": 0,
        "helper": diag,
        "nativeManifests": manifests,
        "runtimeDir": str(paths["dir"]),
        "bridgeRunning": bridge_running,
        **({"runningHelperVersion": running, "runningHelperCurrent": running == diag["version"]} if running else {}),
        "bridgeStatus": status_res,
        "nextStep": next_step,
    }


def build_parser():
    parser = argparse.ArgumentParser(prog="hongyan", description="红研小红书/抖音 AI Agent 数据获取命令行")
    parser.add_argument("--runtime-dir", help="覆盖本地桥接运行目录（调试用）")
    parser.add_argument("--json", action="store_true", help="输出标准 JSON（默认即输出 JSON）")
    sub = parser.add_subparsers(dest="command", required=True)

    p_status = sub.add_parser("status", help="检查浏览器扩展连接、专业版状态、本地 Whisper 与当前平台标签页")
    sub.add_parser("doctor", help="一站式诊断三端技能、MCP 注册、PATH 与浏览器扩展连接状态（零平台请求）")
    p_preflight = sub.add_parser("preflight", help="采集前核对调研目标所需证据和红研能力，零平台请求")
    p_preflight.add_argument("--goal", required=True, choices=RESEARCH_GOALS)
    p_preflight.add_argument("--platform", help="xhs 或 douyin")
    p_status.add_argument("--selftest", action="store_true", help="包含自检标记")

    p_current = sub.add_parser("current", help="读取当前已打开的小红书或抖音页面已加载的内容")
    p_current.add_argument("--tab", type=int, help="指定浏览器标签页 ID")
    p_current.add_argument("--out", help="自定义落盘目录")
    p_current.add_argument("--images", action="store_true", help="保存当前选中小红书作品的原图证据")
    p_current.add_argument("--ocr", action="store_true", help="保存图页并用已就绪的本地助手识别文字")

    p_search = sub.add_parser("search", help="小红书/抖音关键词搜索采样（最多 80 篇）")
    p_search.add_argument("--platform", required=True, help="xhs 或 douyin")
    p_search.add_argument("--query", required=True, help="搜索关键词")
    p_search.add_argument("--mode", choices=("topics", "accounts"), default="topics", help="保留旧版选题或对标模式，实际范围见采集回执")
    p_search.add_argument("--sort", choices=("auto", "general", "top", "dual"), default=DEFAULT_SEARCH_SORT, help="指定榜单，默认仅采综合池")
    p_search.add_argument("--limit", type=int, default=DEFAULT_SEARCH_LIMIT, help="采样上限（1-80，默认 8）")
    p_search.add_argument("--out", help="自定义落盘目录")

    p_suggest = sub.add_parser("suggest", help="获取小红书/抖音原生搜索下拉长尾联想词")
    p_suggest.add_argument("--platform", required=True, help="xhs 或 douyin")
    p_suggest.add_argument("--query", required=True, help="主搜索词")
    p_suggest.add_argument("--az", action="store_true", help="展开 A-Z 后缀长尾词（耗时会相应增加）")
    p_suggest.add_argument("--tab", type=int, help="复用已打开的对应搜索标签页 ID")
    p_suggest.add_argument("--out", help="自定义落盘目录")

    p_author = sub.add_parser("author", help="获取博主主页作品样本与红研确定性统计总览")
    p_author.add_argument("--url", help="小红书或抖音博主主页链接")
    p_author.add_argument("--platform", help="xhs 或 douyin（与 --author-id 配合）")
    p_author.add_argument("--author-id", help="博主 ID")
    p_author.add_argument("--tab", type=int, help="直读已打开的博主页标签 ID（0 额外请求）")
    p_author.add_argument("--out", help="自定义落盘目录")

    p_enrich = sub.add_parser("enrich", help="单篇或小批量（<=10篇）补采完整正文、评论与视频逐字稿")
    p_enrich.add_argument("targets", nargs="+", help="作品链接或 noteKey（如 xhs:... / dy:...）")
    p_enrich.add_argument("--comments", type=int, default=0, help="评论采样条数（0-100，默认不补读评论）")
    p_enrich.add_argument("--transcript", action="store_true", help="提取视频逐字稿（优先复用本地缓存）")
    p_enrich.add_argument("--asr", choices=("auto", "local", "cloud"), default="auto", help="auto 优先复用已有稿，超过红研设置的 Agent 时长阈值（默认 3 分钟，见 status 的 cloudAsr.agentOfficialAfterMinutes）用官方积分，较短视频沿用插件设置。local 只用本地 Whisper、绝不扣积分；cloud 指定已配置的云端通道。")
    p_enrich.add_argument("--asr-quote-id", help="本批费用报价 costEstimate.quoteId，与 --confirm-cloud-asr 一起使用")
    p_enrich.add_argument("--confirm-cloud-asr", action="store_true", help="整批超出自动放行预算时确认执行云端语音转录")
    p_enrich.add_argument("--out", help="自定义落盘目录")
    p_enrich.add_argument("--source-links", action="store_true", help="在独立后台页获取并核验小红书分享链接，限 1–3 篇")
    p_enrich.add_argument("--images", action="store_true", help="保存指定小红书作品的原图证据，最多 3 篇")
    p_enrich.add_argument("--ocr", action="store_true", help="保存图页并用已就绪的本地助手识别文字")

    p_evidence = sub.add_parser("evidence", help="从已完成的红研本地结果查原文、图页、视频时间段或评论，零平台请求")
    p_evidence.add_argument("--run", required=True, help="已落盘的红研结果目录")
    p_evidence.add_argument("--work", help="稳定作品编号")
    p_evidence.add_argument("--section", default="works", choices=("works", "body", "images", "transcript", "comments"))
    p_evidence.add_argument("--page", type=int, help="从 1 开始的图页编号")
    p_evidence.add_argument("--at-ms", type=int, help="口播时间点，毫秒")
    p_evidence.add_argument("--comment-id", help="评论编号")
    p_evidence.add_argument("--contains", help="仅匹配已有文字")
    p_evidence.add_argument("--from", dest="start_date", help="筛选作品，发布日期下界（上海自然日，含）")
    p_evidence.add_argument("--through", dest="end_date", help="筛选作品，发布日期上界（含）")
    p_evidence.add_argument("--followers-below", type=int, help="默认仅纳入粉丝精确值严格低于该值的作品")
    p_evidence.add_argument("--allow-approximate-bounds", action="store_true", help="配合 --followers-below：允许用平台约数（如 2.2万）的保守数学上界判定低于阈值，跨边界仍记未知")
    p_evidence.add_argument("--require-source", action="store_true", help="仅保留来源链接与作品编号匹配的作品")
    p_evidence.add_argument("--rank-by", choices=RANKABLE_WORK_METRICS, help="仅使用精确指标对符合条件的本地样本降序排序")
    p_evidence.add_argument("--offset", type=int, default=0)
    p_evidence.add_argument("--limit", type=int, default=10)

    p_lib = sub.add_parser("library", help="读取红研已有对标监控、选题库和历史拆解报告")
    p_lib.add_argument("kind", choices=("monitor", "topics", "reports"), help="monitor=对标监控, topics=选题库, reports=历史拆解")
    p_lib.add_argument("--query", default="", help="按标题或关键词筛选")
    p_lib.add_argument("--limit", type=int, default=30, help="返回上限（1-100）")
    p_lib.add_argument("--cursor", help="从上一页返回的 nextCursor 继续")
    p_lib.add_argument("--id", help="按 ID 读取一条选题或拆解报告")
    p_lib.add_argument("--out", help="自定义落盘目录")

    p_task = sub.add_parser("task", help="管理挂起的验证码断点任务")
    task_sub = p_task.add_subparsers(dest="task_action", required=True)
    p_resume = task_sub.add_parser("resume", help="用户完成浏览器滑块验证后从断点继续任务")
    p_resume.add_argument("task_id", help="挂起任务 ID")
    p_resume.add_argument("--retry-failed", action="store_true", help="只补未取得详情的失败作品")
    p_resume.add_argument("--confirm-cloud-asr", action="store_true", help="确认原任务的有效转录报价")
    p_resume.add_argument("--asr-quote-id", help="原任务的 costEstimate.quoteId")
    p_resume.add_argument("--out", help="自定义落盘目录")
    p_tstatus = task_sub.add_parser("status", help="查询任务状态")
    p_tstatus.add_argument("task_id", help="任务 ID 或 latest（查看当前账号最近一次补采）")

    parser.add_argument("--version", action="version", version=HELPER_VERSION)
    sub.add_parser("mcp", help="以标准 MCP stdio 服务器模式运行（适配 WorkBuddy / Claude Code / Codex）")
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "mcp":
        from mcp_server import run_mcp_server
        return run_mcp_server(runtime_dir=args.runtime_dir)

    try:
        if args.command == "status":
            result = execute_command("status", {"selftest": bool(args.selftest)}, runtime_dir=args.runtime_dir, timeout_seconds=20.0)
        elif args.command == "doctor":
            result = doctor_diagnostics(runtime_dir=args.runtime_dir)
        elif args.command == "preflight":
            result = research_preflight(args.goal, args.platform)
        elif args.command == "current":
            payload = {"tabId": args.tab} if args.tab is not None else {}
            if args.images or args.ocr:
                payload.update(images=True, ocr=args.ocr)
            result = execute_command("current_page", payload, out_dir=args.out, slug="current", runtime_dir=args.runtime_dir,
                                     timeout_seconds=75.0 if payload.get("images") else 30.0)
        elif args.command == "search":
            platform = normalize_platform(args.platform)
            limit = max(1, min(80, int(args.limit)))
            result = execute_command(
                "search_sample",
                {"platform": platform, "query": args.query, "mode": args.mode, "limit": limit, "sort": args.sort},
                out_dir=args.out,
                slug=f"{platform}-{args.query}",
                runtime_dir=args.runtime_dir,
                timeout_seconds=240.0,
            )
        elif args.command == "suggest":
            platform = normalize_platform(args.platform)
            payload = {"platform": platform, "query": args.query, "az": bool(args.az)}
            if args.tab is not None:
                payload["tabId"] = args.tab
            result = execute_command(
                "keyword_suggest",
                payload,
                out_dir=args.out,
                slug=f"suggest-{platform}-{args.query}",
                runtime_dir=args.runtime_dir,
                timeout_seconds=180.0,
            )
        elif args.command == "author":
            payload = {}
            if args.url:
                payload["url"] = args.url
            if args.platform:
                payload["platform"] = normalize_platform(args.platform)
            if args.author_id:
                payload["authorId"] = args.author_id
            if args.tab is not None:
                payload["tabId"] = args.tab
            if not payload:
                raise BridgeError("INVALID_INPUT", "请提供 --url、--tab，或 --platform 与 --author-id")
            result = execute_command(
                "author_overview",
                payload,
                out_dir=args.out,
                slug=args.author_id or "author",
                runtime_dir=args.runtime_dir,
                timeout_seconds=90.0,
            )
        elif args.command == "enrich":
            targets = args.targets
            if len(targets) > 10:
                raise BridgeError("TOO_MANY_TARGETS", "单次补采最多 10 篇，请明确选择目标或拆分批次")
            if (args.images or args.ocr) and len(targets) > 3:
                raise BridgeError("TOO_MANY_TARGETS", "原图证据每批最多 3 篇，请明确选择目标。")
            comments = max(0, min(100, int(args.comments)))
            result = execute_command(
                "work_enrich",
                {
                    "targets": targets,
                    "comments": comments,
                    "transcript": bool(args.transcript),
                    "asrMode": args.asr,
                    "confirmCloudAsr": bool(args.confirm_cloud_asr),
                    **({"sourceLinks": True} if args.source_links else {}),
                    **({"images": True, "ocr": args.ocr} if args.images or args.ocr else {}),
                    **({"asrQuoteId": args.asr_quote_id} if args.asr_quote_id else {}),
                },
                out_dir=args.out,
                slug="enrich",
                runtime_dir=args.runtime_dir,
                timeout_seconds=360.0,
            )
        elif args.command == "evidence":
            result = read_run_evidence(args.run, note_key=args.work, section=args.section, page=args.page,
                                       at_ms=args.at_ms, comment_id=args.comment_id, contains=args.contains,
                                       start_date=args.start_date, end_date=args.end_date,
                                       followers_below=args.followers_below,
                                       allow_approximate_bounds=args.allow_approximate_bounds,
                                       require_source=args.require_source,
                                       rank_by=args.rank_by, offset=args.offset, limit=args.limit)
        elif args.command == "library":
            limit = max(1, min(100, int(args.limit)))
            result = execute_command(
                "library_read",
                {"kind": args.kind, "query": args.query, "limit": limit,
                 **({"cursor": args.cursor} if args.cursor else {}), **({"id": args.id} if args.id else {})},
                out_dir=args.out,
                slug=f"library-{args.kind}",
                runtime_dir=args.runtime_dir,
                timeout_seconds=30.0,
            )
        elif args.command == "task":
            if args.task_action == "resume":
                result = execute_command(
                    "task_resume",
                    {"taskId": args.task_id, **({"retryFailed": True} if args.retry_failed else {}),
                     **({"confirmCloudAsr": True} if args.confirm_cloud_asr else {}),
                     **({"asrQuoteId": args.asr_quote_id} if args.asr_quote_id else {})},
                    out_dir=args.out,
                    slug=f"resume-{args.task_id[:12]}",
                    runtime_dir=args.runtime_dir,
                    timeout_seconds=240.0,
                )
            else:
                result = execute_command(
                    "task_status",
                    {"taskId": args.task_id},
                    runtime_dir=args.runtime_dir,
                    timeout_seconds=20.0,
                )
        else:
            raise BridgeError("UNKNOWN_COMMAND", "不支持的命令")
    except BridgeError as exc:
        print(json.dumps({"ok": False, "code": exc.code, "error": exc.message, **exc.extra}, ensure_ascii=False, indent=2))
        return 1

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get("ok") and result.get("persistence", {}).get("ok", True) else 1


if __name__ == "__main__":
    raise SystemExit(main())
