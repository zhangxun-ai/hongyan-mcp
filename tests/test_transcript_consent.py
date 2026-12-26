"""The lack of a transcript is evidence, not authorization to spend credits."""
from pathlib import Path
import unittest

import cli
import mcp_server as mcp


class TranscriptConsent(unittest.TestCase):
    def render(self, work, action="current_page"):
        preview = {}
        digest = cli.render_digest_markdown(
            action, {"works": [work]}, [work], cli.detect_work_gaps([work]),
            {"status": "complete"}, preview,
        )
        return digest, preview["digestPreview"]

    def test_missing_transcript_is_reported_without_instructions(self):
        item = {"noteKey": "bilibili:BV17", "title": "样例视频", "type": "video"}
        for text in self.render(item):
            self.assertIn("本次未取得逐字稿", text)
            self.assertNotIn("hongyan_enrich_works", text)
            self.assertNotIn("transcript=True", text)
        for text in self.render({**item, "type": "article"}):
            self.assertNotIn("本次未取得逐字稿", text)

    def test_existing_subtitles_and_explicit_failure_are_preserved(self):
        item = {"noteKey": "bilibili:BV17", "title": "样例", "type": "video"}
        for tr, expected in [({"text": "可用字幕"}, "可用字幕"),
                             ({"status": "unavailable", "error": "暂时不可用"}, "暂时不可用")]:
            digest, _ = self.render({**item, "transcript": tr})
            self.assertIn(expected, digest)
            self.assertNotIn("本次未取得逐字稿", digest)

    def test_mcp_and_skill_respect_transcription_scope(self):
        state = {"protocol": "2025-11-25"}
        tools = mcp.handle_rpc({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, state=state)["result"]["tools"]
        enrich = next(t for t in tools if t["name"] == "hongyan_enrich_works")
        self.assertIs(enrich["inputSchema"]["properties"]["transcript"]["default"], False)
        prompt = lambda name: mcp.render_prompt(name, {})["messages"][0]["content"]["text"]
        for text in [mcp.SERVER_INSTRUCTIONS, enrich["description"], prompt("work_deep_breakdown"),
                     (Path(__file__).resolve().parents[1] / "SKILL.md").read_text(encoding="utf-8")]:
            self.assertIn("用户明确授权", text)
            for old in ("立即自动调用", "无需等待用户", "应主动传 transcript=True"):
                self.assertNotIn(old, text)
        self.assertIn("transcript=False", prompt("comment_pain_points"))
