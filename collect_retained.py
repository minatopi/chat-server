import json
import os
import ssl
import time
from pathlib import Path
from urllib.parse import unquote
import paho.mqtt.client as mqtt

# HTML冒頭の APP_CONFIG.MQTT_TOPIC_ROOT と必ず一致させる
ROOT = os.getenv("MQTT_TOPIC_ROOT", "chanpro-chat-aK7mQ")
BROKER = os.getenv("MQTT_HOST", "broker.hivemq.com")
PORT = int(os.getenv("MQTT_PORT", "8883"))
WAIT_SECONDS = int(os.getenv("COLLECT_WAIT_SECONDS", "20"))
DATA_FILE = Path("data.json")
received = {}

def on_connect(client, userdata, flags, reason_code, properties=None):
    if int(reason_code) == 0:
        client.subscribe(f"{ROOT}/#", qos=1)

def on_message(client, userdata, msg):
    if not msg.payload:
        return
    try:
        value = json.loads(msg.payload.decode("utf-8"))
    except Exception:
        return
    parts = msg.topic.split("/")
    if len(parts) < 3 or parts[0] != ROOT:
        return
    received[msg.topic] = (parts, value)

def main():
    data = {"version": 2, "updatedAt": None, "accounts": {}, "rooms": {}}
    if DATA_FILE.exists():
        try:
            old = json.loads(DATA_FILE.read_text(encoding="utf-8"))
            if isinstance(old, dict):
                data.update(old)
        except Exception as exc:
            raise RuntimeError(f"既存data.jsonを読み込めません: {exc}")

    client = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION2,
        client_id=f"gh-retained-{int(time.time())}"
    )
    client.on_connect = on_connect
    client.on_message = on_message
    client.tls_set(cert_reqs=ssl.CERT_REQUIRED)
    client.connect(BROKER, PORT, 60)
    client.loop_start()
    time.sleep(WAIT_SECONDS)

    accounts = data.setdefault("accounts", {})
    rooms = data.setdefault("rooms", {})
    for topic, (parts, value) in received.items():
        if parts[1] == "accounts" and len(parts) == 3:
            key = unquote(parts[2])
            # ハッシュ化済みパスワード検証値を含むアカウントレコード
            accounts[key] = value
        elif parts[1] == "rooms" and len(parts) >= 5 and parts[3] == "messages":
            room = unquote(parts[2])
            room_data = rooms.setdefault(room, {"messages": []})
            messages = room_data.setdefault("messages", [])
            message_id = value.get("id")
            if message_id and not any(item.get("id") == message_id for item in messages):
                messages.append(value)
            messages.sort(key=lambda item: item.get("time", 0))
            room_data["messages"] = messages[-100:]

    data["updatedAt"] = int(time.time() * 1000)
    DATA_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    Path("retained-topics.txt").write_text(
        "\n".join(received.keys()) + ("\n" if received else ""), encoding="utf-8"
    )
    print(f"回収したRetainedレコード: {len(received)}")

    client.loop_stop()
    client.disconnect()

if __name__ == "__main__":
    main()
