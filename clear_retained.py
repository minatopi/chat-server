import os
from pathlib import Path
import ssl
import time
import paho.mqtt.client as mqtt

BROKER = os.getenv("MQTT_HOST", "broker.hivemq.com")
PORT = int(os.getenv("MQTT_PORT", "8883"))
topics = [line.strip() for line in Path("retained-topics.txt").read_text(encoding="utf-8").splitlines() if line.strip()]
if not topics:
    print("削除対象なし")
    raise SystemExit(0)

client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"gh-clean-{int(time.time())}")
client.tls_set(cert_reqs=ssl.CERT_REQUIRED)
client.connect(BROKER, PORT, 60)
client.loop_start()
info = []
for topic in topics:
    info.append(client.publish(topic, payload=b"", qos=1, retain=True))
for item in info:
    item.wait_for_publish(timeout=10)
    if not item.is_published():
        raise RuntimeError("Retained削除のpublish確認に失敗しました")
client.loop_stop()
client.disconnect()
print(f"Retained削除完了: {len(topics)}件")
