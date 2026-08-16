# HookベースでPermissionRequestを転送する(Agent SDKラッパーは不採用)

Agent SDKの`canUseTool`コールバックは、確認が必要な操作だけを正確に呼び出せるが、VSCode拡張機能経由のセッションには適用できない(拡張はバンドルされたCLIを子プロセスとして起動するため)。一方、`settings.json`のHooks(PreToolUse等)はTerminal・VSCode拡張・Desktop app・Claude Code on the webすべてで共通して動作する。VSCode拡張との互換性を優先し、PreToolUse Hook + ApproximateFilterでの実装を採用する。代償として、確認要否の判定精度はCanUseToolほど正確ではない(Claude Code内部の許可判定ロジックとの完全一致は保証されない)。
