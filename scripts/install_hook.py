#!/usr/bin/env python3
"""~/.claude/settings.json にHookHandlerを登録する手動インストールスクリプト(ADR 0004)。
複数PCでこのリポジトリをcloneした後、一度実行することでユーザーレベル設定にHookが追記される。
冪等: 既存の同一エントリは上書きし、他のHook設定は保持する。
"""

from __future__ import annotations

import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SETTINGS_PATH = Path.home() / ".claude" / "settings.json"
HOOK_HANDLER_PATH = REPO_ROOT / "src" / "claude_code_discord_bridge" / "hook_handler.py"
DEFAULT_TIMEOUT_SECONDS = 21600


def load_response_timeout_seconds() -> int:
    env_path = REPO_ROOT / ".env"
    if not env_path.is_file():
        return DEFAULT_TIMEOUT_SECONDS
    for line in env_path.read_text().splitlines():
        if line.strip().startswith("BRIDGE_RESPONSE_TIMEOUT_SECONDS="):
            value = line.split("=", 1)[1].strip()
            if value:
                return int(value)
    return DEFAULT_TIMEOUT_SECONDS


def build_hook_entry() -> dict:
    # hookのtimeoutは、Discordからの応答待ち時間より長く取る必要がある
    timeout = load_response_timeout_seconds() + 60
    command = f'uv run --project "{REPO_ROOT}" python "{HOOK_HANDLER_PATH}"'
    return {
        "matcher": "*",
        "hooks": [
            {
                "type": "command",
                "command": command,
                "timeout": timeout,
            }
        ],
    }


def is_our_entry(hook_config: dict) -> bool:
    return any(
        str(HOOK_HANDLER_PATH) in h.get("command", "")
        for h in hook_config.get("hooks", [])
    )


def main() -> None:
    SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
    settings = {}
    if SETTINGS_PATH.is_file():
        settings = json.loads(SETTINGS_PATH.read_text())

    pre_tool_use = settings.setdefault("hooks", {}).setdefault("PreToolUse", [])
    pre_tool_use[:] = [entry for entry in pre_tool_use if not is_our_entry(entry)]
    pre_tool_use.append(build_hook_entry())

    SETTINGS_PATH.write_text(json.dumps(settings, indent=2, ensure_ascii=False) + "\n")
    print(f"Hookを登録しました: {SETTINGS_PATH}")
    print("Claude Codeを再起動すると設定が反映されます。")


if __name__ == "__main__":
    main()
