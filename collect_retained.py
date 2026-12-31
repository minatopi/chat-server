import json
import os
import ssl
import time
import threading
from pathlib import Path
from urllib.parse import unquote
import hashlib

import paho.mqtt.client as mqtt

ROOT = os.getenv("MQTT_TOPIC_ROOT", "chanpro-chat-aK7mQ").strip("/")
if not ROOT or any(part in ("", ".", "..") for part in ROOT.split("/")):
    raise ValueError("MQTT_TOPIC_ROOT が不正です")
ROOT_ID = hashlib.sha256(ROOT.encode("utf-8")).hexdigest()[:16]
BROKER = os.getenv("MQTT_HOST", "broker.hivemq.com")
PORT = int(os.getenv("MQTT_PORT", "8883"))
WAIT_SECONDS = max(5, int(os.getenv("COLLECT_WAIT_SECONDS", "25")))
DATA_DIR = Path("data")
TOPICS_DIR = Path("retained-topics")
DATA_FILE = DATA_DIR / f"root-{ROOT_ID}.json"
TOPICS_FILE = TOPICS_DIR / f"root-{ROOT_ID}.txt"

received = {}
received_lock = threading.Lock()
connected = threading.Event()
subscribed = threading.Event()
connection_error = []


def reason_value(reason_code):
    """Paho MQTT v2 ReasonCode -> integer value."""
    return int(getattr(reason_code, "value", reason_code))


def on_connect(client, userdata, flags, reason_code, properties):
    code = reason_value(reason_code)
    if code != 0:
        connection_error.append(f"MQTT接続拒否: {reason_code}")
        connected.set()
        return

    print(f"MQTT接続成功: {BROKER}:{PORT}")
    connected.set()
    result, mid = client.subscribe(f"{ROOT}/#", qos=1)
    if result != mqtt.MQTT_ERR_SUCCESS:
        connection_error.append(f"subscribe開始失敗: rc={result}")
        subscribed.set()
    else:
        print(f"購読要求送信: {ROOT}/# (mid={mid})")


def on_subscribe(client, userdata, mid, reason_codes, properties):
    failed = [
        str(code) for code in (reason_codes or [])
        if getattr(code, "is_failure", False)
        or reason_value(code) >= 128
    ]
    if failed:
        connection_error.append("購読拒否: " + ", ".join(failed))
    else:
        print("Retainedトピック購読が承認されました")
    subscribed.set()


def on_message(client, userdata, msg):
    if not msg.payload:
        return
    try:
        value = json.loads(msg.payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return

    parts = msg.topic.split("/")
    if len(parts) < 3 or parts[0] != ROOT:
        return

    with received_lock:
        received[msg.topic] = (parts, value)


def load_existing_data():
    data = {"version": 2, "mqttTopicRoot": ROOT, "updatedAt": None, "accounts": {}, "rooms": {}}
    if not DATA_FILE.exists():
        return data

    try:
        old = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    except Exception as exc:
        raise RuntimeError(f"既存data.jsonを読み込めません: {exc}") from exc

    if isinstance(old, dict):
        stored_root = old.get("mqttTopicRoot")
        if stored_root is not None and stored_root != ROOT:
            raise RuntimeError("保存データのMQTT_TOPIC_ROOTが一致しません。混在防止のため処理を中止します")
        data.update(old)
    data["mqttTopicRoot"] = ROOT
    data.setdefault("accounts", {})
    data.setdefault("rooms", {})
    return data


def merge_records(data, records):
    accounts = data.setdefault("accounts", {})
    rooms = data.setdefault("rooms", {})

    for topic, (parts, value) in records.items():
        if parts[1] == "accounts" and len(parts) == 3:
            key = unquote(parts[2])
            if isinstance(value, dict) and value.get("deleted") is True:
                accounts.pop(key, None)
            else:
                accounts[key] = value

        elif (
            parts[1] == "rooms"
            and len(parts) >= 5
            and parts[3] == "messages"
            and isinstance(value, dict)
        ):
            room = unquote(parts[2])
            room_data = rooms.setdefault(room, {"messages": []})
            messages = room_data.setdefault("messages", [])
            message_id = value.get("id")

            if message_id and not any(
                isinstance(item, dict) and item.get("id") == message_id
                for item in messages
            ):
                messages.append(value)

            messages.sort(
                key=lambda item: item.get("time", 0)
                if isinstance(item, dict) else 0
            )
            room_data["messages"] = messages[-100:]


def main():
    data = load_existing_data()

    client = mqtt.Client(
        callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
        client_id=f"gh-retained-{int(time.time())}",
        protocol=mqtt.MQTTv5,
    )
    client.on_connect = on_connect
    client.on_subscribe = on_subscribe
    client.on_message = on_message
    client.tls_set(cert_reqs=ssl.CERT_REQUIRED)

    print(f"MQTT接続開始: {BROKER}:{PORT} / {ROOT}/#")
    client.connect(BROKER, PORT, keepalive=60)
    client.loop_start()

    try:
        if not connected.wait(15):
            raise RuntimeError("MQTT接続応答が15秒以内に届きませんでした")
        if connection_error:
            raise RuntimeError(connection_error[-1])
        if not subscribed.wait(15):
            raise RuntimeError("MQTT購読承認が15秒以内に届きませんでした")
        if connection_error:
            raise RuntimeError(connection_error[-1])

        print(f"Retained配信待機: {WAIT_SECONDS}秒")
        time.sleep(WAIT_SECONDS)

        with received_lock:
            records = dict(received)

        DATA_DIR.mkdir(parents=True, exist_ok=True)
        TOPICS_DIR.mkdir(parents=True, exist_ok=True)
        merge_records(data, records)
        data["updatedAt"] = int(time.time() * 1000)
        DATA_FILE.write_text(
            json.dumps(data, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

        # 削除対象は今回実際に受信できたRetainedトピックだけ
        TOPICS_FILE.write_text(
            "\n".join(records.keys()) + ("\n" if records else ""),
            encoding="utf-8",
        )

        account_count = sum(
            1 for parts, _ in records.values()
            if len(parts) == 3 and parts[1] == "accounts"
        )
        message_count = sum(
            1 for parts, _ in records.values()
            if len(parts) >= 5 and parts[1] == "rooms" and parts[3] == "messages"
        )
        print(f"回収したRetainedレコード: {len(records)}")
        print(f"  アカウント: {account_count}")
        print(f"  メッセージ: {message_count}")
        print(f"  MQTTルート: {ROOT}")
        print(f"  GitHub保存先: {DATA_FILE}")

    finally:
        client.disconnect()
        client.loop_stop()


if __name__ == "__main__":
    main()
