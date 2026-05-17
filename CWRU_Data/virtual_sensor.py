import pandas as pd
import paho.mqtt.client as mqtt
import time
import json
import os

# ==============================================
# 物理层与协议层配置
# ==============================================
MQTT_BROKER = "127.0.0.1"  # 纯软联调阶段，数据不离开本机
MQTT_PORT = 1883
PUBLISH_TOPIC = "eae/sensor/vibration"  # 严格对齐 2 号位 EAE 的接收通道
SAMPLING_INTERVAL = 1.0  # 模拟物理传感器的 1Hz 采样频率

# ==============================================
# 核心逻辑：数据泵（Data Pump）
# ==============================================
def load_physical_dataset(file_path):
    """模拟传感器初始化：将静态文件加载为系统内存中的连续数据流"""
    if not os.path.exists(file_path):
        print(f"[致命错误] 物理数据源缺失: 找不到文件 {file_path}")
        return None
        
    try:
        if file_path.endswith('.csv'):
            df = pd.read_csv(file_path)
        else:
            df = pd.read_excel(file_path)
        print(f"[系统初始化] 数据源加载成功，共 {len(df)} 条物理采样记录。")
        return df
    except Exception as e:
        print(f"[致命错误] 数据解析失败，请检查文件编码或格式: {e}")
        return None

def start_data_injection(file_path):
    """模拟传感器运行：按固定时钟节拍向工业大动脉注入数据"""
    df = load_physical_dataset(file_path)
    if df is None:
        return

    # 建立与数字邮局的物理TCP连接
    client = mqtt.Client()
    try:
        client.connect(MQTT_BROKER, MQTT_PORT, 60)
        print(f"[网络就绪] 成功接入 Mosquitto 代理 ({MQTT_BROKER}:{MQTT_PORT})\n")
    except ConnectionRefusedError:
        print(f"[网络熔断] 邮局拒绝连接。请检查 1883 端口是否开放，或防火墙设置。")
        return

    print("="*60)
    print(f"🚀 虚拟振动传感器已启动，注入频率: {SAMPLING_INTERVAL}秒/次")
    print("="*60)

    # 模拟时间轴的线性推移
    for index, row in df.iterrows():
        try:
            # 提取物理特征（注意：这里的键名 DE_time 必须与你的实际 Excel 表头完全一致！）
            # 如果你的表头叫 "vibration" 或 "驱动端加速度"，请手动修改下面的 row.get() 里的字符串
            sensor_payload = {
                "timestamp": int(time.time() * 1000),
                "vibration_de": round(float(row.get('DE_time', 0.0)), 4),  # 驱动端振动
                "vibration_fe": round(float(row.get('FE_time', 0.0)), 4),  # 风扇端振动
                "rpm": int(row.get('RPM', 1500))                           # 实时转速
            }

            # 协议封包：将 Python 字典序列化为工业标准 JSON 报文
            json_packet = json.dumps(sensor_payload)
            
            # 发送至总线
            client.publish(PUBLISH_TOPIC, json_packet)
            print(f"[时序 {index}] 📤 数据已推入大动脉 -> {json_packet}")

            # 硬件节拍器：严格遵守设定的采样间隔
            time.sleep(SAMPLING_INTERVAL)
            
        except Exception as e:
            print(f"[异常] 第 {index} 行数据存在脏值，已跳过: {e}")
            continue

if __name__ == "__main__":
    # 前提条件：你必须通过 Xftp 等工具，将你的西储大学 Excel 或 CSV 文件传到这个 Python 脚本的同级目录下
    DATA_FILE = "cwru_data.csv"  # 替换为你真实的文件名
    start_data_injection(DATA_FILE)