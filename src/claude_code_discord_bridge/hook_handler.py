#!/usr/bin/env python3
"""Claude CodeのPreToolUse hookから呼ばれるスクリプト(HookHandler)。
確認が必要な操作(ApproximateFilter)だけをBotに転送し、応答を待つ。
Botに接続できない場合は何も出力せず、通常の確認プロンプトにフォールバックする(ADR 0002)。
"""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

import requests
from dotenv import load_dotenv

REPO_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(REPO_ROOT / ".env")

BRIDGE_LOCAL_HOST = os.environ.get("BRIDGE_LOCAL_HOST", "127.0.0.1")
BRIDGE_LOCAL_PORT = os.environ.get("BRIDGE_LOCAL_PORT", "8765")
BRIDGE_LOCAL_AUTH_TOKEN = os.environ.get("BRIDGE_LOCAL_AUTH_TOKEN", "")
BRIDGE_RESPONSE_TIMEOUT_SECONDS = int(os.environ.get("BRIDGE_RESPONSE_TIMEOUT_SECONDS", "21600"))

CONNECT_TIMEOUT_SECONDS = 3

# ApproximateFilter: settings.jsonの許可設定に関わらず、常にローカルで
# 自動許可済みとみなす読み取り専用ツール(CONTEXT.md参照)
ALWAYS_LOCAL_TOOLS = {"Read", "Glob", "Grep", "TodoWrite"}

RULE_PATTERN = re.compile(r"^([A-Za-z]+)(?:\((.*)\))?$")


def load_settings_files(cwd: str) -> list[dict]:
    paths = [
        Path.home() / ".claude" / "settings.json",
        Path(cwd) / ".claude" / "settings.json",
        Path(cwd) / ".claude" / "settings.local.json",
    ]
    loaded = []
    for path in paths:
        if not path.is_file():
            continue
        try:
            loaded.append(json.loads(path.read_text()))
        except (OSError, json.JSONDecodeError):
            continue
    return loaded


def glob_to_regex(pattern: str) -> re.Pattern[str]:
    escaped = re.escape(pattern)
    escaped = escaped.replace(r"\*\*", ".*").replace(r"\*", "[^/]*")
    return re.compile(f"^{escaped}$")


def match_rule(rule: str, tool_name: str, target: str) -> bool:
    m = RULE_PATTERN.match(rule)
    if not m:
        return False
    rule_tool, rule_pattern = m.group(1), m.group(2)
    if rule_tool != tool_name:
        return False
    if rule_pattern is None:
        return True
    return glob_to_regex(rule_pattern).match(target) is not None


def target_string(tool_name: str, tool_input: dict) -> str:
    if tool_name == "Bash":
        return tool_input.get("command", "")
    return tool_input.get("file_path", "") or tool_input.get("path", "")


def classify(tool_name: str, tool_input: dict, cwd: str) -> str:
    """"local_allow" | "local_deny" | "needs_confirmation" を返す"""
    if tool_name in ALWAYS_LOCAL_TOOLS:
        return "local_allow"

    target = target_string(tool_name, tool_input)
    settings_files = load_settings_files(cwd)

    for settings in settings_files:
        for rule in settings.get("permissions", {}).get("deny", []):
            if match_rule(rule, tool_name, target):
                return "local_deny"

    for settings in settings_files:
        for rule in settings.get("permissions", {}).get("allow", []):
            if match_rule(rule, tool_name, target):
                return "local_allow"

    return "needs_confirmation"


def extract_intent(transcript_path: str) -> str:
    """transcript(JSONL)から、直近のアシスタント発言のテキスト部分を抽出する。
    PreToolUse発火時点では、これから実行するツール呼び出しを含むアシスタント
    メッセージが直前に書き込まれているため、そのテキストが「実施したいこと」の
    自然言語説明にあたる。見つからない場合は空文字を返す。
    """
    if not transcript_path:
        return ""
    try:
        lines = Path(transcript_path).read_text().splitlines()
    except OSError:
        return ""
    for line in reversed(lines):
        if not line.strip():
            continue
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        if entry.get("type") != "assistant":
            continue
        content = entry.get("message", {}).get("content", []) or []
        texts = [block.get("text", "") for block in content if block.get("type") == "text"]
        return "\n".join(t for t in texts if t).strip()
    return ""


def ask_discord(
    tool_name: str, tool_input: dict, cwd: str, session_id: str, intent: str
) -> tuple[str | None, str | None]:
    """戻り値は (decision, answer)。answerはAskUserQuestionで選択肢ボタンが
    押された場合のみ値を持ち、それ以外はNone。
    """
    url = f"http://{BRIDGE_LOCAL_HOST}:{BRIDGE_LOCAL_PORT}/permission-request"
    payload = {
        "tool_name": tool_name,
        "tool_input": tool_input,
        "cwd": cwd,
        "session_id": session_id,
        "intent": intent,
    }
    headers = {"Authorization": f"Bearer {BRIDGE_LOCAL_AUTH_TOKEN}"}
    try:
        resp = requests.post(
            url,
            json=payload,
            headers=headers,
            timeout=(CONNECT_TIMEOUT_SECONDS, BRIDGE_RESPONSE_TIMEOUT_SECONDS + 30),
        )
        resp.raise_for_status()
        data = resp.json()
        decision = data.get("decision")
        if decision not in ("allow", "deny"):
            return None, None
        return decision, data.get("answer")
    except requests.exceptions.RequestException:
        # Bot未接続などの場合は通常の確認プロンプトにフォールバックする(ADR 0002)
        return None, None


def emit(decision: str | None, reason: str = "") -> None:
    if decision is None:
        return  # 何も出力しない = Claude Code側の通常フローに委ねる
    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": decision,
            "permissionDecisionReason": reason,
        }
    }))


def main() -> None:
    hook_input = json.load(sys.stdin)
    tool_name = hook_input.get("tool_name", "")
    tool_input = hook_input.get("tool_input", {}) or {}
    cwd = hook_input.get("cwd", "")
    session_id = hook_input.get("session_id", "")
    transcript_path = hook_input.get("transcript_path", "")
    permission_mode = hook_input.get("permission_mode", "default")

    if permission_mode == "bypassPermissions":
        emit(None)
        return

    verdict = classify(tool_name, tool_input, cwd)
    if verdict == "local_allow":
        emit(None)
        return
    if verdict == "local_deny":
        emit("deny", "ローカルのpermissions.denyに一致したため拒否しました")
        return

    intent = extract_intent(transcript_path)
    decision, answer = ask_discord(tool_name, tool_input, cwd, session_id, intent)
    if decision == "allow":
        emit("allow", "Discord経由で許可されました")
    elif decision == "deny":
        if answer:
            emit("deny", f"ユーザーの回答: {answer}")
        else:
            emit("deny", "Discord経由で拒否されました(応答タイムアウトの場合を含む)")
    else:
        emit(None)


if __name__ == "__main__":
    main()
