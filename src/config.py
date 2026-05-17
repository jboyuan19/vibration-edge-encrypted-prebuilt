"""
振动边缘分析器 — 全局配置。
所有参数均支持环境变量覆盖，适配施耐德 M590D 等工业边缘控制器。
"""
import os

# ---------------------------------------------------------------------------
# 采样与 FFT 参数
# ---------------------------------------------------------------------------
SAMPLE_RATE = int(os.getenv("VE_SAMPLE_RATE", "25600"))
FFT_SIZE = int(os.getenv("VE_FFT_SIZE", "16384"))
OVERLAP = float(os.getenv("VE_OVERLAP", "0.5"))
WINDOW = os.getenv("VE_WINDOW", "hann")
FEATURE_WINDOW_SEC = float(os.getenv("VE_FEATURE_WINDOW_SEC", "1.0"))

# ---------------------------------------------------------------------------
# 告警阈值（可通过 MQTT 配置主题热更新）
# ---------------------------------------------------------------------------
ALERT_RMS_THRESHOLD = float(os.getenv("VE_ALERT_RMS_THRESHOLD", "10.0"))
ALERT_PEAK_THRESHOLD = float(os.getenv("VE_ALERT_PEAK_THRESHOLD", "50.0"))
# 峭度告警阈值（峭度 > 3 通常意味着轴承故障冲击）
ALERT_KURTOSIS_THRESHOLD = float(os.getenv("VE_ALERT_KURTOSIS_THRESHOLD", "5.0"))

# ---------------------------------------------------------------------------
# MQTT 连接
# ---------------------------------------------------------------------------
MQTT_BROKER = os.getenv("MQTT_BROKER", "127.0.0.1")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))
MQTT_TOPIC_SUBSCRIBE = os.getenv("MQTT_TOPIC_SUBSCRIBE", "eae/sensor/vibration")
MQTT_TOPIC_PUBLISH = os.getenv("MQTT_TOPIC_PUBLISH", "eae/control/command")
MQTT_TOPIC_CONFIG = os.getenv("MQTT_TOPIC_CONFIG", "eae/control/config")
MQTT_CLIENT_ID = os.getenv("MQTT_CLIENT_ID", "vibration-edge")
MQTT_KEEPALIVE = int(os.getenv("MQTT_KEEPALIVE", "60"))
MQTT_QOS = int(os.getenv("MQTT_QOS", "1"))

# TLS（生产环境必须启用）
MQTT_TLS_ENABLED = os.getenv("MQTT_TLS_ENABLED", "0") == "1"
MQTT_TLS_CA_CERT = os.getenv("MQTT_TLS_CA_CERT", "/app/certs/ca.crt")
MQTT_TLS_CLIENT_CERT = os.getenv("MQTT_TLS_CLIENT_CERT", "/app/certs/client.crt")
MQTT_TLS_CLIENT_KEY = os.getenv("MQTT_TLS_CLIENT_KEY", "/app/certs/client.key")

# 重连退避（避免雪崩）
MQTT_RECONNECT_MIN_DELAY = int(os.getenv("MQTT_RECONNECT_MIN_DELAY", "1"))
MQTT_RECONNECT_MAX_DELAY = int(os.getenv("MQTT_RECONNECT_MAX_DELAY", "120"))

# ---------------------------------------------------------------------------
# 滑动窗口与内存保护
# ---------------------------------------------------------------------------
WINDOW_SIZE = int(os.getenv("VE_WINDOW_SIZE", "4096"))
# 单传感器缓冲区上限（防止 OOM），超过则丢弃最旧数据
BUFFER_MAX_SIZE = int(os.getenv("VE_BUFFER_MAX_SIZE", str(WINDOW_SIZE * 4)))

# ---------------------------------------------------------------------------
# 多传感器
# ---------------------------------------------------------------------------
# 设为 1 则按 sensor_id 分别维护缓冲区，适合多个测点同时监测
MULTI_SENSOR = os.getenv("VE_MULTI_SENSOR", "1") == "1"

# ---------------------------------------------------------------------------
# Modbus TCP（可选，直接轮询支持 Modbus 的振动传感器）
# ---------------------------------------------------------------------------
MODBUS_ENABLED = os.getenv("MODBUS_ENABLED", "0") == "1"
MODBUS_HOST = os.getenv("MODBUS_HOST", "192.168.2.100")
MODBUS_PORT = int(os.getenv("MODBUS_PORT", "502"))
MODBUS_UNIT_ID = int(os.getenv("MODBUS_UNIT_ID", "1"))
MODBUS_REGISTER_START = int(os.getenv("MODBUS_REGISTER_START", "0"))
MODBUS_REGISTER_COUNT = int(os.getenv("MODBUS_REGISTER_COUNT", "16"))
MODBUS_POLL_INTERVAL = float(os.getenv("MODBUS_POLL_INTERVAL", "1.0"))

# ---------------------------------------------------------------------------
# 数据持久化
# ---------------------------------------------------------------------------
SQLITE_PATH = os.getenv("VE_SQLITE_PATH", "/app/data/alerts.db")
ALERT_RETENTION_DAYS = int(os.getenv("VE_ALERT_RETENTION_DAYS", "90"))

# ---------------------------------------------------------------------------
# 日志
# ---------------------------------------------------------------------------
LOG_LEVEL = os.getenv("VE_LOG_LEVEL", "INFO")
LOG_FILE = os.getenv("VE_LOG_FILE", "/app/logs/vibration-edge.log")
LOG_MAX_BYTES = int(os.getenv("VE_LOG_MAX_BYTES", str(10 * 1024 * 1024)))
LOG_BACKUP_COUNT = int(os.getenv("VE_LOG_BACKUP_COUNT", "5"))

# ---------------------------------------------------------------------------
# 健康检查 / 指标 / 趋势 API
# ---------------------------------------------------------------------------
METRICS_HOST = os.getenv("VE_METRICS_HOST", "0.0.0.0")
METRICS_PORT = int(os.getenv("VE_METRICS_PORT", "9001"))
