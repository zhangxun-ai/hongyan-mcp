#!/usr/bin/env python3
"""Install the Hongyan AI Agent Bridge (com.hongyan.agent) for Codex, Claude Code, and WorkBuddy."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
from host import HOST_NAME, helper_diagnostics, skill_targets

BROWSERS = ("chrome", "ego", "dia", "edge", "brave", "chromium")
CLIENTS = ("codex", "claude", "workbuddy", "antigravity", "cursor", "windsurf", "trae", "claude-desktop")
PACKAGE_FILES = ("host.py", "cli.py", "mcp_server.py", "SKILL.md", "README.md")


def extension_id(value):
    if not re.fullmatch(r"[a-p]{32}", value):
        raise argparse.ArgumentTypeError("扩展 ID 必须是 32 位 a-p 小写字母")
    return value


def install_plan(ids, browser, system=None, home=None, env=None, profile_dir=None):
    system = system or sys.platform
    home = Path(home or Path.home())
    env = env or os.environ
    if system == "darwin":
        base = home / "Library/Application Support"
        runtime = base / "Hongyan/agent-bridge"
        if profile_dir:
            manifest = Path(profile_dir).expanduser() / "NativeMessagingHosts" / (HOST_NAME + ".json")
        else:
            browser_dir = {
                "chrome": "Google/Chrome",
                # Ego Lite 0.6.4.28 uses Chromium's shared Google/Chrome host directory.
                "ego": "Google/Chrome",
                "dia": "Google/Chrome",
                "edge": "Microsoft Edge",
                "brave": "BraveSoftware/Brave-Browser",
                "chromium": "Chromium",
            }[browser]
            manifest = base / browser_dir / "NativeMessagingHosts" / (HOST_NAME + ".json")
        registry = None
        cli_bin = home / ".local/bin/hongyan"
    elif system == "win32":
        if browser in ("dia", "ego"):
            raise ValueError(f"{browser} 尚无已验证的 Windows 注册路径，请使用 --browser chrome/edge 或通过 --profile-dir 指定")
        local_app = Path(env.get("LOCALAPPDATA", home / "AppData/Local"))
        runtime = local_app / "Hongyan/agent-bridge"
        manifest = (Path(profile_dir).expanduser() / "NativeMessagingHosts" / (HOST_NAME + ".json")) if profile_dir else (runtime / (HOST_NAME + ".json"))
        registry = {
            "chrome": "Software\\Google\\Chrome\\NativeMessagingHosts\\",
            "edge": "Software\\Microsoft\\Edge\\NativeMessagingHosts\\",
            "brave": "Software\\BraveSoftware\\Brave-Browser\\NativeMessagingHosts\\",
            "chromium": "Software\\Chromium\\NativeMessagingHosts\\",
        }[browser] + HOST_NAME
        cli_bin = local_app / "Hongyan/bin/hongyan.cmd"
    elif system.startswith("linux"):
        if browser in ("dia", "ego"):
            raise ValueError(f"{browser} 尚无已验证的 Linux 注册路径，请使用 --browser chrome/edge/chromium 或通过 --profile-dir 指定")
        runtime = Path(env.get("XDG_DATA_HOME", home / ".local/share")) / "Hongyan/agent-bridge"
        if profile_dir:
            manifest = Path(profile_dir).expanduser() / "NativeMessagingHosts" / (HOST_NAME + ".json")
        else:
            browser_dir = {
                "chrome": "google-chrome",
                "edge": "microsoft-edge",
                "brave": "BraveSoftware/Brave-Browser",
                "chromium": "chromium",
            }[browser]
            manifest = Path(env.get("XDG_CONFIG_HOME", home / ".config")) / browser_dir / "NativeMessagingHosts" / (HOST_NAME + ".json")
        registry = None
        cli_bin = home / ".local/bin/hongyan"
    else:
        raise ValueError("当前系统尚不支持")
    launcher = runtime / ("host-launcher.bat" if system == "win32" else "host-launcher")
    return {
        "browser": browser,
        "runtime": runtime,
        "manifest": manifest,
        "launcher": launcher,
        "registry": registry,
        "cli_bin": cli_bin,
        "origins": ["chrome-extension://" + extension_id(item) + "/" for item in ids],
    }


def _platform_app_config_dir(home, system=None, env=None):
    system = system or sys.platform
    env = env or os.environ
    if system == "darwin":
        return home / "Library/Application Support"
    if system == "win32":
        return Path(env.get("APPDATA", home / "AppData/Roaming"))
    return Path(env.get("XDG_CONFIG_HOME", home / ".config"))


def client_targets(selected_clients, home=None, with_mcp=False, system=None, env=None):
    home = Path(home or Path.home())
    if selected_clients == "auto":
        chosen = ["codex", "claude"]
        if (home / ".workbuddy").exists() or (home / ".codebuddy").exists():
            chosen.append("workbuddy")
        if with_mcp:
            app_dir_auto = _platform_app_config_dir(home, system=system, env=env)
            if (home / ".gemini/config").exists() or (home / ".gemini/antigravity").exists():
                chosen.append("antigravity")
            if (home / ".cursor").exists():
                chosen.append("cursor")
            if (home / ".codeium/windsurf").exists():
                chosen.append("windsurf")
            if (app_dir_auto / "Trae").exists():
                chosen.append("trae")
            if (app_dir_auto / "Claude").exists():
                chosen.append("claude-desktop")
    else:
        chosen = [c.strip().lower() for c in selected_clients.split(",") if c.strip()]
        invalid = [c for c in chosen if c not in CLIENTS]
        if invalid:
            raise ValueError("不支持的客户端：" + ", ".join(invalid))

    chosen = list(dict.fromkeys(chosen))
    skill_paths = [p for _, p in skill_targets(home, chosen)]
    mcp_configs = []
    app_dir = _platform_app_config_dir(home, system=system, env=env)
    if "codex" in chosen and with_mcp:
        mcp_configs.append(home / ".codex/config.toml")
    if "claude" in chosen and with_mcp:
        mcp_configs.append(home / ".claude.json")
    if "workbuddy" in chosen:
        mcp_configs.append(home / ".workbuddy/mcp.json")
        if (home / ".workbuddy/.mcp.json").exists():
            mcp_configs.append(home / ".workbuddy/.mcp.json")
        if (home / ".codebuddy").exists():
            mcp_configs.append(home / ".codebuddy/mcp.json")
    if "antigravity" in chosen:
        mcp_configs.append(home / ".gemini/config/mcp_config.json")
    if "cursor" in chosen:
        mcp_configs.append(home / ".cursor/mcp.json")
    if "windsurf" in chosen:
        mcp_configs.append(home / ".codeium/windsurf/mcp_config.json")
    if "trae" in chosen:
        mcp_configs.append(app_dir / "Trae/User/mcp.json")
    if "claude-desktop" in chosen:
        mcp_configs.append(app_dir / "Claude/claude_desktop_config.json")
    return {"clients": chosen, "skills": skill_paths, "mcp": mcp_configs}


def launcher_content(python_path, script_target, windows=False):
    if windows:
        if any(char in python_path + str(script_target) for char in '%\r\n"'):
            raise ValueError("Windows 启动器路径含不支持的字符")
        return '@echo off\r\nchcp 65001 >nul\r\n"' + python_path + '" "' + str(script_target) + '" %*\r\n'
    return "#!/bin/sh\nexec " + shlex.quote(python_path) + " " + shlex.quote(str(script_target)) + ' "$@"\n'


MANAGED_MCP_KEYS = {"command", "args", "type"}


def managed_entry_state(old, python_path, args):
    """True: already current. "upgrade": this installer's own entry with another Python. False: someone else's."""
    if not isinstance(old, dict) or old.get("args") != args or old.get("type", "stdio") != "stdio" or set(old) - MANAGED_MCP_KEYS:
        return False
    if old.get("command") == python_path:
        return True
    command = str(old.get("command") or "")
    # The runtime's cli.py identifies the entry; only the interpreter moved (for example a Python upgrade).
    return "upgrade" if command and Path(command).name.startswith("python") else False


def _codex_toml_matches(existing_text, python_path, args):
    try:
        import tomllib
        parsed = tomllib.loads(existing_text)
        servers = parsed.get("mcp_servers")
        if not isinstance(servers, dict) or "hongyan" not in servers:
            return None
        return managed_entry_state(servers["hongyan"], python_path, args)
    except ImportError:
        match = re.search(r"(?ms)^\s*\[mcp_servers\.hongyan\]\s*(?:#.*)?\n(.*?)(?=^\s*\[|\Z)", existing_text)
        if not match:
            return None
        block = match.group(1)
        expected = f'command = {json.dumps(python_path, ensure_ascii=False)}\nargs = {json.dumps(args, ensure_ascii=False)}'
        return expected in block
    except Exception as exc:
        raise ValueError(f"MCP 配置格式无效：{exc}") from exc


def plan_codex_mcp_toml(path, python_path, cli_script):
    if path.is_symlink():
        raise ValueError(f"MCP 配置路径不能是符号链接：{path}")
    previous = path.read_bytes() if path.exists() else None
    existing_text = previous.decode("utf-8") if previous is not None else ""
    args = [str(cli_script), "mcp"]
    matched = None
    if existing_text:
        matched = _codex_toml_matches(existing_text, python_path, args)
        if matched is True:
            return None
        if matched is False:
            raise ValueError(f"已有其他同名 hongyan 连接器，已停止安装并保留原配置：{path}")
    section = (
        "[mcp_servers.hongyan]\n"
        f"command = {json.dumps(python_path, ensure_ascii=False)}\n"
        f"args = {json.dumps(args, ensure_ascii=False)}\n"
    )
    if matched == "upgrade":
        block = re.compile(r"(?ms)^[ \t]*\[mcp_servers\.hongyan\][ \t]*(?:#[^\n]*)?\n.*?(?=^[ \t]*\[|\Z)")
        if len(block.findall(existing_text)) != 1:
            raise ValueError(f"已有 hongyan 连接器格式无法安全更新，已停止安装并保留原配置：{path}")
        new_text = block.sub(lambda _: section + "\n", existing_text, count=1)
    elif existing_text and not existing_text.endswith("\n"):
        new_text = existing_text + "\n\n" + section
    elif existing_text:
        new_text = existing_text + ("" if existing_text.endswith("\n\n") else "\n") + section
    else:
        new_text = section
    return previous, new_text.encode("utf-8")


def plan_mcp(path, python_path, cli_script):
    if path.suffix == ".toml":
        return plan_codex_mcp_toml(path, python_path, cli_script)
    if path.is_symlink():
        raise ValueError(f"MCP 配置路径不能是符号链接：{path}")
    previous = path.read_bytes() if path.exists() else None
    existing = json.loads(previous.decode("utf-8")) if previous is not None else {}
    if not isinstance(existing, dict) or not isinstance(existing.get("mcpServers", {}), dict):
        raise ValueError(f"MCP 配置格式无效：{path}")
    servers = existing.setdefault("mcpServers", {})
    args = [str(cli_script), "mcp"]
    if "hongyan" in servers:
        state = managed_entry_state(servers["hongyan"], python_path, args)
        if state is False:
            raise ValueError(f"已有其他同名 hongyan 连接器，已停止安装并保留原配置：{path}")
        if state is True:
            return None
        servers["hongyan"] = {**servers["hongyan"], "command": python_path}
        return previous, (json.dumps(existing, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    servers["hongyan"] = {"command": python_path, "args": args}
    return previous, (json.dumps(existing, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def write_config(path, previous, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        temp.write(content)
    try:
        if path.is_symlink() or (path.read_bytes() if path.exists() else None) != previous:
            raise ValueError(f"安装期间配置已变化，请重新运行：{path}")
        os.replace(temp.name, path)
    finally:
        if os.path.exists(temp.name):
            os.unlink(temp.name)


def previous_package(runtime, source):
    """Archive only managed helper files, never runtime IPC or client settings."""
    files = {}
    changed = False
    for name in PACKAGE_FILES:
        src, dst = source / name, runtime / name
        if dst.is_symlink() or not src.is_file():
            raise ValueError(f"请检查安装文件：{name}")
        if dst.is_file():
            files[name] = dst.read_bytes()
            changed |= files[name] != src.read_bytes()
    if not changed:
        return None, {}
    digest = hashlib.sha256()
    for name, data in files.items():
        digest.update(name.encode() + hashlib.sha256(data).digest())
    return runtime / "previous" / digest.hexdigest(), files


def main(argv=None):
    parser = argparse.ArgumentParser(description="安装红研 AI Agent 连接助手（支持 Ego Lite、Chrome、Edge、Brave、Dia 与 Codex/Claude Code/WorkBuddy）")
    parser.add_argument("--extension-id", action="append", required=True, type=extension_id)
    parser.add_argument("--browser", action="append", choices=BROWSERS, help="可重复指定多个浏览器，例如 --browser ego --browser chrome（默认 chrome）")
    parser.add_argument("--profile-dir", help="可选：手动指定浏览器查找 NativeMessagingHosts 的上级目录")
    parser.add_argument("--python", dest="python_path", default=sys.executable, help="Python 3 可执行文件路径")
    parser.add_argument("--clients", default="auto", help="auto 或逗号分隔：codex,claude,workbuddy")
    parser.add_argument("--with-mcp", action="store_true", help="额外为 Codex / Claude Code 注册用户级 MCP，WorkBuddy 默认注册")
    parser.add_argument("--home", help="覆盖用户主目录（隔离测试用）")
    parser.add_argument("--dry-run", action="store_true", help="仅打印安装计划，不写入文件")
    parser.add_argument("--selftest", action="store_true", help="安装后执行本地自检")
    args = parser.parse_args(argv)

    try:
        home = Path(args.home).expanduser() if args.home else Path.home()
        python_path = str(Path(args.python_path).expanduser().absolute())
        if any(char in python_path for char in "\r\n") or not Path(python_path).is_file():
            raise ValueError("指定的 Python 路径无效")

        browsers = list(dict.fromkeys(args.browser or ["chrome"]))
        if args.profile_dir and len(browsers) > 1:
            raise ValueError("使用 --profile-dir 时请只指定一个浏览器")

        by_registration = {}
        for browser in browsers:
            plan = install_plan(args.extension_id, browser, home=home, profile_dir=args.profile_dir)
            by_registration.setdefault((plan["manifest"], plan["registry"]), plan)
        plans = list(by_registration.values())
        primary = plans[0]
        targets = client_targets(args.clients, home=home, with_mcp=args.with_mcp)

        for check in (primary["runtime"], primary["launcher"], primary["cli_bin"]):
            if check.is_symlink():
                raise ValueError(f"安装目标不能是符号链接：{check}")

        bundled_skill = Path(__file__).resolve().with_name("SKILL.md").read_bytes()
        installed_skill = primary["runtime"] / "SKILL.md"
        previous_skill = installed_skill.read_bytes() if installed_skill.is_file() and not installed_skill.is_symlink() else None
        # Clients may be upgraded on separate days. A previously shipped skill is
        # still managed even when another client has already updated the runtime.
        known_skills = {bundled_skill, previous_skill}
        archive = primary["runtime"] / "previous"
        if archive.is_symlink():
            raise ValueError(f"备份目录不能是符号链接：{archive}")
        for old in archive.glob("*/SKILL.md"):
            if re.fullmatch("[a-f0-9]{64}", old.parent.name) and not old.parent.is_symlink() and not old.is_symlink():
                known_skills.add(old.read_bytes())
        skills_to_install = []
        skills_to_keep = []
        for target in targets["skills"]:
            if target.is_symlink():
                raise ValueError(f"Skill 目标不能是符号链接：{target}")
            if target.exists() and target.read_bytes() not in known_skills:
                skills_to_keep.append(target)
            else:
                skills_to_install.append(target)

        for plan in plans:
            if plan["manifest"].is_symlink():
                raise ValueError(f"安装目标不能是符号链接：{plan['manifest']}")
            if plan["manifest"].is_file():
                existing = json.loads(plan["manifest"].read_text(encoding="utf-8"))
                if existing.get("name") != HOST_NAME or existing.get("path") != str(plan["launcher"]):
                    raise ValueError(f"已有同名 Native Messaging 配置来自其他位置，请先核对：{plan['manifest']}")
                for origin in existing.get("allowed_origins", []):
                    if re.fullmatch(r"chrome-extension://[a-p]{32}/", str(origin)) and origin not in plan["origins"]:
                        plan["origins"].append(origin)

        source_dir = Path(__file__).resolve().parent
        runtime = primary["runtime"]
        plans_mcp = {path: plan_mcp(path, python_path, runtime / "cli.py") for path in targets["mcp"]}
        backup, files = previous_package(runtime, source_dir)
        summary = {
            "previousPackage": str(backup) if backup else None,
            "packageComparison": helper_diagnostics(home, targets["clients"]),
            "host": HOST_NAME,
            "browsers": browsers,
            "runtime": str(primary["runtime"]),
            "manifests": [str(p["manifest"]) for p in plans],
            "cliBin": str(primary["cli_bin"]),
            "clients": targets["clients"],
            "skills": [str(p) for p in skills_to_install],
            "preservedSkills": [str(p) for p in skills_to_keep],
            "mcpConfigs": [str(p) for p in targets["mcp"]],
            "dryRun": args.dry_run,
        }
        if args.dry_run:
            print(json.dumps(summary, ensure_ascii=False, indent=2))
            return 0

        runtime.mkdir(parents=True, exist_ok=True, mode=0o700)
        if backup:
            if backup.parent.is_symlink() or backup.is_symlink():
                raise ValueError(f"备份目录不能是符号链接：{backup}")
            backup.mkdir(parents=True, exist_ok=True, mode=0o700)
            for name, data in files.items():
                dst = backup / name
                if dst.is_symlink() or (dst.exists() and dst.read_bytes() != data):
                    raise ValueError(f"已有备份内容不一致：{dst}")
                if not dst.exists():
                    with dst.open("xb") as handle:
                        handle.write(data)
        for name in PACKAGE_FILES:
            src = source_dir / name
            dst = primary["runtime"] / name
            if src != dst:
                shutil.copyfile(src, dst)
            dst.chmod(0o600 if name.endswith(".py") else 0o644)

        windows = os.name == "nt"
        host_target = primary["runtime"] / "host.py"
        cli_target = primary["runtime"] / "cli.py"

        with open(primary["launcher"], "w", encoding="utf-8", newline="") as handle:
            handle.write(launcher_content(python_path, host_target, windows=windows))
        primary["launcher"].chmod(0o700)

        primary["cli_bin"].parent.mkdir(parents=True, exist_ok=True)
        with open(primary["cli_bin"], "w", encoding="utf-8", newline="") as handle:
            handle.write(launcher_content(python_path, cli_target, windows=windows))
        primary["cli_bin"].chmod(0o755)

        for plan in plans:
            plan["manifest"].parent.mkdir(parents=True, exist_ok=True)
            plan["manifest"].write_text(
                json.dumps(
                    {
                        "name": HOST_NAME,
                        "description": "Hongyan AI Agent Bridge for Codex, Claude Code, and WorkBuddy",
                        "path": str(plan["launcher"]),
                        "type": "stdio",
                        "allowed_origins": plan["origins"],
                    },
                    ensure_ascii=False,
                    indent=2,
                )
                + "\n",
                encoding="utf-8",
            )
            if plan["registry"]:
                import winreg
                with winreg.CreateKey(winreg.HKEY_CURRENT_USER, plan["registry"]) as key:
                    winreg.SetValueEx(key, "", 0, winreg.REG_SZ, str(plan["manifest"]))

        skill_src = primary["runtime"] / "SKILL.md"
        for skill_dst in skills_to_install:
            skill_dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(skill_src, skill_dst)

        for mcp_dst, update in plans_mcp.items():
            if update:
                write_config(mcp_dst, *update)

        summary["helper"] = helper_diagnostics(home, targets["clients"])
        summary["helper"]["skillPath"] = str(skill_src)
        cli_parent = str(primary["cli_bin"].parent)
        path_entries = {str(Path(p).expanduser()) for p in os.environ.get("PATH", "").split(os.pathsep) if p}
        summary["pathInEnv"] = cli_parent in path_entries
        if not summary["pathInEnv"]:
            summary["pathHint"] = f"若终端提示找不到 hongyan，可将 {cli_parent} 加入 PATH，或直接运行 {primary['cli_bin']}"
        if args.selftest:
            env = dict(os.environ, HOME=str(home), USERPROFILE=str(home), PYTHONIOENCODING="utf-8")
            check = subprocess.run([python_path, str(host_target), "--doctor", "--runtime-dir", str(runtime)],
                                   env=env, stdout=subprocess.PIPE, check=True)
            summary["selftest"] = json.loads(check.stdout)
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
