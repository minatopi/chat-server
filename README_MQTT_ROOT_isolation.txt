MQTT_TOPIC_ROOT分離パッチ

ROOTごとにSHA-256先頭16桁で保存先を分離します。
・履歴/アカウント: data/root-<ROOT_ID>.json
・Retained削除対象: retained-topics/root-<ROOT_ID>.txt

collect_retained.py、clear_retained.pyをリポジトリ直下へ配置。
collect-retained.ymlを .github/workflows/collect-retained.yml へ配置。
index.htmlは index_root_data_patch.txt の3か所を変更してください。

GitHub Settings → Secrets and variables → Actions → Variables に
MQTT_TOPIC_ROOT を設定できます。未設定時は chanpro-chat-aK7mQ を使います。

古い data.json は自動移行しません。各ROOTのRetainedデータから再収集します。
