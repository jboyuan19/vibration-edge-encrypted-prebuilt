import paho.mqtt.client as mqtt
import json
import math
import time

# ==============================================
# 架构坐标轴对齐（严格按照侯博文画的图纸配置）
# ==============================================
MQTT_BROKER = "127.0.0.1"  # 目前仍在虚拟机内部互搏
MQTT_PORT = 1883
TOPIC_SUBSCRIBE = "eae/sensor/vibration"  # 接收虚拟传感器的数据
TOPIC_PUBLISH = "eae/control/command"     # 往 EAE 下发指令

# 核心工业阈值设定 (RMS 均方根预警线)
VIBRATION_THRESHOLD = 2.5  

# ==============================================
# 核心数据处理栈
# ==============================================
def calculate_rms(data_list):
    """计算物理量的 RMS (均方根值)，工业界评估振动能量的最标准算法"""
    if not data_list:
        return 0
    squares_sum = sum([val**2 for val in data_list])
    return math.sqrt(squares_sum / len(data_list))

# 我们用一个极简的滑动窗口来平滑数据，防止单次毛刺导致误报
vibration_window = []
WINDOW_SIZE = 3

def process_and_decide(payload_str):
    """拓扑图中的 [Data Cleaning -> Feature Eng. -> AI Inference]"""
    global vibration_window
    
    try:
        # 1. 数据解析
        data = json.loads(payload_str)
        vib_de = data.get("vibration_de", 0.0)
        current_rpm = data.get("rpm", 1500)
        
        # 2. 特征工程 (装填滑动窗口)
        vibration_window.append(vib_de)
        if len(vibration_window) > WINDOW_SIZE:
            vibration_window.pop(0) # 维持窗口大小
            
        # 3. "AI" 推理 (MVP版采用 RMS 统计算法)
        current_rms = calculate_rms(vibration_window)
        
        print(f"⚡ [监测] 当前振动(DE): {vib_de:.4f} | 能量特征(RMS): {current_rms:.4f}")
        
        # 4. 决策与控制下发
        if current_rms > VIBRATION_THRESHOLD:
            print("\033[91m🚨 [警告] 轴承进入衰退期！系统判定异常！")
            
            # 
            # 
            # 生成拓扑图里约定的 JSON 降速报文
            command_packet = {
                "action": "SLOW_DOWN",
                "target": 1000,
                "reason": "High RMS Vibration",
                "rms_value": round(current_rms, 4)
            }
            # 发射！
            mqtt_client.publish(TOPIC_PUBLISH, json.dumps(command_packet))
            print(f"\033[91m📤 [下发指令] -> {command_packet}\n")
            
            # 触发一次报警后，清空窗口，防止疯狂重复发报文（冷却机制）
            vibration_window.clear() 
            
    except Exception as e:
        print(f"[数据脏点清洗] 丢弃无效报文: {e}")

# ==============================================
# MQTT 神经网路事件回调
# ==============================================
def on_connect(client, userdata, flags, rc):
    if rc == 0:
        print("✅ 大脑已成功接入 Mosquitto 神经中枢！")
        client.subscribe(TOPIC_SUBSCRIBE)
        print(f"👂 正在监听传感器主题: {TOPIC_SUBSCRIBE} ...\n")
        print("="*60)
    else:
        print(f"❌ 神经接入失败，错误码 {rc}")

def on_message(client, userdata, msg):
    # 收到传感器数据，立刻交给大脑处理
    process_and_decide(msg.payload.decode())

# ==============================================
# 守护进程启动
# ==============================================
if __name__ == "__main__":
    print("="*60)
    print("🧠 工业能效 AI 预警大脑 (MVP版) 正在启动...")
    
    mqtt_client = mqtt.Client()
    mqtt_client.on_connect = on_connect
    mqtt_client.on_message = on_message
    
    try:
        mqtt_client.connect(MQTT_BROKER, MQTT_PORT, 60)
        # 启动网络循环，永远倾听大动脉里的数据
        mqtt_client.loop_forever()
    except KeyboardInterrupt:
        print("\n🛑 大脑进程已安全终止。")