#!/usr/bin/env python3
"""Hongyan Native Messaging host (com.hongyan.agent) for local AI agents.

Bridges Chrome Native Messaging stdio frames to a user-private local IPC
endpoint (Unix domain socket chmod 0600 on macOS/Linux, authenticated loopback
endpoint on Windows). Zero third-party dependencies.
"""
import argparse
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import socket
import struct
import sys
import threading
import time

HOST_NAME = "com.hongyan.agent"
PROTOCOL_VERSION = 1
HELPER_VERSION = "2026.12.06.2"
HELPER_CAPABILITIES = ("asrQuoteId",)
MAX_IN_FRAME = 16 * 1024 * 1024
MAX_OUT_FRAME = 900 * 1024
HEARTBEAT_SECONDS = 25.0
DEFAULT_TIMEOUT_SECONDS = 240.0


def _safe_exists(path):
    try:
        return path.exists()
    except OSError:
        return False


def _safe_is_file(path):
    try:
        return path.is_file()
    except OSError:
        return False


def _safe_is_symlink(path):
    try:
        return path.is_symlink()
    except OSError:
        return False


def skill_targets(home, clients):
    """Keep existing Codex discovery paths without creating a second copy."""
    targets = []
    for client in clients:
        if client == "codex":
            paths = [home / folder / "skills/hongyan/SKILL.md" for folder in (".agents", ".codex")]
            targets.extend((client, p) for p in ([p for p in paths if _safe_exists(p) or _safe_is_symlink(p)] or paths[:1]))
        else:
            targets.append((client, home / ("." + client) / "skills/hongyan/SKILL.md"))
            if client == "workbuddy" and _safe_exists(home / ".codebuddy"):
                targets.append(("codebuddy", home / ".codebuddy/skills/hongyan/SKILL.md"))
    return targets


def _mcp_server_entry_state(client, path):
    try:
        if not path.exists():
            return "missing"
        raw = path.read_text(encoding="utf-8")
        if client == "codex":
            try:
                import tomllib
                parsed = tomllib.loads(raw)
                servers = parsed.get("mcp_servers")
                if isinstance(servers, dict) and "hongyan" in servers:
                    entry = servers["hongyan"]
                    return "configured" if isinstance(entry, dict) and entry.get("command") else "invalid"
                return "not_registered"
            except ImportError:
                if re.search(r"(?m)^\s*\[mcp_servers\.hongyan\]\s*(?:#.*)?$", raw):
                    return "configured"
                return "not_registered"
        parsed = json.loads(raw)
        servers = parsed.get("mcpServers") if isinstance(parsed, dict) else None
        if not isinstance(servers, dict) or "hongyan" not in servers:
            return "not_registered"
        entry = servers["hongyan"]
        return "configured" if isinstance(entry, dict) and entry.get("command") else "invalid"
    except Exception:
        return "unreadable"


def _mcp_diagnostics(home, clients):
    rows = []
    mapping = {
        "codex": home / ".codex/config.toml",
        "claude": home / ".claude.json",
        "workbuddy": home / ".workbuddy/.mcp.json",
    }
    for client in clients:
        if client not in mapping:
            continue
        path = mapping[client]
        rows.append({"client": client, "path": str(path), "state": _mcp_server_entry_state(client, path)})
        if client == "workbuddy" and _safe_exists(home / ".codebuddy"):
            cb_path = home / ".codebuddy/mcp.json"
            rows.append({"client": "codebuddy", "path": str(cb_path), "state": _mcp_server_entry_state("workbuddy", cb_path)})
    return rows


def helper_diagnostics(home=None, clients=("codex", "claude", "workbuddy")):
    """Compare files only. Host discovery and a successful read require a live client."""
    resolved_home = Path(home or Path.home())
    package = Path(__file__).resolve().with_name("SKILL.md")
    try:
        expected = hashlib.sha256(package.read_bytes()).hexdigest()
    except OSError:
        expected = None
    rows = []
    for client, path in skill_targets(resolved_home, clients):
        row = {"client": client, "path": str(path), "sha256": None, "documentsAsrQuoteId": None}
        try:
            data = path.read_bytes()
            row["sha256"] = hashlib.sha256(data).hexdigest()
            row["documentsAsrQuoteId"] = b"--asr-quote-id" in data
            state = ("current" if row["sha256"] == expected else "different") if expected else "unknown"
        except FileNotFoundError:
            state = "missing"
        except OSError:
            state = "unreadable"
        row["state"] = state
        row["action"] = {
            "current": "在客户端确认能发现并实际读取一次。",
            "different": "保留个人改动，对照随包技能合并差异，特别核对转录确认参数。",
            "missing": "如使用此客户端，请安装对应技能。",
            "unreadable": "检查技能文件是否可读。",
            "unknown": "随包技能不可读，请检查助手安装。",
        }[state]
        rows.append(row)
    cli_bin = resolved_home / ".local/bin" / ("hongyan.cmd" if os.name == "nt" else "hongyan")
    path_entries = {str(Path(p).expanduser()) for p in os.environ.get("PATH", "").split(os.pathsep) if p}
    return {"version": HELPER_VERSION, "protocolVersion": PROTOCOL_VERSION,
            "capabilities": list(HELPER_CAPABILITIES), "skillPath": str(package),
            "skillSha256": expected, "skills": rows,
            "mcp": _mcp_diagnostics(resolved_home, clients),
            "launcher": {"path": str(cli_bin), "exists": _safe_is_file(cli_bin),
                         "inPath": str(cli_bin.parent) in path_entries}}


def default_runtime_dir(system=None, home=None, env=None):
    system = system or sys.platform
    home = Path(home or Path.home())
    env = env or os.environ
    override = env.get("HONGYAN_AGENT_DIR")
    if override:
        return Path(override).expanduser()
    if system == "darwin":
        return home / "Library/Application Support/Hongyan/agent-bridge"
    if system == "win32":
        return Path(env.get("LOCALAPPDATA", home / "AppData/Local")) / "Hongyan/agent-bridge"
    return Path(env.get("XDG_DATA_HOME", home / ".local/share")) / "Hongyan/agent-bridge"


def endpoint_paths(runtime_dir=None, env=None, instance_id=None):
    env = env or os.environ
    base = Path(runtime_dir) if runtime_dir else default_runtime_dir(env=env)
    socket_override = env.get("HONGYAN_AGENT_SOCKET")
    sock_name = f"bridge-{instance_id}.sock" if instance_id else "bridge.sock"
    if socket_override:
        sock_path = Path(socket_override).expanduser()
    else:
        preferred = base / sock_name
        # macOS AF_UNIX sun_path is capped at 104 bytes; fall back to a short
        # uid-scoped socket path when the runtime directory path is long.
        if len(str(preferred).encode("utf-8")) >= 96 and os.name != "nt":
            digest = hashlib.sha256((str(base.resolve()) + ":" + (instance_id or "")).encode("utf-8")).hexdigest()[:12]
            uid = os.getuid() if hasattr(os, "getuid") else 0
            sock_path = Path(f"/tmp/hy-agent-{uid}-{digest}.sock")
        else:
            sock_path = preferred
    return {
        "dir": base,
        "socket": sock_path,
        "endpoint": base / "endpoint.json",
        "inbox": base / "inbox",
        "outbox": base / "outbox",
    }


def read_native_frame(stream):
    header = stream.read(4)
    if not header:
        return None
    if len(header) != 4:
        raise EOFError("Incomplete native message header")
    length = struct.unpack("@I", header)[0]
    if length <= 0 or length > MAX_IN_FRAME:
        raise ValueError(f"Invalid native message size: {length}")
    payload = stream.read(length)
    if len(payload) != length:
        raise EOFError("Incomplete native message body")
    return json.loads(payload.decode("utf-8"))


def write_native_frame(stream, message):
    encoded = json.dumps(message, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if len(encoded) > MAX_OUT_FRAME:
        raise ValueError(f"Outgoing native message exceeds limit ({len(encoded)} bytes)")
    stream.write(struct.pack("@I", len(encoded)))
    stream.write(encoded)
    stream.flush()


def recv_line_json(conn, max_bytes=MAX_OUT_FRAME):
    buf = bytearray()
    while len(buf) < max_bytes:
        chunk = conn.recv(65536)
        if not chunk:
            break
        nl = chunk.find(b"\n")
        if nl >= 0:
            buf.extend(chunk[:nl])
            break
        buf.extend(chunk)
    if not buf:
        return None
    return json.loads(buf.decode("utf-8"))


def send_line_json(conn, message):
    raw = (json.dumps(message, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
    conn.sendall(raw)


class AgentBridgeHost:
    def __init__(self, stdin_buf, stdout_buf, runtime_dir=None, heartbeat_seconds=HEARTBEAT_SECONDS):
        self.stdin_buf = stdin_buf
        self.stdout_buf = stdout_buf
        self.instance_id = secrets.token_hex(6)
        self.paths = endpoint_paths(runtime_dir, instance_id=self.instance_id)
        self.heartbeat_seconds = heartbeat_seconds
        self.token = secrets.token_hex(32)
        self.write_lock = threading.Lock()
        self.pending_lock = threading.Lock()
        self.pending = {}
        self.stop_event = threading.Event()
        self.server_sock = None
        self.transport = "unix" if hasattr(socket, "AF_UNIX") and os.name != "nt" else "tcp"
        self.tcp_port = None
        self.extension_info = {"connected": False}

    def send_native(self, message):
        with self.write_lock:
            write_native_frame(self.stdout_buf, message)

    def start_ipc_server(self):
        runtime_dir = self.paths["dir"]
        runtime_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        try:
            os.chmod(runtime_dir, 0o700)
        except OSError:
            pass
        for sub in ("inbox", "outbox"):
            sub_dir = self.paths[sub]
            sub_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
            try:
                os.chmod(sub_dir, 0o700)
            except OSError:
                pass
            for stale in sub_dir.glob("*.json"):
                try:
                    stale.unlink()
                except OSError:
                    pass

        if self.transport == "unix":
            sock_path = self.paths["socket"]
            sock_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            if sock_path.exists() or sock_path.is_symlink():
                sock_path.unlink()
            srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            old_umask = os.umask(0o177)
            try:
                srv.bind(str(sock_path))
                os.chmod(sock_path, 0o600)
            finally:
                os.umask(old_umask)
            srv.listen(16)
            srv.settimeout(0.5)
            self.server_sock = srv
            meta = {
                "protocolVersion": PROTOCOL_VERSION,
                "instanceId": self.instance_id,
                "transport": "unix",
                "socket": str(sock_path),
                "inbox": str(self.paths["inbox"]),
                "outbox": str(self.paths["outbox"]),
                "token": self.token,
                "pid": os.getpid(),
                "startedAt": int(time.time() * 1000),
            }
        else:
            srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            srv.bind(("127.0.0.1", 0))
            self.tcp_port = srv.getsockname()[1]
            srv.listen(16)
            srv.settimeout(0.5)
            self.server_sock = srv
            meta = {
                "protocolVersion": PROTOCOL_VERSION,
                "instanceId": self.instance_id,
                "transport": "tcp",
                "host": "127.0.0.1",
                "port": self.tcp_port,
                "inbox": str(self.paths["inbox"]),
                "outbox": str(self.paths["outbox"]),
                "token": self.token,
                "pid": os.getpid(),
                "startedAt": int(time.time() * 1000),
            }

        endpoint_file = self.paths["endpoint"]
        tmp = endpoint_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        os.replace(tmp, endpoint_file)
        try:
            os.chmod(endpoint_file, 0o600)
        except OSError:
            pass

    def cleanup_ipc(self):
        if self.server_sock:
            try:
                self.server_sock.close()
            except OSError:
                pass
            self.server_sock = None
        if self.transport == "unix":
            sock_path = self.paths["socket"]
            try:
                if sock_path.exists() or sock_path.is_symlink():
                    sock_path.unlink()
            except OSError:
                pass
        # Only remove shared endpoint.json and maildrop files if we are still the active owner
        # (prevents closing an auxiliary Chrome window from breaking a live Ego Lite bridge).
        ep = self.paths["endpoint"]
        is_owner = False
        try:
            if ep.is_file():
                current = json.loads(ep.read_text(encoding="utf-8"))
                is_owner = current.get("instanceId") == self.instance_id
        except Exception:
            is_owner = False
        if is_owner:
            try:
                ep.unlink()
            except OSError:
                pass
            for sub in ("inbox", "outbox"):
                sub_dir = self.paths[sub]
                if sub_dir.is_dir():
                    for stale in sub_dir.glob("*"):
                        try:
                            stale.unlink()
                        except OSError:
                            pass

    def process_ipc_request(self, req):
        if not isinstance(req, dict):
            return {"ok": False, "code": "INVALID_REQUEST", "error": "请求格式无效"}
        supplied_token = str(req.get("token") or "")
        if not hmac.compare_digest(supplied_token, self.token):
            return {"ok": False, "code": "UNAUTHORIZED", "error": "本机连接凭证无效"}

        action = str(req.get("action") or "")
        if action == "bridge_ping":
            return {
                "ok": True,
                "helperVersion": HELPER_VERSION,
                "helperCapabilities": list(HELPER_CAPABILITIES),
                "protocolVersion": PROTOCOL_VERSION,
                "pid": os.getpid(),
                "transport": self.transport,
                "extension": self.extension_info,
            }

        request_id = str(req.get("requestId") or secrets.token_hex(16))
        need = req.get("requiredCapability")
        if need and need not in self.extension_info.get("capabilities", []):
            return {"ok": False, "code": "BRIDGE_UPDATE_REQUIRED", "error": "扩展未确认支持此操作，请更新并重新连接。"}
        timeout = float(req.get("timeoutSeconds") or DEFAULT_TIMEOUT_SECONDS)
        timeout = max(5.0, min(timeout, 600.0))
        payload = req.get("payload") if isinstance(req.get("payload"), dict) else {}

        event = threading.Event()
        holder = {}
        with self.pending_lock:
            self.pending[request_id] = (event, holder)

        try:
            try:
                self.send_native({
                    "type": "request",
                    "protocolVersion": PROTOCOL_VERSION,
                    "requestId": request_id,
                    "action": action,
                    "payload": payload,
                })
            except Exception as exc:
                return {
                    "ok": False,
                    "code": "BRIDGE_SEND_FAILED",
                    "error": f"发送到红研扩展失败：{exc}",
                }

            if not event.wait(timeout):
                try:
                    self.send_native({
                        "type": "cancel",
                        "protocolVersion": PROTOCOL_VERSION,
                        "requestId": request_id,
                    })
                except Exception:
                    pass
                return {
                    "ok": False,
                    "code": "REQUEST_TIMEOUT",
                    "error": "等待红研扩展响应超时，请先查询任务状态",
                }

            return holder.get("response") or {
                "ok": False,
                "code": "BRIDGE_DISCONNECTED",
                "error": "红研扩展连接已断开",
            }
        finally:
            with self.pending_lock:
                self.pending.pop(request_id, None)

    def handle_ipc_client(self, conn):
        try:
            conn.settimeout(10.0)
            req = recv_line_json(conn)
            response = self.process_ipc_request(req)
            send_line_json(conn, response)
        except Exception:
            try:
                send_line_json(conn, {
                    "ok": False,
                    "code": "IPC_ERROR",
                    "error": "本机桥接通信异常",
                })
            except Exception:
                pass
        finally:
            try:
                conn.close()
            except OSError:
                pass

    def handle_fs_request(self, req_file):
        req_id = req_file.name[:-len(".req.json")]
        out_file = self.paths["outbox"] / f"{req_id}.res.json"
        try:
            if req_file.is_symlink():
                return
            req = json.loads(req_file.read_text(encoding="utf-8"))
        except Exception:
            req = None
        finally:
            try:
                req_file.unlink()
            except OSError:
                pass
        response = self.process_ipc_request(req)
        tmp = out_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(response, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        os.replace(tmp, out_file)

    def fs_ipc_loop(self):
        seen = set()
        while not self.stop_event.wait(0.05):
            inbox = self.paths["inbox"]
            if not inbox.is_dir():
                continue
            for item in list(inbox.glob("*.req.json")):
                if item.name in seen:
                    continue
                seen.add(item.name)
                worker = threading.Thread(
                    target=self._run_fs_worker,
                    args=(item, seen),
                    daemon=True,
                )
                worker.start()

    def _run_fs_worker(self, item, seen):
        try:
            self.handle_fs_request(item)
        finally:
            seen.discard(item.name)

    def accept_loop(self):
        while not self.stop_event.is_set():
            try:
                conn, _ = self.server_sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            worker = threading.Thread(target=self.handle_ipc_client, args=(conn,), daemon=True)
            worker.start()

    def heartbeat_loop(self):
        while not self.stop_event.wait(self.heartbeat_seconds):
            try:
                self.send_native({
                    "type": "ping",
                    "protocolVersion": PROTOCOL_VERSION,
                    "ts": int(time.time() * 1000),
                })
            except Exception:
                self.stop_event.set()
                break

    def dispatch_native_message(self, msg):
        if not isinstance(msg, dict):
            return
        msg_type = msg.get("type")
        if msg_type == "hello":
            self.extension_info = {
                "connected": True,
                "version": str(msg.get("version") or ""),
                "extensionId": str(msg.get("extensionId") or ""),
                "capabilities": msg["capabilities"] if isinstance(msg.get("capabilities"), list) else [],
                "ts": int(time.time() * 1000),
            }
            self.send_native({
                "type": "hello_ack",
                "helperVersion": HELPER_VERSION,
                "helperCapabilities": list(HELPER_CAPABILITIES),
                "protocolVersion": PROTOCOL_VERSION,
                "pid": os.getpid(),
                "transport": self.transport,
            })
            return
        if msg_type == "pong":
            self.extension_info["lastPongAt"] = int(time.time() * 1000)
            return
        if msg_type == "ping":
            self.send_native({
                "type": "pong",
                "protocolVersion": PROTOCOL_VERSION,
                "ts": int(time.time() * 1000),
            })
            return
        if msg_type == "response":
            request_id = str(msg.get("requestId") or "")
            with self.pending_lock:
                entry = self.pending.pop(request_id, None)
            if entry:
                event, holder = entry
                holder["response"] = msg.get("result") if isinstance(msg.get("result"), dict) else {
                    "ok": False,
                    "code": "INVALID_RESPONSE",
                    "error": "红研扩展返回了无效响应",
                }
                event.set()

    def run(self):
        self.start_ipc_server()
        accept_thread = threading.Thread(target=self.accept_loop, daemon=True)
        fs_thread = threading.Thread(target=self.fs_ipc_loop, daemon=True)
        heartbeat_thread = threading.Thread(target=self.heartbeat_loop, daemon=True)
        accept_thread.start()
        fs_thread.start()
        heartbeat_thread.start()
        try:
            self.send_native({
                "type": "ready",
                "protocolVersion": PROTOCOL_VERSION,
                "pid": os.getpid(),
                "transport": self.transport,
            })
            while not self.stop_event.is_set():
                msg = read_native_frame(self.stdin_buf)
                if msg is None:
                    break
                self.dispatch_native_message(msg)
        except (EOFError, BrokenPipeError, OSError):
            pass
        finally:
            self.stop_event.set()
            with self.pending_lock:
                for event, holder in self.pending.values():
                    holder["response"] = {
                        "ok": False,
                        "code": "BRIDGE_DISCONNECTED",
                        "error": "浏览器已关闭或红研扩展连接已断开",
                    }
                    event.set()
                self.pending.clear()
            self.cleanup_ipc()


def doctor(runtime_dir=None):
    paths = endpoint_paths(runtime_dir)
    endpoint_file = paths["endpoint"]
    result = {
        "ok": True,
        "host": HOST_NAME,
        "helper": helper_diagnostics(),
        "protocolVersion": PROTOCOL_VERSION,
        "python": sys.executable,
        "pythonVersion": sys.version.split()[0],
        "runtimeDir": str(paths["dir"]),
        "endpointFile": str(endpoint_file),
        "bridgeRunning": False,
    }
    if _safe_is_file(endpoint_file):
        try:
            meta = json.loads(endpoint_file.read_text(encoding="utf-8"))
            transport = meta.get("transport")
            if transport == "unix":
                sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                sock.settimeout(3.0)
                sock.connect(meta["socket"])
            else:
                sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                sock.settimeout(3.0)
                sock.connect((meta["host"], int(meta["port"])))
            try:
                send_line_json(sock, {"action": "bridge_ping", "token": meta.get("token", "")})
                reply = recv_line_json(sock)
                if isinstance(reply, dict) and reply.get("ok"):
                    result["bridgeRunning"] = True
                    result["runningHelperVersion"] = reply.get("helperVersion")
                    result["runningHelperCapabilities"] = reply.get("helperCapabilities") or []
                    result["extension"] = reply.get("extension") or {}
            finally:
                sock.close()
        except Exception as exc:
            result["bridgeError"] = str(exc)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description="Hongyan AI Agent Native Messaging Host")
    parser.add_argument("--doctor", action="store_true", help="Inspect host environment and active bridge status")
    parser.add_argument("--runtime-dir", help="Override runtime directory (for isolated QA)")
    args, _unknown = parser.parse_known_args(argv)
    if args.doctor:
        print(json.dumps(doctor(args.runtime_dir), ensure_ascii=False, indent=2))
        return 0
    host = AgentBridgeHost(sys.stdin.buffer, sys.stdout.buffer, runtime_dir=args.runtime_dir)
    host.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
