"""测试用虚拟传感器 — 批量发送振动数据到 MQTT broker"""
import paho.mqtt.client as mqtt
import json
import time
import os
import sys
import csv

MQTT_BROKER = os.environ.get("MQTT_BROKER", "broker.emqx.io")
MQTT_PORT = int(os.environ.get("MQTT_PORT", "1883"))
PUBLISH_TOPIC = "eae/sensor/vibration"
CHUNK_SIZE = 4096  # 每次发送一个完整窗口的数据
INTERVAL = 2.0  # 发送间隔（秒）


def load_csv_samples(file_path):
    """读取 CSV 振动数据，返回 (DE 数组, FE 数组, RPM 列表)"""
    de_vals, fe_vals, rpms = [], [], []
    with open(file_path, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            de_vals.append(float(row["DE_time"]))
            fe_vals.append(float(row["FE_time"]))
            rpms.append(int(row.get("RPM", 0)))
    return de_vals, fe_vals, rpms


def main():
    data_file = sys.argv[1] if len(sys.argv) > 1 else "CWRU_Data/cwru_fault.csv"

    print(f"[加载] 读取数据: {data_file}")
    de_vals, fe_vals, rpms = load_csv_samples(data_file)
    total = len(de_vals)
    print(f"[加载] 共 {total} 条记录")

    client = mqtt.Client()
    client.connect(MQTT_BROKER, MQTT_PORT, 60)
    print(f"[连接] Broker: {MQTT_BROKER}:{MQTT_PORT}")

    # 分批发送：每次发送 CHUNK_SIZE 条
    offset = 0
    while offset < total:
        chunk_de = de_vals[offset : offset + CHUNK_SIZE]
        chunk_fe = fe_vals[offset : offset + CHUNK_SIZE]
        chunk_rpm = rpms[offset : offset + CHUNK_SIZE]

        # 发送 DE 端数据
        payload_de = {
            "sensor_id": "cwru_de",
            "vibration_de": chunk_de,
            "rpm": chunk_rpm[0] if chunk_rpm else 0,
            "chunk_offset": offset,
            "chunk_size": len(chunk_de),
        }
        client.publish(PUBLISH_TOPIC, json.dumps(payload_de))
        print(f"[发送 DE] offset={offset}  size={len(chunk_de)}  "
              f"rms={sum(x*x for x in chunk_de)/len(chunk_de)**0.5:.4f}")

        # 发送 FE 端数据
        payload_fe = {
            "sensor_id": "cwru_fe",
            "vibration_fe": chunk_fe,
            "rpm": chunk_rpm[0] if chunk_rpm else 0,
            "chunk_offset": offset,
            "chunk_size": len(chunk_fe),
        }
        client.publish(PUBLISH_TOPIC, json.dumps(payload_fe))
        print(f"[发送 FE] offset={offset}  size={len(chunk_fe)}  "
              f"rms={sum(x*x for x in chunk_fe)/len(chunk_fe)**0.5:.4f}")

        offset += CHUNK_SIZE
        time.sleep(INTERVAL)

    print(f"[完成] 共发送 {total} 条记录")
    client.disconnect()


if __name__ == "__main__":
    main()
