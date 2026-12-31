# MQTT Chat PRO - アカウント認証 / GitHub定期保存

## ファイル
- `index.html`: チャット本体。MQTT設定はHTML冒頭の `APP_CONFIG` に集約。
- `data.json`: GitHubに保存するアカウント・チャット履歴。
- `collect_retained.py`: MQTT Retainedを読み、data.jsonへ統合。
- `clear_retained.py`: GitHub push成功後に回収済みRetainedを削除。
- `.github/workflows/collect-retained.yml`: 3時間ごとの自動実行。

## 配置
この一式を `minatopi.github.io` リポジトリの公開ルートに配置します。
GitHub Pagesで `https://minatopi.github.io/chat-server/data.json` が読めるようにしてください。
ActionsのWorkflow permissionsは `Read and write permissions` にします。

## MQTT設定
`index.html` の先頭にある `APP_CONFIG` の次の値を変更できます。
- `MQTT_BROKER_URL`
- `MQTT_TOPIC_ROOT`（Python側の `MQTT_TOPIC_ROOT` と同じ値）
- `MQTT_SUBSCRIBE_TOPICS`
- `GITHUB_DATA_URL`

## アカウント仕様
- 新規作成 / ログイン
- PBKDF2-SHA256、ランダム16バイトsalt、310,000反復
- パスワードそのものは送信・保存しない
- MQTT Retainedにアカウントレコードを一時保存
- GitHubの `data.json` の `accounts` に統合
- チャット履歴はルームごとに最新100件

## 重要なセキュリティ制限
この構成はブラウザだけで認証判定するデモ用です。公開MQTTブローカーではトピックを第三者が購読・上書きでき、GitHub Pages上のdata.jsonが公開される場合はアカウント名・salt・ハッシュ値も公開されます。PBKDF2はオフライン解析のコストを上げますが、公開ハッシュを秘密にするものではありません。また、クライアント側だけの認証は改ざんを防止できません。実際のユーザーアカウントや個人情報には使用しないでください。実運用では認証・アクセス制御を備えたサーバー側APIと非公開DBが必要です。

GitHub Actionsのcronは3時間間隔で起動する設定ですが、GitHub側の混雑により遅延する場合があります。削除はGitHubへのpushが成功した後にのみ実行します。
