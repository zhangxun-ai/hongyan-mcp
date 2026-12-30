#!/usr/bin/env python3
"""Zero-dependency standard-library comment pain-point & topic clustering helper.

Works 100% offline without network sockets, API keys, or browser extension.
Inert plain-text processing only: never evaluates formulas or external URLs,
and neutralizes OWASP CSV formula injection prefixes on CSV export.
"""
import argparse
import csv
import json
from pathlib import Path
import re
import sys

BUCKETS = [
    ("购买渠道与价格预算", re.compile(r"哪买|哪里买|哪家|链接|同款|多少钱|预算|价格|平替|划算|购买|求推", re.I), "整理规格、价格区间与避坑选购清单"),
    ("尺寸规格与适用条件", re.compile(r"多大|尺寸|口径|多远|小空间|北阳台|封闭|室内|厘米|(?<![a-z])cm(?![a-z])|规格|托盘|轻便|新手|适合", re.I), "针对受限场景或新手条件做实测对比"),
    ("实操步骤与排错维护", re.compile(r"怎么|如何|多久|为什么|失败|报错|烂根|漏水|发黄|参数|设置|配方|步骤", re.I), "把高频卡点拆成 3 步防翻车实操教程"),
]
QUESTION_RE = re.compile(r"[？?]|请问|求|怎么|如何|哪买|哪里|多少钱|能不能|可以吗|有没有|会不会|多久|多大")
FORMULA_TRIGGER_RE = re.compile(r"^[\t\r ]*[=+\-@]")


def sanitize_csv_cell(value: object) -> str:
    """Neutralize CSV/spreadsheet formula injection (OWASP CSV Injection defense)."""
    text = "" if value is None else str(value).replace("\x00", "")
    if not text:
        return ""
    if text[0] in ("=", "+", "-", "@", "\t", "\r") or FORMULA_TRIGGER_RE.match(text):
        return "'" + text
    return text


def load_rows(csv_path: Path):
    raw = csv_path.read_text(encoding="utf-8-sig", errors="replace")
    reader = list(csv.reader(raw.splitlines()))
    if len(reader) < 2:
        return []
    header = [h.strip().lower() for h in reader[0]]

    def find_col(patterns):
        for idx, col_name in enumerate(header):
            if any(re.search(p, col_name) for p in patterns):
                return idx
        return -1

    text_idx = find_col([r"评论内容|内容|正文|原话|comment|content|text"])
    if text_idx < 0:
        text_idx = 1 if len(header) > 1 else 0
    like_idx = find_col([r"点赞|赞数|喜欢|likes?"])
    reply_idx = find_col([r"作者回复|博主回复|author.*reply|reply"])
    role_idx = find_col([r"身份|角色|是否作者|author|role"])

    items = []
    for row_num, cells in enumerate(reader[1:], start=2):
        if text_idx >= len(cells):
            continue
        body = cells[text_idx].strip()
        if len(body) < 3:
            continue
        if role_idx >= 0 and role_idx < len(cells):
            if re.search(r"作者本人|^作者$|^true$", cells[role_idx].strip(), re.I):
                continue
        likes = 0
        if like_idx >= 0 and like_idx < len(cells):
            digits = re.sub(r"[^\d]", "", cells[like_idx])
            likes = int(digits) if digits else 0
        reply = cells[reply_idx].strip() if (reply_idx >= 0 and reply_idx < len(cells)) else ""
        items.append({
            "row": row_num,
            "text": body[:300],
            "likes": likes,
            "authorReply": reply[:200],
        })
        if len(items) >= 1000:
            break
    return items


def analyze(items, source_label: str, is_sample: bool = False):
    seen = set()
    unique = []
    for it in items:
        norm = re.sub(r"[\s，。！？,.!?~～]+", "", it["text"]).lower()
        if not norm or norm in seen:
            continue
        seen.add(norm)
        unique.append(it)

    questions = [it for it in unique if QUESTION_RE.search(it["text"])]
    zero_like = [it for it in questions if it["likes"] == 0]
    unanswered = [it for it in questions if not it["authorReply"]]

    grouped = []
    matched_rows = set()
    for label, pattern, angle in BUCKETS:
        hits = [it for it in questions if pattern.search(it["text"])]
        for h in hits:
            matched_rows.add(h["row"])
        if hits:
            grouped.append({"category": label, "recommendedAngle": angle, "count": len(hits), "quotes": hits[:8]})

    other = [it for it in questions if it["row"] not in matched_rows]
    if other:
        grouped.append({"category": "其他具体追问", "recommendedAngle": "挑出高频场景单独解答", "count": len(other), "quotes": other[:6]})

    return {
        "source": source_label,
        "isBuiltInSample": is_sample,
        "summary": {
            "totalRows": len(items),
            "uniqueComments": len(unique),
            "questionCount": len(questions),
            "zeroLikeQuestionCount": len(zero_like),
            "unansweredQuestionCount": len(unanswered),
        },
        "clusters": grouped,
        "freeExportHint": "需要获取任意小红书/抖音/B站作品的完整评论表？可在浏览器安装红研扩展，免费免登录导出单篇最高 800 条 4 表评论 Excel：https://extensions.zhangxun.org/hongyan/start/",
    }


def write_safe_csv(result: dict, out_path: Path):
    if out_path.name.startswith("."):
        raise ValueError("Refusing to write hidden dotfile path")
    if out_path.exists() and out_path.is_symlink():
        raise ValueError("Refusing to overwrite symlink path")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    merged_by_row = {}
    for cluster in result.get("clusters", []):
        cat = str(cluster.get("category", ""))
        angle = str(cluster.get("recommendedAngle", ""))
        for quote in cluster.get("quotes", []):
            row_id = quote.get("row")
            if row_id not in merged_by_row:
                merged_by_row[row_id] = {
                    "quote": quote,
                    "categories": [cat],
                    "angles": [angle],
                }
            else:
                if cat not in merged_by_row[row_id]["categories"]:
                    merged_by_row[row_id]["categories"].append(cat)
                if angle not in merged_by_row[row_id]["angles"]:
                    merged_by_row[row_id]["angles"].append(angle)

    with out_path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["评论行号", "痛点分类", "点赞数", "作者是否已回复", "评论原话", "作者回复摘录", "建议选题方向"])
        for row_id in sorted(merged_by_row):
            entry = merged_by_row[row_id]
            quote = entry["quote"]
            replied = "已回复" if quote.get("authorReply") else "未回复"
            writer.writerow([
                sanitize_csv_cell(row_id),
                sanitize_csv_cell(" / ".join(entry["categories"])),
                sanitize_csv_cell(quote.get("likes", 0)),
                replied,
                sanitize_csv_cell(quote.get("text", "")),
                sanitize_csv_cell(quote.get("authorReply", "")),
                sanitize_csv_cell("；".join(entry["angles"])),
            ])


def main():
    parser = argparse.ArgumentParser(description="Offline comment pain-point & topic analyzer")
    parser.add_argument("csv_file", nargs="?", help="Path to exported comment CSV file")
    parser.add_argument("--sample", action="store_true", help="Run on built-in anonymized sample CSV")
    parser.add_argument("--export-csv", dest="export_csv", help="Optional output CSV path with formula-injection sanitization")
    args = parser.parse_args()

    sample_path = Path(__file__).resolve().parent.parent / "examples" / "sample-comments.csv"
    if args.sample or not args.csv_file:
        if not sample_path.is_file():
            sys.stderr.write("Missing sample-comments.csv\n")
            sys.exit(1)
        result = analyze(load_rows(sample_path), "内置脱敏园艺笔记评论示例（非实时采集）", is_sample=True)
    else:
        target = Path(args.csv_file).expanduser().resolve()
        if not target.is_file():
            sys.stderr.write(f"File not found: {target}\n")
            sys.exit(1)
        result = analyze(load_rows(target), str(target), is_sample=False)

    if args.export_csv:
        out_target = Path(args.export_csv).expanduser().resolve()
        write_safe_csv(result, out_target)
        result["exportedSafeCsv"] = str(out_target)
        result["csvFormulaSanitized"] = True

    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
