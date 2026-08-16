# Claude Code Discord Bridge

Claude Codeがツール実行の許可を求めてきた際に、Discord経由でスマートフォンなどから許可/拒否を行えるようにする仲介の仕組み。

## Language

**PermissionRequest**:
Claude Codeがツール実行前に判断を求めてくる単位。Claude Code側の許可設定(allow-list等)で自動承認されないものだけが対象になる。
_Avoid_: 確認、プロンプト、approval

**Bridge**:
本リポジトリが提供する、Claude CodeのHookとDiscordを仲介する仕組み全体の呼称。BotとHookHandlerから成る。
_Avoid_: システム、アプリ

**Bot**:
Discordサーバーに接続し、PermissionRequestの通知と応答受付を行う常駐プロセス。使用者が作業開始前に手動で起動する。
_Avoid_: デーモン、サーバー

**HookHandler**:
Claude CodeのPreToolUseフックから起動され、PermissionRequestをBotへ転送して応答を待つスクリプト。Botに接続できない場合はローカルの確認プロンプトにフォールバックする。
_Avoid_: フックスクリプト

**ApproximateFilter**:
HookHandlerが`settings.json`の許可設定を解釈し、そのツール呼び出しが本来ユーザー確認を要するかどうかを推定するロジック。Claude Code内部の判定との完全一致は保証しない。
_Avoid_: 許可判定(曖昧なため)
