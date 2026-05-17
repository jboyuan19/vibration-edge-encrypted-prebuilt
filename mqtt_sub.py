"""MQTT subscriber - usage: python mqtt_sub.py <broker> <topic> [port]"""
import paho.mqtt.client as mqtt
import sys
import time

broker = sys.argv[1] if len(sys.argv) > 1 else '127.0.0.1'
topic = sys.argv[2] if len(sys.argv) > 2 else '#'
port = int(sys.argv[3]) if len(sys.argv) > 3 else 1883

def on_connect(client, userdata, flags, rc, props=None):
    if rc == 0:
        print(f"[CONNECTED] {broker}:{port}")
    else:
        print(f"[ERROR] rc={rc}")

def on_message(client, userdata, msg):
    print(f"{msg.topic} => {msg.payload.decode(errors='replace')}")

client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
client.on_connect = on_connect
client.on_message = on_message
client.connect(broker, port, keepalive=60)
client.subscribe(topic)
print(f"[SUBSCRIBING] {topic} @ {broker}:{port} ...")
client.loop_forever()
