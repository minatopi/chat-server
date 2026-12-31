import os
from pathlib import Path
import ssl
import time
import hashlib
import paho.mqtt.client as mqtt

ROOT = os.getenv("MQTT_TOPIC_ROOT", "chanpro-chat-aK7mQ").strip("/")
if not ROOT or any(part in ("", ".", "..") for part in ROOT.split("/")):
    raise ValueError("MQTT_TOPIC_ROOT が不正です")
ROOT_ID = hashlib.sha256(ROOT.encode("utf-8")).hexdigest()[:16]
BROKER = os.getenv("MQTT_HOST", "broker.hivemq.com")
PORT = int(os.getenv("MQTT_PORT", "8883"))
TOPICS_FILE = Path("retained-topics") / f"root-{ROOT_ID}.txt"

if not TOPICS_FILE.exists():
    print(f"削除対象ファイルなし: {TOPICS_FILE}")
    raise SystemExit(0)

topics = [line.strip() for line in TOPICS_FILE.read_text(encoding="utf-8").splitlines() if line.strip()]
if any(not topic.startswith(ROOT + "/") for topic in topics):
    raise RuntimeError("別のMQTT_TOPIC_ROOTのトピックが混入しているため削除を中止します")
if not topics:
    print("削除対象なし")
    raise SystemExit(0)

client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"gh-clean-{int(time.time())}")
client.tls_set(cert_reqs=ssl.CERT_REQUIRED)
client.connect(BROKER, PORT, 60)
client.loop_start()
try:
    info = [client.publish(topic, payload=b"", qos=1, retain=True) for topic in topics]
    for item in info:
        item.wait_for_publish(timeout=10)
        if not item.is_published():
            raise RuntimeError("Retained削除のpublish確認に失敗しました")
finally:
    client.loop_stop()
    client.disconnect()
print(f"Retained削除完了: {len(topics)}件 / ROOT={ROOT}")
