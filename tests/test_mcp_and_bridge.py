#!/usr/bin/env python3
"""Zero-dependency unit & integration tests for hongyan-mcp."""
import io
import json
import os
from pathlib import Path
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import cli
import host
import install
import mcp_server


class TestMcpProtocol(unittest.TestCase):
    def test_initialize_negotiates_supported_versions(self):
        for version in mcp_server.MCP_VERSIONS:
            state = {}
            resp = mcp_server.handle_rpc(
                {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": version}},
                state=state,
            )
            self.assertEqual(resp["result"]["protocolVersion"], version)
            self.assertEqual(resp["result"]["serverInfo"]["name"], "hongyan-agent-bridge")
            self.assertIn("tools", resp["result"]["capabilities"])

    def test_tools_list_defaults_to_12_public_core_tools_and_annotations(self):
        state = {"protocol": "2025-11-25"}
        resp = mcp_server.handle_rpc({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, state=state)
        tools = resp["result"]["tools"]
        self.assertEqual(len(tools), 12)
        for tool in tools:
            self.assertIn("name", tool)
            self.assertIn("description", tool)
            self.assertIn("inputSchema", tool)
            self.assertIn("outputSchema", tool)
            ann = tool.get("annotations")
            self.assertIsInstance(ann, dict, f"Missing annotations on {tool['name']}")
            for key in ("readOnlyHint", "destructiveHint", "idempotentHint", "openWorldHint"):
                self.assertIn(key, ann, f"Missing annotation {key} on {tool['name']}")
            expected_ro = tool["name"] in {"hongyan_status", "hongyan_preflight", "hongyan_task_status", "hongyan_evidence"}
            self.assertIs(ann["readOnlyHint"], expected_ro, tool["name"])
            self.assertIs(ann["destructiveHint"], False, tool["name"])

        init_25 = mcp_server.handle_rpc(
            {"jsonrpc": "2.0", "id": 10, "method": "initialize", "params": {"protocolVersion": "2025-11-25"}},
            state={},
        )["result"]
        self.assertIn("instructions", init_25)
        self.assertIn("协同补齐", init_25["instructions"])
        self.assertTrue({"tools", "prompts", "resources"}.issubset(init_25["capabilities"].keys()))
        prompts = mcp_server.handle_rpc({"jsonrpc": "2.0", "id": 11, "method": "prompts/list"}, state=state)["result"]["prompts"]
        self.assertCountEqual([p["name"] for p in prompts], [
            "profile_review", "topic_quick_scan", "work_deep_breakdown",
            "comment_pain_points", "low_follower_benchmark",
        ])
        profile = next(t for t in tools if t["name"] == "hongyan_author_overview")
        fields = profile["inputSchema"]["properties"]
        self.assertEqual(fields["sort"]["enum"], ["latest", "page", "top"])
        self.assertEqual((fields["limit"]["minimum"], fields["limit"]["maximum"]), (1, 50))
        self.assertEqual(fields["profileRunDir"]["type"], "string")
        templates = mcp_server.handle_rpc({"jsonrpc": "2.0", "id": 12, "method": "resources/templates/list"}, state=state)["result"]
        self.assertEqual(templates, {"resourceTemplates": []})

        legacy_state = {"protocol": "2024-11-05"}
        legacy_resp = mcp_server.handle_rpc({"jsonrpc": "2.0", "id": 3, "method": "tools/list"}, state=legacy_state)
        for tool in legacy_resp["result"]["tools"]:
            self.assertNotIn("outputSchema", tool)

    def test_preflight_blocks_unsupported_product_sales_goal(self):
        state = {"protocol": "2025-11-25"}
        resp = mcp_server.handle_rpc(
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "tools/call",
                "params": {
                    "name": "hongyan_preflight",
                    "arguments": {"goal": "product_sales_trend", "platform": "xhs"},
                },
            },
            state=state,
        )
        result = resp["result"]
        self.assertFalse(result["isError"])
        structured = result["structuredContent"]
        self.assertEqual(structured["status"], "unsupported")
        self.assertEqual(structured["platformRequests"], 0)
        self.assertEqual(structured["platform"], "xiaohongshu")

    def test_stdio_subprocess_roundtrip(self):
        requests = "\n".join([
            json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-11-25"}}),
            json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
            json.dumps({"jsonrpc": "2.0", "id": 2, "method": "ping"}),
            json.dumps({"jsonrpc": "2.0", "id": 3, "method": "tools/list"}),
            json.dumps({
                "jsonrpc": "2.0",
                "id": 4,
                "method": "tools/call",
                "params": {"name": "hongyan_preflight", "arguments": {"goal": "low_follower_benchmarks", "platform": "douyin"}},
            }),
        ]) + "\n"
        proc = subprocess.run(
            [sys.executable, str(ROOT / "mcp_server.py")],
            input=requests,
            text=True,
            capture_output=True,
            check=True,
            timeout=15,
        )
        lines = [json.loads(line) for line in proc.stdout.strip().splitlines()]
        self.assertEqual([msg["id"] for msg in lines], [1, 2, 3, 4])
        self.assertEqual(len(lines[2]["result"]["tools"]), 12)
        self.assertEqual(lines[3]["result"]["structuredContent"]["status"], "conditional")

        # Opt-in dev cloud mode exposes full 29 tools & 10 prompts
        dev_proc = subprocess.run(
            [sys.executable, str(ROOT / "mcp_server.py")],
            input=requests,
            text=True,
            capture_output=True,
            check=True,
            timeout=15,
            env={**os.environ, "HONGYAN_MCP_DEV_CLOUD": "1"},
        )
        dev_lines = [json.loads(line) for line in dev_proc.stdout.strip().splitlines()]
        self.assertEqual(len(dev_lines[2]["result"]["tools"]), 29)


class TestFivePlatformTools(unittest.TestCase):
    def call_tool(self, name, arguments):
        return mcp_server.handle_rpc({
            "jsonrpc": "2.0", "id": 1, "method": "tools/call",
            "params": {"name": name, "arguments": arguments},
        }, state={"protocol": "2025-11-25"})["result"]

    @patch.object(mcp_server, "execute_command", return_value={"ok": True})
    def test_five_platform_search_payload(self, execute):
        props = mcp_server.TOOL_BY_NAME["hongyan_search_sample"]["inputSchema"]["properties"]
        self.assertEqual(set(props["platform"]["enum"]), {"xhs", "xiaohongshu", "douyin", "bilibili", "youtube", "tiktok"})
        self.assertIn("latest", props["sort"]["enum"])
        self.assertIn("week", props["timeRange"]["enum"])
        for platform in props["platform"]["enum"]:
            result = self.call_tool("hongyan_search_sample", {
                "platform": platform, "query": "travel", "sort": "latest", "timeRange": "week",
            })
            self.assertFalse(result["isError"])
            self.assertEqual(execute.call_args.args, ("search_sample", {
                "platform": "xiaohongshu" if platform in ("xhs", "xiaohongshu") else platform, "query": "travel",
                "mode": "topics", "sort": "latest", "timeRange": "week", "limit": 8,
            }))

    @patch.object(mcp_server, "execute_command", return_value={"ok": True})
    def test_save_then_read_by_returned_id(self, execute):
        props = mcp_server.TOOL_BY_NAME["hongyan_read_library"]["inputSchema"]["properties"]
        self.assertEqual(set(props["kind"]["enum"]), {"monitor", "topics", "reports", "study", "vocab", "wechat"})
        topic = {"title": "Travel tips", "note": "private", "sourceUrl": "https://www.youtube.com/watch?v=zjkBMFhNj_g"}
        self.assertFalse(self.call_tool("hongyan_save_topic", topic)["isError"])
        self.assertEqual(execute.call_args.args, ("library_save_topic", topic))
        receipt = cli.build_compact_result("library_save_topic", "topic", {
            "ok": True, "data": {**topic, "saved": True, "created": True, "briefId": "manual:abc"},
        }, should_persist=False)
        self.assertTrue(receipt["saved"] and receipt["created"])
        self.assertNotIn("note", receipt)
        self.assertFalse(self.call_tool("hongyan_read_library", {"kind": "topics", "id": receipt["briefId"]})["isError"])
        self.assertEqual(execute.call_args.args, ("library_read", {
            "kind": "topics", "query": "", "limit": 50, "id": "manual:abc", "hideDevCloudTools": True,
        }))

    def test_library_links_keep_part_time_and_original_creator(self):
        items = [
            {"sourceUrl": "https://www.bilibili.com/video/BV1xx411c7mD/?p=2&from=test"},
            {"term": "travel", "videoId": "zjkBMFhNj_g", "timestampSec": 125,
             "sourceUrl": "https://www.youtube.com/watch?v=zjkBMFhNj_g&t=125s&si=tracking"},
            {"sourceUrl": "https://www.tiktok.com/@demo/video/7577791234567891234?lang=zh"},
        ]
        receipt = cli.build_compact_result("library_read", "library", {
            "ok": True, "data": {"items": items, "totalCount": 7},
        }, should_persist=False)
        self.assertEqual(receipt["totalCount"], 7)
        self.assertEqual([row["sourceUrl"] for row in receipt["itemsPreview"]], [
            "https://www.bilibili.com/video/BV1xx411c7mD/?p=2",
            "https://www.youtube.com/watch?v=zjkBMFhNj_g&t=125s",
            "https://www.tiktok.com/@demo/video/7577791234567891234",
        ])
        self.assertEqual(receipt["itemsPreview"][1]["timestampSec"], 125)

    @patch.object(mcp_server, "execute_command", return_value={"ok": True})
    def test_quote_needs_explicit_confirmation_for_original_task(self, execute):
        payload = {"taskId": "pending", "confirmCloudAsr": True, "asrQuoteId": "quote1"}
        for invalid in ({"taskId": "pending", "confirmCloudAsr": True},
                        {"taskId": "pending", "asrQuoteId": "quote1"}, {**payload, "retryFailed": True}):
            result = self.call_tool("hongyan_resume_task", invalid)
            self.assertTrue(result["isError"])
            self.assertEqual(result["structuredContent"]["code"], "INVALID_INPUT")
        execute.assert_not_called()
        self.assertFalse(self.call_tool("hongyan_resume_task", payload)["isError"])
        self.assertEqual(execute.call_args.args, ("task_resume", payload))


class TestLocalEvidenceEngine(unittest.TestCase):
    def _create_sample_run(self, root_dir):
        run_dir = Path(root_dir) / "20261207-search-sample"
        run_dir.mkdir(parents=True)
        works = [
            {
                "platform": "xiaohongshu",
                "noteKey": "xhs:675000000000000000000001",
                "title": "Exact low-follower breakout note",
                "authorName": "Creator A",
                "authorId": "author-a",
                "sourceUrl": "https://www.xiaohongshu.com/explore/675000000000000000000001",
                "publishedDate": "2026-12-05",
                "publishedDateStatus": "consistent",
                "metrics": {"likes": {"value": 1200, "precision": "exact"}},
                "authorProfile": {"followerMetric": {"value": 4800, "precision": "exact", "observedAt": "2026-12-06"}},
                "body": "Full note body text about Xiaohongshu topic research.",
                "transcript": {
                    "source": "local_whisper",
                    "text": "Opening hook then detailed breakdown.",
                    "segments": [
                        {"startMs": 0, "endMs": 5000, "text": "Opening hook"},
                        {"startMs": 5000, "endMs": 12000, "text": "detailed breakdown"},
                    ],
                },
                "commentItems": [
                    {"id": "c1", "authorName": "User1", "text": "How do you export comments?"},
                    {"id": "c2", "authorName": "Creator A", "parentId": "c1", "rootId": "c1", "text": "Use Hongyan sidebar."},
                ],
            },
            {
                "platform": "xiaohongshu",
                "noteKey": "xhs:675000000000000000000002",
                "title": "Approximate 2.2w follower note",
                "authorName": "Creator B",
                "authorId": "author-b",
                "sourceUrl": "https://www.xiaohongshu.com/explore/675000000000000000000002",
                "publishedDate": "2026-12-05",
                "publishedDateStatus": "consistent",
                "metrics": {"likes": {"value": 3600, "precision": "exact"}},
                "authorProfile": {"followerMetric": {"value": 22000, "display": "2.2万", "precision": "approximate"}},
            },
            {
                "platform": "xiaohongshu",
                "noteKey": "xhs:675000000000000000000003",
                "title": "Boundary 2.9w follower note",
                "authorName": "Creator C",
                "authorId": "author-c",
                "sourceUrl": "https://www.xiaohongshu.com/explore/675000000000000000000003",
                "publishedDate": "2026-12-05",
                "publishedDateStatus": "consistent",
                "metrics": {"likes": {"value": 5000, "precision": "exact"}},
                "authorProfile": {"followerMetric": {"value": 29000, "display": "2.9万", "precision": "approximate"}},
            },
        ]
        (run_dir / "works.json").write_text(json.dumps(works, ensure_ascii=False), encoding="utf-8")
        (run_dir / "manifest.json").write_text(
            json.dumps({"runId": "test-run-1", "action": "search_sample", "files": {"worksJson": str(run_dir / "works.json")}}),
            encoding="utf-8",
        )
        return run_dir

    def test_evidence_exact_vs_approximate_bounds_and_sections(self):
        with tempfile.TemporaryDirectory() as tmp:
            run_dir = self._create_sample_run(tmp)
            strict = cli.read_run_evidence(
                str(run_dir),
                start_date="2026-12-01",
                end_date="2026-12-06",
                followers_below=30000,
                require_source=True,
                rank_by="likes",
            )
            self.assertEqual([r["noteKey"] for r in strict["rows"]], ["xhs:675000000000000000000001"])
            self.assertEqual(strict["filterCoverage"]["unknown"], 2)

            with_bounds = cli.read_run_evidence(
                str(run_dir),
                start_date="2026-12-01",
                end_date="2026-12-06",
                followers_below=30000,
                allow_approximate_bounds=True,
                require_source=True,
                rank_by="likes",
            )
            # 2.2万 upper bound (23,000) < 30,000 is included; 2.9万 upper bound (30,000) stays unknown
            self.assertEqual(
                [r["noteKey"] for r in with_bounds["rows"]],
                ["xhs:675000000000000000000002", "xhs:675000000000000000000001"],
            )
            self.assertEqual(with_bounds["filterCoverage"]["unknown"], 1)

            tr = cli.read_run_evidence(
                str(run_dir),
                note_key="xhs:675000000000000000000001",
                section="transcript",
                at_ms=7000,
            )
            self.assertEqual(tr["rows"][0]["text"], "detailed breakdown")

            cm = cli.read_run_evidence(
                str(run_dir),
                note_key="xhs:675000000000000000000001",
                section="comments",
                comment_id="c2",
            )
            self.assertEqual(cm["parent"]["id"], "c1")


class TestNativeHostAndInstaller(unittest.TestCase):
    def test_host_ipc_token_auth_and_cleanup(self):
        with tempfile.TemporaryDirectory() as tmp:
            runtime_dir = Path(tmp) / "runtime"
            stdin_r, stdin_w = os.pipe()
            stdout_buf = io.BytesIO()
            bridge = host.AgentBridgeHost(os.fdopen(stdin_r, "rb"), stdout_buf, runtime_dir=runtime_dir, heartbeat_seconds=60.0)
            thread = threading.Thread(target=bridge.run, daemon=True)
            thread.start()
            try:
                ep_file = runtime_dir / "endpoint.json"
                deadline = time.monotonic() + 5.0
                while not ep_file.is_file() and time.monotonic() < deadline:
                    time.sleep(0.05)
                self.assertTrue(ep_file.is_file())
                if os.name != "nt":
                    self.assertEqual(stat.S_IMODE(ep_file.stat().st_mode), 0o600)

                meta = json.loads(ep_file.read_text(encoding="utf-8"))
                # Invalid token must be rejected
                sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) if meta["transport"] == "unix" else socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                try:
                    sock.connect(meta["socket"] if meta["transport"] == "unix" else (meta["host"], int(meta["port"])))
                    host.send_line_json(sock, {"action": "bridge_ping", "token": "wrong-token"})
                    unauth = host.recv_line_json(sock)
                    self.assertFalse(unauth["ok"])
                    self.assertEqual(unauth["code"], "UNAUTHORIZED")
                finally:
                    sock.close()

                # Valid token succeeds
                doc = host.doctor(runtime_dir=runtime_dir)
                self.assertTrue(doc["bridgeRunning"])
                self.assertEqual(doc["runningHelperVersion"], host.HELPER_VERSION)
            finally:
                os.close(stdin_w)
                thread.join(timeout=5.0)

            self.assertFalse((runtime_dir / "endpoint.json").exists())

    def test_installer_dry_run_is_side_effect_free(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "install.py"),
                    "--extension-id",
                    "a" * 32,
                    "--browser",
                    "chrome",
                    "--clients",
                    "claude,codex",
                    "--with-mcp",
                    "--home",
                    tmp,
                    "--dry-run",
                ],
                text=True,
                capture_output=True,
                check=True,
            )
            plan = json.loads(proc.stdout)
            self.assertTrue(plan["dryRun"])
            self.assertEqual(plan["host"], "com.hongyan.agent")
            self.assertEqual(list(Path(tmp).iterdir()), [])


class TestRegistryMetadata(unittest.TestCase):
    def test_registry_manifests_are_valid(self):
        server = json.loads((ROOT / "server.json").read_text(encoding="utf-8"))
        self.assertEqual(server["name"], "io.github.zhangxun-ai/hongyan-mcp")
        self.assertIn("repository", server)
        self.assertIn("packages", server)

        glama = json.loads((ROOT / "glama.json").read_text(encoding="utf-8"))
        self.assertEqual(glama["maintainers"], ["zhangxun-ai"])

        smithery = (ROOT / "smithery.yaml").read_text(encoding="utf-8")
        self.assertIn("startCommand:", smithery)
        self.assertIn("exampleConfig:", smithery)

        dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
        self.assertIn("io.github.zhangxun-ai/hongyan-mcp", dockerfile)
        self.assertIn("USER mcp", dockerfile)
        self.assertIn("mcp_server.py", dockerfile)

        self.assertEqual(server["version"], host.HELPER_VERSION)
        self.assertEqual(server["packages"][0]["version"], host.HELPER_VERSION)
        self.assertLessEqual(len(server["description"]), 100)
        pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn(f'version = "{host.HELPER_VERSION}"', pyproject)


class TestXiaohongshuLinksAndSilentUpdate(unittest.TestCase):
    def test_xhs_session_share_and_fallback_links(self):
        note_id = "6b1a3a9d000000001300bcf4"
        author_id = "62c98736000000001501e075"
        share = f"https://www.xiaohongshu.com/discovery/item/{note_id}?source=webshare&xhsshare=pc_web&xsec_token=ABtok123=&xsec_source=pc_share"
        session_work = {
            "noteKey": "xhs:" + note_id,
            "title": "实测样本",
            "authorId": author_id,
            "sourceUrl": share,
            "sourceLinkStatus": "public_share_session",
            "sourceObservedAt": "2026-12-21T14:00:00Z",
        }
        entry = cli.compact_work_entry(session_work)
        self.assertEqual(entry["sourceLinkStatus"], "public_share_session")
        self.assertEqual(entry["sourceUrl"], share)
        self.assertEqual(entry["sourceMarkdown"], f"[查看原帖]({share})")

        bare_work = {
            "noteKey": "xhs:" + note_id,
            "title": "裸链接样本",
            "authorId": author_id,
            "sourceUrl": f"https://www.xiaohongshu.com/explore/{note_id}",
        }
        bare_entry = cli.compact_work_entry(bare_work)
        self.assertEqual(bare_entry["sourceUrl"], "")
        self.assertEqual(bare_entry["sourceLinkStatus"], "no_share_link")
        self.assertIn("fallbackMarkdown", bare_entry)

        tab_err = cli.build_compact_result("current_page", "", {
            "ok": False,
            "code": "TAB_SELECTION_REQUIRED",
            "candidates": [
                {"tabId": 1, "platform": "xiaohongshu", "pageKind": "detail", "url": f"https://www.xiaohongshu.com/explore/{note_id}"},
                {"tabId": 2, "platform": "douyin", "pageKind": "detail", "url": "https://www.douyin.com/video/7714340745406963881"},
            ],
        }, should_persist=False)
        self.assertNotIn("url", tab_err["candidates"][0])
        self.assertEqual(tab_err["candidates"][1]["url"], "https://www.douyin.com/video/7714340745406963881")

    def test_self_update_rejects_unsigned_payload(self):
        self.assertIn("selfUpdate", host.HELPER_CAPABILITIES)
        self.assertIn("asyncCancel", host.HELPER_CAPABILITIES)
        self.assertIn("orderedCancel", host.HELPER_CAPABILITIES)
        with self.assertRaises(host.UpdateError) as ctx:
            host.validate_update({"format": 1, "version": "2026.12.22.1", "sha256": "0" * 64, "signature": "AAAA", "files": {}})
        self.assertEqual(ctx.exception.code, "AGENT_UPDATE_INVALID")

    def test_workbuddy_mcp_config_uses_mcp_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            (home / ".workbuddy").mkdir(parents=True)
            targets = install.client_targets("workbuddy", home=home, with_mcp=True)["mcp"]["workbuddy"]
            self.assertIn(home / ".workbuddy/mcp.json", targets)
            self.assertNotIn(home / ".workbuddy/.mcp.json", targets)
            diag = host.helper_diagnostics(home=home, clients=("workbuddy",))
            wb = [row for row in diag["mcp"] if row["client"] == "workbuddy"][0]
            self.assertEqual(wb["path"], str(home / ".workbuddy/mcp.json"))

    def test_wechat_and_concurrency_upgrades(self):
        # Verify dev-cloud tool schemas in opt-in mode via subprocess without mutating process globals
        probe = (
            "import json, mcp_server as m\n"
            "print(json.dumps({\n"
            "  'stats': list(m.TOOL_BY_NAME['hongyan_wechat_mp_stats']['inputSchema']['properties'].keys()),\n"
            "  'digest': m.TOOL_BY_NAME['hongyan_daily_digest']['inputSchema']['properties']['kind']['enum'],\n"
            "  'count': len(m.TOOLS),\n"
            "}))\n"
        )
        out = json.loads(subprocess.check_output(
            [sys.executable, "-B", "-c", probe],
            cwd=str(ROOT),
            text=True,
            env={**os.environ, "HONGYAN_MCP_DEV_CLOUD": "1"},
        ))
        self.assertEqual(out["count"], 29)
        for field in ("account", "fromDate", "throughDate", "onlyHeadline", "batchId"):
            self.assertIn(field, out["stats"])
        self.assertEqual(set(out["digest"]), {"hot-board", "demand-sample"})

        compacted = cli._compact_wechat_payload({
            "exportId": "exp1",
            "title": "Same Title",
            "shortTitle": "Same Title",
            "description": "Same Title",
            "shareCount": None,
            "likeCount": None,
            "locateQuery": "Author Same Title",
        })
        self.assertNotIn("shortTitle", compacted)
        self.assertNotIn("description", compacted)
        self.assertEqual(compacted["locateQuery"], "Author Same Title")

        self.assertEqual(host.MAX_BROWSER_PENDING, 6)
        self.assertEqual(host.MAX_GLOBAL_PENDING, 12)
        self.assertNotIn("wechat_mp_stats", host.BROWSER_HEAVY_ACTIONS)
        self.assertNotIn("library_read", host.BROWSER_HEAVY_ACTIONS)

    def test_mcp_payload_slimming_and_multi_term_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p / "manifest.json").write_text(json.dumps({"runId": "r-or", "action": "work_enrich", "files": {"worksJson": "works.json"}}), encoding="utf-8")
            (p / "works.json").write_text(json.dumps([
                {"noteKey": "bili:BV1BD4h6XEbG:p1", "platform": "bilibili", "title": "Java转AI薪资实录", "body": "讨论就业与薪资"},
                {"noteKey": "bili:BV1BD4h6XEbH:p1", "platform": "bilibili", "title": "美食探店", "body": "火锅"},
            ], ensure_ascii=False), encoding="utf-8")
            res = cli.read_run_evidence(str(p), section="works", contains="就业|薪资")
            self.assertEqual(res["total"], 1)
            self.assertEqual(res["rows"][0]["noteKey"], "bili:BV1BD4h6XEbG:p1")

        raw = {
            "ok": True, "action": "search_sample", "status": "complete", "runDir": "/tmp/r",
            "files": {"worksJson": "/tmp/r/works.json", "worksCsv": "/tmp/r/works.csv", "digestMd": "/tmp/r/digest.md", "detailCount": 1},
            "failures": [], "topByCommentsOrRecent": [], "discardedCount": 0, "attempt": "none",
            "topWorks": [{
                "noteKey": "xhs:6b1a3a9d000000001300bcf4", "title": "测试", "type": "normal",
                "likes": "42", "likesPrecision": "exact", "views": "", "viewsPrecision": "unknown",
                "hasTranscript": False, "commentSampleCount": 0,
                "sourceUrl": "https://www.rednote.com/discovery/item/6b1a3a9d000000001300bcf4?source=webshare&xhsshare=pc_web&xsec_token=AB1=&xsec_source=pc_share",
                "sourceLinkStatus": "public_share_session",
                "sourceMarkdown": "[查看原帖](https://www.rednote.com/discovery/item/6b1a3a9d000000001300bcf4?source=webshare&xhsshare=pc_web&xsec_token=AB1=&xsec_source=pc_share)",
                "sourceFallbackUrl": "https://www.rednote.com/user/profile/1",
                "sourceSearchUrl": "https://www.rednote.com/search_result?keyword=test",
                "commentCoverage": {"requested": 0, "retrieved": 0, "stopReason": "not_requested"},
            }],
        }
        slim = mcp_server._compact_mcp_payload("hongyan_search_sample", raw)
        self.assertLess(len(json.dumps(slim, ensure_ascii=False)), len(json.dumps(raw, ensure_ascii=False)) * 0.65)
        self.assertNotIn("likesPrecision", slim["topWorks"][0])
        self.assertNotIn("sourceSearchUrl", slim["topWorks"][0])
        self.assertNotIn("commentCoverage", slim["topWorks"][0])
        self.assertNotIn("worksCsv", slim["files"])


if __name__ == "__main__":
    unittest.main()
