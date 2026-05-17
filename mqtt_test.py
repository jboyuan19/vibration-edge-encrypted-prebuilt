import paho.mqtt.client as mqtt
import time
import json
import os

log = []
def log_msg(msg):
    log.append(msg)
    print(msg, flush=True)

received = []

def on_connect(client, userdata, flags, rc, props=None):
    log_msg(f"[CONNECT] rc={rc} {'OK' if rc==0 else 'FAIL'}")

def on_message(client, userdata, msg):
    payload = msg.payload.decode(errors='replace')
    if len(payload) > 500:
        payload = payload[:500] + '...'
    received.append((msg.topic, payload))
    log_msg(f"[RECV] {msg.topic} => {payload}")

client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id='cli-test-01')
client.on_connect = on_connect
client.on_message = on_message

try:
    log_msg("[INFO] Connecting to 192.168.1.123:1883 ...")
    client.connect('192.168.1.123', 1883, keepalive=10)
    client.loop_start()

    client.subscribe('eae/#', qos=1)
    log_msg("[INFO] Subscribed to eae/#")

    time.sleep(6)

    client.publish('eae/sensor/vibration', json.dumps({'test': True, 'ts': time.time()}))
    log_msg("[INFO] Published test message to eae/sensor/vibration")

    time.sleep(3)

    client.loop_stop()
    client.disconnect()
    log_msg(f"[DONE] Received {len(received)} messages")
except Exception as e:
    log_msg(f"[ERROR] {e}")

with open('C:/Users/17879/vibration-edge-encrypted_prebuilt_202603/mqtt_log.txt', 'w') as f:
    f.write('\n'.join(log))
