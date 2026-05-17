"""MQTT publisher - usage: python mqtt_pub.py <broker> <topic> <message> [port]"""
import paho.mqtt.client as mqtt
import sys
import time

broker = sys.argv[1] if len(sys.argv) > 1 else '127.0.0.1'
topic = sys.argv[2] if len(sys.argv) > 2 else 'test'
msg = sys.argv[3] if len(sys.argv) > 3 else 'hello'
port = int(sys.argv[4]) if len(sys.argv) > 4 else 1883

def on_connect(client, userdata, flags, rc, props=None):
    print(f"[CONNECTED] rc={rc}")

client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
client.on_connect = on_connect
client.connect(broker, port, keepalive=60)
client.loop_start()
time.sleep(0.5)

info = client.publish(topic, msg)
info.wait_for_publish()
print(f"[PUBLISHED] {topic} => {msg}")

client.loop_stop()
client.disconnect()
