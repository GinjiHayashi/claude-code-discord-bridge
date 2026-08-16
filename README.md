# claude-code-discord-bridge
claude codeの指示をdiscord経由で行うためのリポジトリ

## セットアップ手順(Discord関連の準備)

実装を動かす前に、以下の手順でDiscord側の設定と`.env`の値を用意してください。詳細は[CONTEXT.md](./CONTEXT.md)と[docs/adr/](./docs/adr/)も参照してください。

### Stage 1 — Discordの開発者モードを有効化

Discordアプリの「ユーザー設定 → 開発者 → 開発者モード」をONにします。これを有効にしないと、以降のサーバー/チャンネル/ユーザーIDを右クリックからコピーできません。

### Stage 2 — Discord Developer Portalでアプリケーションを作成

https://discord.com/developers/applications にアクセスし、「New Application」から新規アプリケーションを作成します。

- アプリケーション名にはハイフン(`-`)は使用できません。アンダースコア(`_`)は使用可能です(例: `claude_code_bridge`)。

### Stage 3 — Bot Tokenを取得

作成したアプリケーションの「Bot」タブを開きます。新規作成直後は「Add Bot」ボタンは表示されず、最初からBotの設定画面が表示されます。「Reset Token」(または初回表示)でトークンを表示・コピーします。

- 取得値: `DISCORD_BOT_TOKEN`(機密情報。一度しか表示されないので必ずここでコピーし、`.env`に貼り付ける)

### Stage 4 — 必要なGateway Intentsを有効化

同じ「Bot」タブ内の「Privileged Gateway Intents」で、`MESSAGE CONTENT INTENT`をONにします(拒否理由などのテキスト返信を受け取るために必要)。

- 変更後は必ずページ下部の**「変更を保存(Save Changes)」を押してください**。押し忘れると設定が反映されません。

### Stage 5 — OAuth2 URLを生成し、既存の専用サーバーにBotを招待

「OAuth2 → URL Generator」を開き、以下を選択します。

- **Integration Type(連携タイプ)**: **ギルドのインストール(Guild Install)**を選択(「ユーザーのインストール」ではない)
- **Scopes(スコープ)**: `bot`
- **Bot Permissions(ボットの権限)**:
  - 一般権限 → **チャンネルを表示**
  - テキストの権限 → **メッセージを送信**
  - テキストの権限 → **メッセージ履歴を読む**

生成されたURLをコピーしてブラウザで開き、招待先として専用サーバーを選択して認証します。

### Stage 6 — サーバー(Guild)IDを取得

サーバーアイコンを右クリック→「IDをコピー」。

- 取得値: `DISCORD_GUILD_ID`

### Stage 7 — 通知用チャンネルの用意とIDの取得

PermissionRequestの通知を投稿する専用チャンネルを作成(または既存チャンネルを選定)し、右クリック→「IDをコピー」。

- 取得値: `DISCORD_NOTIFY_CHANNEL_ID`

### Stage 8 — 自分のDiscordユーザーIDを取得

**自分(人間)のアカウント**のプロフィールアイコンを右クリック→「IDをコピー」。Botのユーザー IDではない点に注意してください(Botの認証はBot Tokenで行うため不要)。

- 取得値: `DISCORD_ALLOWED_USER_ID`

### Stage 9 — ローカル認証トークンの生成

Discordの画面とは関係なく、PC内で動くBot(常駐プロセス)とHookHandler(Claude Codeのhookから呼ばれるスクリプト)が互いを確認し合うための合言葉をローカルで生成します。これが無いと、PC上の別プログラムが偽の許可要求・許可応答を送れてしまいます。

以下をターミナルで実行してください(本プロジェクトは`uv`構成のため`uv run`経由で実行します)。

```
uv run python -c "import secrets; print(secrets.token_hex(32))"
```

- `secrets.token_hex(32)`は、暗号学的に安全な乱数から64桁の16進数文字列を生成します。
- 表示された文字列をコピーし、`.env`の`BRIDGE_LOCAL_AUTH_TOKEN=`の後ろに貼り付けてください。

### Stage 10 — その他の設定値

`BRIDGE_LOCAL_HOST` / `BRIDGE_LOCAL_PORT` / `BRIDGE_RESPONSE_TIMEOUT_SECONDS`は、`.env.sample`記載のデフォルト値のまま`.env`にコピーして構いません。変更したい場合のみ値を書き換えてください。

すべての値を`.env`に入力したら、実装フェーズに進みます。

## 使い方

### 1. 依存パッケージのインストール

```
uv sync
```

### 2. Hookの登録(初回・新しいPCごとに一度だけ)

```
uv run python scripts/install_hook.py
```

`~/.claude/settings.json`にPreToolUse Hookが登録されます(冪等: 再実行しても重複しません)。実行後はClaude Codeを再起動してください。

### 3. Botの起動(離席前に手動で)

```
uv run python src/claude_code_discord_bridge/bot.py
```

`Discord Botとしてログインしました: ...`と表示されれば起動完了です。起動している間、他のプロジェクトでClaude Codeを使っていて確認が必要な操作が発生すると、指定したDiscordチャンネルに通知が届きます。作業が終わったら`Ctrl+C`で停止して構いません。

### 動作確認のしかた

#### 1. ターミナルA: Botを起動したままにする

```bash
cd /home/ghayashi/personal/claude-code-discord-bridge
uv run python src/claude_code_discord_bridge/bot.py
```

`Discord Botとしてログインしました: ...`と`Local IPC server listening on http://127.0.0.1:8765`が出れば待機状態です。このターミナルはテストの間ずっと起動したままにします。

#### 2. ターミナルB: 疑似的な許可要求を直接送ってHookHandlerを試す

Claude Codeの実セッションを使わず、hook_handler.pyに偽の入力を直接流し込んで一連の流れを確認します。実際のClaude Codeの許可設定状態に左右されないので、最初のテストにはこちらがおすすめです。

```bash
cd /home/ghayashi/personal/claude-code-discord-bridge
echo '{
  "tool_name": "Bash",
  "tool_input": {"command": "echo bridge-test"},
  "cwd": "'"$(pwd)"'",
  "session_id": "manual-test",
  "permission_mode": "default"
}' | uv run python src/claude_code_discord_bridge/hook_handler.py
```

実行するとターミナルはそのまま止まります(応答待ち)。この時点でDiscordの通知チャンネルに「PermissionRequest」のメッセージとボタン(✅許可/❌拒否)が届いているはずなので、スマートフォンのDiscordアプリからどちらかのボタンを押します。

押すと、止まっていたターミナルBに以下のようなJSONが出力されて終了すれば成功です。

```
{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "allow", "permissionDecisionReason": "Discord経由で許可されました"}}
```

(拒否した場合は`"permissionDecision": "deny"`になります)

#### 3. Bot未起動時のフォールバック確認

ターミナルAを`Ctrl+C`で停止した状態で、ターミナルBの同じコマンドをもう一度実行します。今度は数秒で何も出力せず終了すれば、Bot未接続時のフォールバック(通常のローカル確認プロンプトに委ねる、ADR 0002)が正しく動作しています。

```bash
echo '{"tool_name":"Bash","tool_input":{"command":"echo bridge-test"},"cwd":"'"$(pwd)"'","session_id":"manual-test","permission_mode":"default"}' | uv run python src/claude_code_discord_bridge/hook_handler.py
echo "exit=$?"   # 何も出力されず exit=0 になるはず
```

#### 4. Hookの正式登録と、実際のClaude Codeからのテスト

ターミナルBでの確認が成功したら、実際にClaude Code経由でも試します。

```bash
uv run python scripts/install_hook.py
```

実行後、`~/.claude/settings.json`に`hooks.PreToolUse`の項目が追加されていることを確認してください(既存の`permissions`等の設定は保持されます)。

```bash
cat ~/.claude/settings.json
```

**この後、VSCode(または使用しているClaude Codeクライアント)を完全に再起動してください。** Hookはセッション開始時に読み込まれるため、ウィンドウを開いたままでは反映されません。再起動後、ターミナルAでBotを起動した状態で、別プロジェクトのClaude Codeに「これまで許可したことのないBashコマンド」を実行させ、Discordに通知が届くか確認します。

#### つまずいた場合のチェックポイント

- Discordに通知が届かない/VSCode側の通常プロンプトしか出ない → `~/.claude/settings.json`に`hooks.PreToolUse`が登録されているか、その登録後にクライアントを完全に再起動したかを確認する(Hookは起動時にのみ読み込まれる)。
- `install_hook.py`実行後も反映されない → Claude CodeのセッションやVSCodeウィンドウを開いたままだった可能性が高い。完全に閉じて開き直す。
- Botは起動しているのにDiscordに何も届かない → ターミナルAのログにエラーが出ていないか、`.env`の`DISCORD_NOTIFY_CHANNEL_ID`が正しいか、Botがそのチャンネルを見る権限(Stage 5の「チャンネルを表示」「メッセージを送信」)を持っているかを確認する。
