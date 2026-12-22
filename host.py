#!/usr/bin/env python3
"""Hongyan Native Messaging host (com.hongyan.agent) for local AI agents.

Bridges Chrome Native Messaging stdio frames to a user-private local IPC
endpoint (Unix domain socket chmod 0600 on macOS/Linux, authenticated loopback
endpoint on Windows). Zero third-party dependencies.
"""
import argparse
import base64
import binascii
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
import tempfile
import threading
import time

HOST_NAME = "com.hongyan.agent"
PROTOCOL_VERSION = 1
HELPER_VERSION = "2026.12.22.13"
HELPER_CAPABILITIES = ("asrQuoteId", "xhsSessionShare", "selfUpdate", "asyncCancel", "orderedCancel")
MANAGED_UPDATE_FILES = ("host.py", "cli.py", "mcp_server.py", "SKILL.md", "README.md")
MAX_UPDATE_FILE_BYTES = 512 * 1024
MAX_UPDATE_TOTAL_BYTES = 2 * 1024 * 1024
# RSA-3072 public key; the private key never enters the repository or extension.
UPDATE_PUBLIC_KEY = (int(
    "8274631c1455b8b1c3bc7f8761f6efd81917272e6a5baa9f2368145974330a99"
    "9da03b52cac45bea6e8dc60a46043a9bd8e6501504433a016aa034ada375ae6e"
    "31e24b9dfcca307f18b39a33fdd34e1f74cbba4dbdbabf7ca828aa10cdf146c4"
    "9db9c7faacff1cd431c2cb86f2f8d27de9092836000bfe424e35e206217a3e97"
    "241436fcb357f6a881edeea390d2246533058dc5adbca6c7ceb3368b8a38c677"
    "a3c1a0e88217b26fb73c3fa440038bb810c76627b6881c594e7dec0ab7723b71"
    "4f58b4f9e7b869dc3f0572a9493bb8106bbd1c583e4afaaae713db26e4b1925d"
    "bb899a5c2ef6cd447a5aa01de9dbec279dc2af9a4ac971add6646709cf8db05e"
    "cd7443c2800a6b001b65f4fbad39b1df314714f0e2c652b4c9832f9bed0554f9"
    "e272f8c499208476f7d54c0881c97cad8b7bd4133274fbbc37343c1b76ef7f01"
    "558ba34b5202e311a0511216ae990cce4df7921bd4fe2667e9076e71f8f2501f"
    "2f71e599398793f6fe4d22bdb7238c633f4f732492098e650b39f62f658bf66b", 16), 65537)
SHA256_DIGEST_INFO = bytes.fromhex("3031300d060960864801650304020105000420")
MAX_IN_FRAME = 16 * 1024 * 1024
MAX_OUT_FRAME = 900 * 1024
HEARTBEAT_SECONDS = 25.0
DEFAULT_TIMEOUT_SECONDS = 240.0


class UpdateError(Exception):
    def __init__(self, code, message=""):
        super().__init__(message or code)
        self.code = code


def parse_helper_version(value):
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}\.\d{1,2}\.\d{1,2}(?:\.\d+)?", value.strip()):
        return None
    parts = [int(p) for p in value.strip().split(".")]
    while len(parts) < 4:
        parts.append(0)
    return tuple(parts)


def update_manifest_digest(decoded_files):
    lines = []
    for name in sorted(MANAGED_UPDATE_FILES):
        raw = decoded_files[name]
        lines.append(f"{name}:{hashlib.sha256(raw).hexdigest()}\n")
    return hashlib.sha256("".join(lines).encode("ascii")).hexdigest()


def update_message(version, digest):
    return b"hongyan-agent-bridge-update\x00" + version.encode("ascii") + b"\x00" + digest.encode("ascii")


def rsa_verify(message, signature, key=None):
    """RSASSA-PKCS1-v1_5 with SHA-256, standard library only."""
    modulus, exponent = key or UPDATE_PUBLIC_KEY
    size = (modulus.bit_length() + 7) // 8
    if not isinstance(signature, bytes) or len(signature) != size:
        return False
    value = int.from_bytes(signature, "big")
    if value >= modulus:
        return False
    padding = size - 3 - len(SHA256_DIGEST_INFO) - 32
    expected = b"\x00\x01" + b"\xff" * padding + b"\x00" + SHA256_DIGEST_INFO + hashlib.sha256(message).digest()
    return padding >= 8 and hmac.compare_digest(pow(value, exponent, modulus).to_bytes(size, "big"), expected)


def validate_update(request, key=None):
    if not isinstance(request, dict) or request.get("format") != 1:
        raise UpdateError("AGENT_UPDATE_INVALID", "助手更新包格式无效，已保留当前版本。")
    version = request.get("version")
    digest = request.get("sha256")
    files_obj = request.get("files")
    if (parse_helper_version(version) is None or not isinstance(digest, str)
            or not re.fullmatch(r"[0-9a-f]{64}", digest)
            or not isinstance(files_obj, dict)
            or set(files_obj.keys()) != set(MANAGED_UPDATE_FILES)):
        raise UpdateError("AGENT_UPDATE_INVALID", "助手更新包清单不完整，已保留当前版本。")
    try:
        signature = base64.b64decode(request.get("signature") or "", validate=True)
    except (TypeError, ValueError, binascii.Error):
        raise UpdateError("AGENT_UPDATE_INVALID", "助手更新包签名格式无效，已保留当前版本。")
    decoded = {}
    total_size = 0
    for name in MANAGED_UPDATE_FILES:
        encoded = files_obj.get(name)
        if not isinstance(encoded, str) or not encoded:
            raise UpdateError("AGENT_UPDATE_INVALID", "助手更新包文件缺失，已保留当前版本。")
        try:
            raw = base64.b64decode(encoded, validate=True)
        except (TypeError, ValueError, binascii.Error):
            raise UpdateError("AGENT_UPDATE_INVALID", "助手更新包文件编码无效，已保留当前版本。")
        if not 0 < len(raw) <= MAX_UPDATE_FILE_BYTES:
            raise UpdateError("AGENT_UPDATE_INVALID", "助手更新包文件大小超限，已保留当前版本。")
        total_size += len(raw)
        if total_size > MAX_UPDATE_TOTAL_BYTES:
            raise UpdateError("AGENT_UPDATE_INVALID", "助手更新包总大小超限，已保留当前版本。")
        decoded[name] = raw
    actual_digest = update_manifest_digest(decoded)
    if not hmac.compare_digest(actual_digest, digest) or not rsa_verify(update_message(version, digest), signature, key):
        raise UpdateError("AGENT_UPDATE_INVALID", "助手更新包签名校验未通过，已保留当前版本。")
    declared = re.search(rb'^HELPER_VERSION\s*=\s*"([^"]+)"', decoded["host.py"], re.M)
    if not declared or declared.group(1).decode("ascii", errors="ignore") != version:
        raise UpdateError("AGENT_UPDATE_INVALID", "助手更新包版本号不一致，已保留当前版本。")
    for name in ("host.py", "cli.py", "mcp_server.py"):
        try:
            compile(decoded[name], name, "exec")
        except (SyntaxError, ValueError):
            raise UpdateError("AGENT_UPDATE_INVALID", "助手更新包源码编译检查未通过，已保留当前版本。")
    return version, decoded


def declared_helper_version(path):
    try:
        raw = Path(path).read_bytes()[:MAX_UPDATE_FILE_BYTES]
    except OSError:
        return ""
    match = re.search(rb'^HELPER_VERSION\s*=\s*"([^"]+)"', raw, re.M)
    return match.group(1).decode("ascii", errors="ignore") if match else ""


def _file_lock(handle):
    if os.name == "nt":
        import msvcrt
        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)


def _atomic_write_bytes(target, content, mode=0o600):
    target = Path(target)
    fd, tmp_name = tempfile.mkstemp(prefix="." + target.name + ".upd-", dir=str(target.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        if os.name != "nt":
            os.chmod(tmp_path, mode)
        os.replace(tmp_path, target)
    except Exception:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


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
        elif client == "antigravity":
            targets.append((client, home / ".gemini/config/skills/hongyan/SKILL.md"))
        elif client in ("cursor", "windsurf", "trae", "claude-desktop"):
            continue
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
                match = re.search(r"(?ms)^\s*\[mcp_servers\.hongyan\]\s*(?:#.*)?\n(.*?)(?=^\s*\[|\Z)", raw)
                if not match:
                    return "not_registered"
                return "configured" if re.search(r"(?m)^\s*command\s*=", match.group(1)) else "invalid"
        parsed = json.loads(raw)
        servers = parsed.get("mcpServers") if isinstance(parsed, dict) else None
        if not isinstance(servers, dict) or "hongyan" not in servers:
            return "not_registered"
        entry = servers["hongyan"]
        return "configured" if isinstance(entry, dict) and entry.get("command") else "invalid"
    except Exception:
        return "unreadable"


def _platform_app_config_dir(home, system=None, env=None, use_env=True):
    system = system or sys.platform
    env = env if env is not None else (os.environ if use_env else {})
    if system == "darwin":
        return home / "Library/Application Support"
    if system == "win32":
        raw = env.get("APPDATA") or ""
        return Path(raw) if raw.strip() else (home / "AppData/Roaming")
    raw = env.get("XDG_CONFIG_HOME") or ""
    return Path(raw) if raw.strip() else (home / ".config")


def _mcp_diagnostics(home, clients, use_env=True):
    rows = []
    app_dir = _platform_app_config_dir(home, use_env=use_env)
    mapping = {
        "codex": home / ".codex/config.toml",
        "claude": home / ".claude.json",
        "workbuddy": home / ".workbuddy/mcp.json",
        "antigravity": home / ".gemini/config/mcp_config.json",
        "cursor": home / ".cursor/mcp.json",
        "windsurf": home / ".codeium/windsurf/mcp_config.json",
        "trae": app_dir / "Trae/User/mcp.json",
        "claude-desktop": app_dir / "Claude/claude_desktop_config.json",
    }
    for client in clients:
        if client not in mapping:
            continue
        path = mapping[client]
        rows.append({"client": client, "path": str(path), "state": _mcp_server_entry_state(client, path)})
        if client == "workbuddy" and _safe_exists(home / ".workbuddy/.mcp.json"):
            legacy_wb = home / ".workbuddy/.mcp.json"
            rows.append({"client": "workbuddy-legacy", "path": str(legacy_wb), "state": _mcp_server_entry_state("workbuddy", legacy_wb)})
        if client == "workbuddy" and _safe_exists(home / ".codebuddy"):
            cb_path = home / ".codebuddy/mcp.json"
            rows.append({"client": "codebuddy", "path": str(cb_path), "state": _mcp_server_entry_state("workbuddy", cb_path)})
    return rows


def helper_diagnostics(home=None, clients=None):
    """Compare files only. Host discovery and a successful read require a live client."""
    use_env = home is None
    resolved_home = Path(home or Path.home())
    if clients is None:
        detected = ["codex", "claude", "workbuddy"]
        app_dir = _platform_app_config_dir(resolved_home, use_env=use_env)
        for name, probes in (
            ("antigravity", (resolved_home / ".gemini/config", resolved_home / ".gemini/antigravity")),
            ("cursor", (resolved_home / ".cursor",)),
            ("windsurf", (resolved_home / ".codeium/windsurf",)),
            ("trae", (app_dir / "Trae",)),
            ("claude-desktop", (app_dir / "Claude",)),
        ):
            if any(_safe_exists(probe) for probe in probes):
                detected.append(name)
        clients = tuple(detected)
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
    if os.name == "nt":
        local_raw = (os.environ.get("LOCALAPPDATA") or "") if use_env else ""
        local_app = Path(local_raw) if local_raw.strip() else (resolved_home / "AppData/Local")
        cli_bin = local_app / "Hongyan/bin/hongyan.cmd"
    else:
        cli_bin = resolved_home / ".local/bin/hongyan"
    path_entries = {str(Path(p).expanduser()) for p in os.environ.get("PATH", "").split(os.pathsep) if p}
    return {"version": HELPER_VERSION, "protocolVersion": PROTOCOL_VERSION,
            "capabilities": list(HELPER_CAPABILITIES), "skillPath": str(package),
            "skillSha256": expected, "skills": rows,
            "mcp": _mcp_diagnostics(resolved_home, clients, use_env=use_env),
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
        "inbox": base / (f"inbox-{instance_id}" if instance_id else "inbox"),
        "outbox": base / (f"outbox-{instance_id}" if instance_id else "outbox"),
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
        # Serialize request publication with cancellation, never with the response wait.
        self.dispatch_lock = threading.Lock()
        self.cancelled_until = {}
        self.pause_dispatch_until = 0.0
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
        # Each live browser profile must receive its own requests and cancels.
        # A second Host must not read, consume or clear this instance's inbox.
        for sub in ("inbox", "outbox"):
            self.paths[sub].mkdir(mode=0o700)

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

        meta["helperCapabilities"] = list(HELPER_CAPABILITIES)
        endpoint_file = self.paths["endpoint"]
        _atomic_write_bytes(endpoint_file, (json.dumps(meta, ensure_ascii=False) + "\n").encode("utf-8"))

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
        # Only remove shared endpoint.json if we are still the active owner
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
            try:
                self.paths[sub].rmdir()  # Only empty mailboxes created by this instance.
            except OSError:
                pass

    @staticmethod
    def cancel_reply():
        return {"ok": False, "status": "cancelled", "code": "CANCELLED", "error": "已收到取消请求"}

    def cancel_request(self, target):
        # Separate socket/FS workers can receive a cancellation before registration.
        # Keep it beyond the longest valid IPC deadline, even after the caller exits.
        with self.dispatch_lock:
            now = time.monotonic()
            while self.cancelled_until:
                first = next(iter(self.cancelled_until))
                if self.cancelled_until[first] > now:
                    break
                self.cancelled_until.pop(first)
            self.cancelled_until.pop(target, None)
            if len(self.cancelled_until) < 4096:
                self.cancelled_until[target] = now + 610
            else:
                self.pause_dispatch_until = now + 610
            with self.pending_lock:
                entry = self.pending.get(target)
            if entry:
                try:
                    self.send_native({"type": "cancel", "protocolVersion": PROTOCOL_VERSION, "requestId": target})
                except Exception:
                    # Keep the request pending for a real response or the timeout retry.
                    return {"ok": False, "code": "CANCEL_NOT_DELIVERED", "requestId": target}
                with self.pending_lock:
                    entry = self.pending.pop(target, None)
                    if entry:
                        event, holder = entry
                        holder["response"] = self.cancel_reply()
                        event.set()
            # This confirms dispatch to the port, never remote ASR settlement.
            return {"ok": True, "status": "cancel_requested" if entry else "not_pending", "requestId": target}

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
        if action == "bridge_cancel":
            payload = req.get("payload")
            target = payload.get("requestId") if isinstance(payload, dict) else None
            if not isinstance(target, str) or not target or len(target) > 128:
                return {"ok": False, "code": "INVALID_REQUEST", "error": "待取消的 requestId 无效"}
            return self.cancel_request(target)

        request_id = str(req.get("requestId") or secrets.token_hex(16))
        need = req.get("requiredCapability")
        if need and need not in self.extension_info.get("capabilities", []):
            return {"ok": False, "code": "BRIDGE_UPDATE_REQUIRED", "error": "扩展未确认支持此操作，请更新并重新连接。"}
        timeout = max(.05, min(float(req.get("timeoutSeconds") or DEFAULT_TIMEOUT_SECONDS), 600.0))
        payload = req.get("payload") if isinstance(req.get("payload"), dict) else {}
        event = threading.Event()
        holder = {}
        with self.dispatch_lock:
            now = time.monotonic()
            if self.cancelled_until.get(request_id, 0) > now:
                return self.cancel_reply()
            if now < self.pause_dispatch_until:
                return {"ok": False, "code": "BRIDGE_BUSY", "error": "取消请求过多，已暂停新任务"}
            # A maildrop file may have waited before the worker read it.
            if req.get("deadlineMs") is not None:
                timeout = min(timeout, req["deadlineMs"] / 1000 - time.time())
                if timeout <= 0:
                    return {"ok": False, "code": "REQUEST_TIMEOUT", "error": "请求已过期，未提交"}
            with self.pending_lock:
                if request_id in self.pending:
                    return {"ok": False, "code": "INVALID_REQUEST", "error": "请求编号重复"}
                self.pending[request_id] = (event, holder)
            try:
                self.send_native({
                    "type": "request",
                    "protocolVersion": PROTOCOL_VERSION,
                    "requestId": request_id,
                    "action": action,
                    "payload": payload,
                })
            except Exception:
                with self.pending_lock:
                    self.pending.pop(request_id, None)
                return {"ok": False, "code": "BRIDGE_SEND_FAILED", "error": "发送到红研扩展失败"}

        try:
            if not event.wait(timeout):
                acknowledged = self.cancel_request(request_id)
                return {
                    "ok": False,
                    "code": "REQUEST_TIMEOUT",
                    "error": "等待红研扩展响应超时，请先查询任务状态" if acknowledged["ok"] else
                             "扩展响应超时且取消未送达，请先核对任务与账单",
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
        tmp = None
        try:
            if req_file.is_symlink() or not req_file.is_file():
                return
            req = json.loads(req_file.read_text(encoding="utf-8"))
            if not isinstance(req, dict) or req.get("requestId") != req_id:
                return
            response = self.process_ipc_request(req)
            # The .req file doubles as a receipt subscription. The CLI removes
            # it before abandoning a response, including delayed cancellation ACKs.
            if not req_file.exists():
                return
            fd, tmp = tempfile.mkstemp(dir=str(out_file.parent), suffix=".res.tmp")
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(response, f, ensure_ascii=False, separators=(",", ":"))
            with self.dispatch_lock:
                if self.cancelled_until.get(req_id, 0) > time.monotonic() or not req_file.exists():
                    return
                os.replace(tmp, out_file)
                tmp = None
            # A concurrent abandon may have raced the atomic publication.
            if not req_file.exists():
                out_file.unlink(missing_ok=True)
        except (OSError, TypeError, ValueError, RecursionError):
            return
        finally:
            try:
                req_file.unlink(missing_ok=True)
                if tmp:
                    os.unlink(tmp)
            except OSError:
                pass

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

    def apply_update(self, request, key=None, target_dir=None, home=None, current_version=None):
        version, decoded = validate_update(request, key=key)
        running_ver = current_version if current_version is not None else HELPER_VERSION
        running_tuple = parse_helper_version(running_ver)
        target_tuple = parse_helper_version(version)
        if running_tuple is not None and target_tuple <= running_tuple:
            return {"ok": True, "status": "current", "helperVersion": running_ver}
        install_dir = Path(target_dir or self.paths["dir"])
        host_target = install_dir / "host.py"
        if target_dir is None:
            try:
                installed = Path(__file__).resolve() == host_target.resolve() and host_target.is_file() and not host_target.is_symlink()
            except OSError:
                installed = False
            if not installed:
                raise UpdateError("AGENT_UPDATE_UNSUPPORTED", "当前运行的不是已安装的助手目录，未执行自动更新。")
        with self.pending_lock:
            if self.pending:
                raise UpdateError("AGENT_UPDATE_BUSY", "当前有正在执行的红研任务，稍后空闲时再更新。")
        lock_path = install_dir / "update.lock"
        try:
            install_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
            lock_handle = open(lock_path, "a+b")
        except OSError:
            raise UpdateError("AGENT_UPDATE_STORAGE_FAILED", "无法创建更新锁文件。")
        try:
            if os.name == "nt":
                lock_handle.seek(0, os.SEEK_END)
                if lock_handle.tell() == 0:
                    lock_handle.write(b"0")
                    lock_handle.flush()
            try:
                _file_lock(lock_handle)
            except OSError:
                raise UpdateError("AGENT_UPDATE_BUSY", "另一进程正在更新助手，稍后自动重试。")
            disk_ver = declared_helper_version(host_target)
            disk_tuple = parse_helper_version(disk_ver)
            if disk_tuple is not None and disk_tuple >= target_tuple:
                return {"ok": True, "status": "current", "helperVersion": disk_ver}
            for name in MANAGED_UPDATE_FILES:
                dest = install_dir / name
                if _safe_is_symlink(dest):
                    raise UpdateError("AGENT_UPDATE_UNSUPPORTED", "检测到符号链接文件，拒绝自动覆盖。")
            old_skill_path = install_dir / "SKILL.md"
            old_skill_bytes = None
            old_skill_sha = None
            known_old_shas = set()
            if _safe_is_file(old_skill_path) and not _safe_is_symlink(old_skill_path):
                try:
                    old_skill_bytes = old_skill_path.read_bytes()
                    old_skill_sha = hashlib.sha256(old_skill_bytes).hexdigest()
                    known_old_shas.add(old_skill_sha)
                except OSError:
                    pass
            archive_dir = install_dir / "previous"
            if _safe_exists(archive_dir) and not _safe_is_symlink(archive_dir):
                try:
                    for archived in archive_dir.glob("*/SKILL.md"):
                        if (re.fullmatch(r"[a-f0-9]{64}", archived.parent.name)
                                and not _safe_is_symlink(archived.parent)
                                and _safe_is_file(archived) and not _safe_is_symlink(archived)):
                            try:
                                known_old_shas.add(hashlib.sha256(archived.read_bytes()).hexdigest())
                            except OSError:
                                pass
                except OSError:
                    pass
            # Archive the superseded bundled SKILL.md so staggered multi-hop updates
            # (v1 -> v2 -> v3) still recognize unmodified client copies on v1.
            if old_skill_bytes and old_skill_sha and old_skill_bytes != decoded["SKILL.md"] and not _safe_is_symlink(archive_dir):
                try:
                    archive_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
                    slot = archive_dir / old_skill_sha
                    if not _safe_is_symlink(slot):
                        slot.mkdir(parents=True, exist_ok=True, mode=0o700)
                        archived_skill = slot / "SKILL.md"
                        if not _safe_exists(archived_skill) and not _safe_is_symlink(archived_skill):
                            _atomic_write_bytes(archived_skill, old_skill_bytes, mode=0o644)
                except OSError:
                    pass
            # Replace companion files first and host.py last so the on-disk version
            # advances only after every managed file is atomically in place.
            write_order = ("cli.py", "mcp_server.py", "SKILL.md", "README.md", "host.py")
            for name in write_order:
                mode = 0o600 if name.endswith(".py") else 0o644
                _atomic_write_bytes(install_dir / name, decoded[name], mode=mode)
            updated_skills = []
            if known_old_shas:
                user_home = Path(home or Path.home())
                new_skill_bytes = decoded["SKILL.md"]
                for _client, skill_path in skill_targets(user_home, ("codex", "claude", "workbuddy", "antigravity")):
                    if not _safe_is_file(skill_path) or _safe_is_symlink(skill_path):
                        continue
                    try:
                        current_sha = hashlib.sha256(skill_path.read_bytes()).hexdigest()
                        if current_sha in known_old_shas:
                            _atomic_write_bytes(skill_path, new_skill_bytes, mode=0o644)
                            updated_skills.append(str(skill_path))
                    except OSError:
                        pass
            return {"ok": True, "status": "updated", "helperVersion": version, "updatedSkills": updated_skills}
        finally:
            try:
                lock_handle.close()
            except OSError:
                pass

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
        if msg_type == "update":
            request_id = str(msg.get("requestId") or "")
            try:
                result = self.apply_update(msg)
            except UpdateError as exc:
                result = {"ok": False, "code": exc.code, "error": str(exc)}
            except Exception:
                result = {"ok": False, "code": "AGENT_UPDATE_FAILED", "error": "本机助手自动更新未完成，已保留当前版本。"}
            self.send_native({
                "type": "update_result",
                "protocolVersion": PROTOCOL_VERSION,
                "requestId": request_id,
                "result": result,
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
        if hasattr(sys.stdout, "reconfigure") and not sys.stdout.isatty():
            sys.stdout.reconfigure(encoding="utf-8")
        print(json.dumps(doctor(args.runtime_dir), ensure_ascii=False, indent=2))
        return 0
    host = AgentBridgeHost(sys.stdin.buffer, sys.stdout.buffer, runtime_dir=args.runtime_dir)
    host.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
