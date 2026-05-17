"""
振动分析边缘端入口 — 适配施耐德 M590D 等工业边缘控制器。

用法:
  python -m src.main                  # MQTT + Modbus + Metrics（默认）
  python -m src.main --mqtt           # 同上
  python -m src.main --demo           # 模拟信号演示
  python -m src.main --input data.csv # 离线文件分析
  python -m src.main --listen :9000   # HTTP 分析服务（调试用）
"""
import argparse
import json
import logging
import math
import os
import sqlite3
import sys
import threading
import time
from http.server import HTTPServer, BaseHTTPRequestHandler
from logging.handlers import RotatingFileHandler

sys.path.insert(0, os.path.abspath(os.path.dirname(__file__)))

import numpy as np

from vibration_analyzer import VibrationEdgeAnalyzer
from config import (
    SAMPLE_RATE,
    MQTT_BROKER, MQTT_PORT, MQTT_TOPIC_SUBSCRIBE, MQTT_TOPIC_PUBLISH,
    MQTT_TOPIC_CONFIG, MQTT_CLIENT_ID, MQTT_KEEPALIVE, MQTT_QOS,
    MQTT_TLS_ENABLED, MQTT_TLS_CA_CERT, MQTT_TLS_CLIENT_CERT, MQTT_TLS_CLIENT_KEY,
    MQTT_RECONNECT_MIN_DELAY, MQTT_RECONNECT_MAX_DELAY,
    WINDOW_SIZE, BUFFER_MAX_SIZE, MULTI_SENSOR,
    MODBUS_ENABLED, MODBUS_HOST, MODBUS_PORT, MODBUS_UNIT_ID,
    MODBUS_REGISTER_START, MODBUS_REGISTER_COUNT, MODBUS_POLL_INTERVAL,
    ALERT_RMS_THRESHOLD, ALERT_PEAK_THRESHOLD, ALERT_KURTOSIS_THRESHOLD,
    SQLITE_PATH, ALERT_RETENTION_DAYS,
    LOG_LEVEL, LOG_FILE, LOG_MAX_BYTES, LOG_BACKUP_COUNT,
    METRICS_HOST, METRICS_PORT,
)


# ---------------------------------------------------------------------------
# 日志初始化
# ---------------------------------------------------------------------------
def setup_logging():
    os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
    root = logging.getLogger()
    root.setLevel(getattr(logging, LOG_LEVEL.upper(), logging.INFO))

    fmt = logging.Formatter(
        "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
    )
    console = logging.StreamHandler(sys.stdout)
    console.setFormatter(fmt)
    root.addHandler(console)

    file_handler = RotatingFileHandler(
        LOG_FILE, maxBytes=LOG_MAX_BYTES, backupCount=LOG_BACKUP_COUNT, encoding="utf-8"
    )
    file_handler.setFormatter(fmt)
    root.addHandler(file_handler)

    return logging.getLogger("vibration-edge")


logger = setup_logging()


# ---------------------------------------------------------------------------
# 可热更新的阈值（通过 MQTT 配置主题动态修改）
# ---------------------------------------------------------------------------
class RuntimeConfig:
    def __init__(self):
        self.rms_threshold = ALERT_RMS_THRESHOLD
        self.peak_threshold = ALERT_PEAK_THRESHOLD
        self.kurtosis_threshold = ALERT_KURTOSIS_THRESHOLD
        self._lock = threading.Lock()

    def apply_json(self, payload: dict):
        with self._lock:
            if "rms_threshold" in payload:
                self.rms_threshold = float(payload["rms_threshold"])
            if "peak_threshold" in payload:
                self.peak_threshold = float(payload["peak_threshold"])
            if "kurtosis_threshold" in payload:
                self.kurtosis_threshold = float(payload["kurtosis_threshold"])
            logger.info(
                "配置已热更新: RMS=%.2f Peak=%.2f Kurtosis=%.2f",
                self.rms_threshold, self.peak_threshold, self.kurtosis_threshold,
            )

    def get(self):
        with self._lock:
            return self.rms_threshold, self.peak_threshold, self.kurtosis_threshold


# ---------------------------------------------------------------------------
# SQLite 持久化（WAL 模式，支持并发读写）
# ---------------------------------------------------------------------------
class AlertStore:
    def __init__(self, db_path: str = SQLITE_PATH):
        os.makedirs(os.path.dirname(db_path), exist_ok=True)
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA synchronous=NORMAL")
        self._init_schema()

    def _init_schema(self):
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS alerts (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp   TEXT    NOT NULL,
                sensor_id   TEXT    NOT NULL DEFAULT '',
                rms         REAL,
                peak        REAL,
                crest_factor REAL,
                kurtosis    REAL,
                dominant_freq REAL,
                envelope_peak REAL,
                alert_msg   TEXT    NOT NULL,
                command     TEXT,
                created_at  TEXT    NOT NULL DEFAULT (datetime('now'))
            );
            CREATE TABLE IF NOT EXISTS analysis_log (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp   TEXT    NOT NULL,
                sensor_id   TEXT    NOT NULL DEFAULT '',
                rms         REAL,
                peak        REAL,
                kurtosis    REAL,
                dominant_freq REAL,
                envelope_peak REAL,
                processing_ms REAL,
                alert_count INTEGER DEFAULT 0,
                created_at  TEXT    NOT NULL DEFAULT (datetime('now'))
            );
            CREATE INDEX IF NOT EXISTS idx_alerts_timestamp ON alerts(timestamp);
            CREATE INDEX IF NOT EXISTS idx_analysis_timestamp ON analysis_log(timestamp);
        """)
        self.conn.commit()

    def save_alert(self, report: dict, command: dict):
        td = report["time_domain"]
        self.conn.execute(
            "INSERT INTO alerts (timestamp, sensor_id, rms, peak, crest_factor, "
            "kurtosis, dominant_freq, envelope_peak, alert_msg, command) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                report["timestamp"], report["sensor_id"],
                td["rms"], td["peak"], td["crest_factor"], td["kurtosis"],
                report["fft_dominant_freq"], report["envelope_peak_freq"],
                "; ".join(report["alerts"]),
                json.dumps(command, ensure_ascii=False),
            ),
        )
        self.conn.commit()

    def save_analysis(self, report: dict):
        td = report["time_domain"]
        self.conn.execute(
            "INSERT INTO analysis_log (timestamp, sensor_id, rms, peak, kurtosis, "
            "dominant_freq, envelope_peak, processing_ms, alert_count) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                report["timestamp"], report["sensor_id"],
                td["rms"], td["peak"], td["kurtosis"],
                report["fft_dominant_freq"], report["envelope_peak_freq"],
                report["processing_ms"], len(report["alerts"]),
            ),
        )
        self.conn.commit()

    def prune_old(self, retention_days: int = ALERT_RETENTION_DAYS):
        self.conn.execute(
            f"DELETE FROM analysis_log WHERE created_at < datetime('now', '-{retention_days} days')"
        )
        self.conn.execute(
            f"DELETE FROM alerts WHERE created_at < datetime('now', '-{retention_days} days')"
        )
        self.conn.commit()

    def get_stats(self) -> dict:
        total = self.conn.execute("SELECT COUNT(*) FROM analysis_log").fetchone()[0]
        alerts = self.conn.execute("SELECT COUNT(*) FROM alerts").fetchone()[0]
        last = self.conn.execute(
            "SELECT timestamp, rms, peak, sensor_id FROM analysis_log ORDER BY id DESC LIMIT 1"
        ).fetchone()
        return {
            "total_analyses": total,
            "total_alerts": alerts,
            "last_analysis": {"timestamp": last[0], "rms": last[1], "peak": last[2], "sensor_id": last[3]} if last else None,
        }

    def get_trend(self, sensor_id: str = "", limit: int = 100) -> list:
        if sensor_id:
            rows = self.conn.execute(
                "SELECT timestamp, rms, peak, kurtosis, dominant_freq, envelope_peak, alert_count "
                "FROM analysis_log WHERE sensor_id=? ORDER BY id DESC LIMIT ?",
                (sensor_id, limit),
            ).fetchall()
        else:
            rows = self.conn.execute(
                "SELECT timestamp, rms, peak, kurtosis, dominant_freq, envelope_peak, alert_count "
                "FROM analysis_log ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [
            {"timestamp": r[0], "rms": r[1], "peak": r[2],
             "kurtosis": r[3], "dominant_freq": r[4], "envelope_peak": r[5], "alert_count": r[6]}
            for r in reversed(rows)
        ]

    def get_alerts(self, limit: int = 50, sensor_id: str = "") -> list:
        if sensor_id:
            rows = self.conn.execute(
                "SELECT timestamp, sensor_id, rms, peak, alert_msg, command "
                "FROM alerts WHERE sensor_id=? ORDER BY id DESC LIMIT ?",
                (sensor_id, limit),
            ).fetchall()
        else:
            rows = self.conn.execute(
                "SELECT timestamp, sensor_id, rms, peak, alert_msg, command "
                "FROM alerts ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [
            {"timestamp": r[0], "sensor_id": r[1], "rms": r[2],
             "peak": r[3], "alert_msg": r[4], "command": r[5]}
            for r in rows
        ]

    def close(self):
        self.conn.close()


# ---------------------------------------------------------------------------
# 仪表盘 HTML
# ---------------------------------------------------------------------------
_DASHBOARD_HTML: bytes | None = None


def _load_dashboard() -> bytes:
    global _DASHBOARD_HTML
    if _DASHBOARD_HTML is None:
        html_path = os.path.join(os.path.dirname(__file__), "dashboard.html")
        with open(html_path, "rb") as f:
            _DASHBOARD_HTML = f.read()
    return _DASHBOARD_HTML


# ---------------------------------------------------------------------------
# 模拟信号生成
# ---------------------------------------------------------------------------
def generate_demo_signal(duration_sec: float = 2.0,
                         sr: int = SAMPLE_RATE) -> tuple:
    n = int(duration_sec * sr)
    t = np.linspace(0, duration_sec, n, endpoint=False)

    sig = 0.5 * np.sin(2 * math.pi * 30 * t)
    sig += 0.3 * np.sin(2 * math.pi * 300 * t)
    sig += 0.15 * np.sin(2 * math.pi * 600 * t)
    sig += 0.05 * np.sin(2 * math.pi * 1500 * t)

    impulse_interval = int(0.1 * sr)
    for i in range(0, n, impulse_interval):
        end = min(i + 200, n)
        sig[i:end] += 2.0 * np.exp(-np.linspace(0, 1, end - i) * 10)

    sig += np.random.normal(0, 0.05, n)
    return sig.astype(np.float32).tobytes(), sig.astype(np.float64), t


# ---------------------------------------------------------------------------
# MQTT 客户端（核心运行模式）
# ---------------------------------------------------------------------------
class MqttEdgeClient:
    """MQTT 边缘客户端：订阅传感器 → 振动分析 → 告警下发 + 持久化 + 热更新。"""

    def __init__(self):
        self.analyzer = VibrationEdgeAnalyzer()
        self.store = AlertStore()
        self.runtime_cfg = RuntimeConfig()

        # 多传感器缓冲区: {sensor_id: [samples]}
        self.buffers: dict[str, list] = {}
        self._buf_lock = threading.Lock()

        # 线程安全计数器
        self._counter_lock = threading.Lock()
        self._analysis_count = 0
        self._alert_count = 0

    # ---- 计数器（线程安全）----
    @property
    def analysis_count(self):
        with self._counter_lock:
            return self._analysis_count

    @property
    def alert_count(self):
        with self._counter_lock:
            return self._alert_count

    @property
    def buffer_pending(self):
        with self._buf_lock:
            return sum(len(b) for b in self.buffers.values())

    def _inc_analysis(self):
        with self._counter_lock:
            self._analysis_count += 1

    def _inc_alert(self):
        with self._counter_lock:
            self._alert_count += 1

    # ---- MQTT 回调 ----
    def on_connect(self, client, userdata, flags, rc, props=None):
        if rc == 0:
            logger.info("MQTT 已连接 %s:%d (client_id=%s)", MQTT_BROKER, MQTT_PORT, MQTT_CLIENT_ID)
            client.subscribe(MQTT_TOPIC_SUBSCRIBE, qos=MQTT_QOS)
            client.subscribe(MQTT_TOPIC_CONFIG, qos=MQTT_QOS)
            logger.info("订阅: %s | %s (QoS=%d)", MQTT_TOPIC_SUBSCRIBE, MQTT_TOPIC_CONFIG, MQTT_QOS)
        else:
            logger.error("MQTT 连接失败, rc=%d", rc)

    def on_disconnect(self, client, userdata, rc, props=None):
        if rc != 0:
            logger.warning("MQTT 意外断开 (rc=%d)，自动重连中（退避 %d-%ds）",
                           rc, MQTT_RECONNECT_MIN_DELAY, MQTT_RECONNECT_MAX_DELAY)
        else:
            logger.info("MQTT 已正常断开")

    def on_message(self, client, userdata, msg):
        # 配置热更新通道
        if msg.topic == MQTT_TOPIC_CONFIG:
            try:
                payload = json.loads(msg.payload.decode())
                self.runtime_cfg.apply_json(payload)
            except (json.JSONDecodeError, ValueError):
                logger.debug("无效的配置报文，已忽略")
            return

        # 传感器数据通道
        try:
            payload = json.loads(msg.payload.decode())
        except json.JSONDecodeError:
            logger.debug("无法解析 MQTT 报文，已丢弃")
            return

        sensor_id = payload.get("sensor_id", "default")

        # 提取振动值
        vib = payload.get("vibration_de",
              payload.get("vibration_fe",
              payload.get("value",
              payload.get("data", 0.0))))
        values = list(vib) if isinstance(vib, list) else [float(vib)]

        # 写入缓冲区（带内存保护）
        with self._buf_lock:
            if MULTI_SENSOR:
                buf = self.buffers.setdefault(sensor_id, [])
            else:
                buf = self.buffers.setdefault("default", [])
                sensor_id = "default"

            buf.extend(values)
            # 超出上限时丢弃最旧数据
            while len(buf) > BUFFER_MAX_SIZE:
                overflow = len(buf) - BUFFER_MAX_SIZE
                del buf[:overflow]
                logger.warning("缓冲区溢出丢弃 %d 点 (sensor=%s)", overflow, sensor_id)

            # 窗口满了触发分析
            while len(buf) >= WINDOW_SIZE:
                frame_data = buf[:WINDOW_SIZE]
                del buf[:WINDOW_SIZE]

        frame = np.array(frame_data, dtype=np.float64)
        report = self.analyzer.analyze_frame(frame, sensor_id=sensor_id)
        self._inc_analysis()
        self.store.save_analysis(report)

        td = report["time_domain"]
        logger.info(
            "#%d [%s] RMS=%.3f 峰值=%.3f 峭度=%.2f 主频=%.1fHz 包络=%.1fHz 耗时=%.1fms",
            self.analysis_count, sensor_id, td["rms"], td["peak"], td["kurtosis"],
            report["fft_dominant_freq"], report["envelope_peak_freq"],
            report["processing_ms"],
        )

        # 告警判定（使用可热更新的阈值）
        rms_th, peak_th, kurt_th = self.runtime_cfg.get()
        alerts = []
        if td["rms"] > rms_th:
            alerts.append(f"RMS 超阈值: {td['rms']:.2f} > {rms_th}")
        if td["peak"] > peak_th:
            alerts.append(f"峰值超阈值: {td['peak']:.2f} > {peak_th}")
        if td["kurtosis"] > kurt_th:
            alerts.append(f"峭度过高: {td['kurtosis']:.2f} > {kurt_th} (疑似轴承冲击)")

        if alerts:
            self._inc_alert()
            for alert in alerts:
                logger.warning("[告警 #%d] %s", self.alert_count, alert)

            command = {
                "action": "SLOW_DOWN",
                "target_rpm": 1000,
                "reason": "; ".join(alerts),
                "rms_value": round(td["rms"], 4),
                "peak_value": round(td["peak"], 4),
                "kurtosis": round(td["kurtosis"], 4),
                "dominant_freq": report["fft_dominant_freq"],
                "envelope_peak": report["envelope_peak_freq"],
                "sensor_id": sensor_id,
                "timestamp": report["timestamp"],
            }
            client.publish(MQTT_TOPIC_PUBLISH, json.dumps(command), qos=MQTT_QOS)
            self.store.save_alert(report, command)
            logger.info("[下发指令] topic=%s payload=%s", MQTT_TOPIC_PUBLISH, json.dumps(command))

    def start(self):
        import paho.mqtt.client as mqtt

        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION1, MQTT_CLIENT_ID)
        client.on_connect = self.on_connect
        client.on_disconnect = self.on_disconnect
        client.on_message = self.on_message

        # 指数退避重连
        client.reconnect_delay_set(
            min_delay=MQTT_RECONNECT_MIN_DELAY,
            max_delay=MQTT_RECONNECT_MAX_DELAY,
        )

        if MQTT_TLS_ENABLED:
            logger.info("启用 MQTT TLS 加密")
            client.tls_set(
                ca_certs=MQTT_TLS_CA_CERT,
                certfile=MQTT_TLS_CLIENT_CERT,
                keyfile=MQTT_TLS_CLIENT_KEY,
            )
            if os.getenv("MQTT_TLS_INSECURE", "0") == "1":
                client.tls_insecure_set(True)
                logger.warning("TLS 证书验证已放宽（MQTT_TLS_INSECURE=1）")

        client.will_set(f"{MQTT_CLIENT_ID}/status", "offline", qos=1, retain=True)

        logger.info("正在连接 MQTT %s:%d ...", MQTT_BROKER, MQTT_PORT)
        client.connect(MQTT_BROKER, MQTT_PORT, MQTT_KEEPALIVE)
        client.publish(f"{MQTT_CLIENT_ID}/status", "online", qos=1, retain=True)

        # 定时清理
        def prune_loop():
            while True:
                time.sleep(3600)
                try:
                    self.store.prune_old()
                    logger.debug("SQLite 过期数据已清理")
                except Exception:
                    logger.exception("清理过期数据失败")

        threading.Thread(target=prune_loop, daemon=True, name="db-prune").start()

        try:
            client.loop_forever()
        except KeyboardInterrupt:
            logger.info("收到停止信号，正在退出...")
            client.publish(f"{MQTT_CLIENT_ID}/status", "offline", qos=1, retain=True)
            client.disconnect()
            self.store.close()


# ---------------------------------------------------------------------------
# Modbus TCP 轮询线程（可选，直接读取支持 Modbus 的振动传感器）
# ---------------------------------------------------------------------------
def _start_modbus_poller(client: MqttEdgeClient):
    """启动 Modbus 轮询线程，将读取值注入 MQTT 客户端缓冲区。"""
    import pymodbus.client as modbus_client

    logger.info("Modbus TCP 已启用: %s:%d (unit=%d, registers %d-%d, interval=%.1fs)",
                 MODBUS_HOST, MODBUS_PORT, MODBUS_UNIT_ID,
                 MODBUS_REGISTER_START, MODBUS_REGISTER_START + MODBUS_REGISTER_COUNT - 1,
                 MODBUS_POLL_INTERVAL)

    def poll():
        modbus = modbus_client.ModbusTcpClient(MODBUS_HOST, port=MODBUS_PORT)
        while True:
            try:
                if not modbus.connected:
                    modbus.connect()
                rr = modbus.read_holding_registers(
                    MODBUS_REGISTER_START, MODBUS_REGISTER_COUNT, slave=MODBUS_UNIT_ID
                )
                if not rr.isError():
                    values = [float(r) for r in rr.registers]
                    # 模拟 MQTT 消息格式注入
                    fake_payload = {
                        "sensor_id": f"modbus_{MODBUS_HOST}:{MODBUS_PORT}",
                        "vibration_de": values,
                    }
                    client.on_message(
                        None, None,
                        type("Msg", (), {"topic": MQTT_TOPIC_SUBSCRIBE, "payload": json.dumps(fake_payload).encode()})(),
                    )
                else:
                    logger.debug("Modbus 读取错误")
            except Exception:
                logger.debug("Modbus 连接异常，下次重试", exc_info=True)
            time.sleep(MODBUS_POLL_INTERVAL)

    threading.Thread(target=poll, daemon=True, name="modbus-poller").start()


# ---------------------------------------------------------------------------
# HTTP 分析服务（调试/开发用）
# ---------------------------------------------------------------------------
class VibrationHandler(BaseHTTPRequestHandler):
    analyzer = VibrationEdgeAnalyzer()

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length)
        content_type = self.headers.get("Content-Type", "")

        if "json" in content_type:
            try:
                payload = json.loads(body)
                raw_data = payload.get("data", payload.get("signal", []))
                signal = np.array(raw_data, dtype=np.float64)
                sensor_id = payload.get("sensor_id", "http_json")
            except (json.JSONDecodeError, ValueError):
                self._error(400, "Invalid JSON")
                return
        else:
            signal = np.frombuffer(body, dtype=np.float32).astype(np.float64)
            sensor_id = "http_raw"

        report = self.analyzer.analyze_frame(signal, sensor_id=sensor_id)
        resp = json.dumps(report, ensure_ascii=False).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", len(resp))
        self.end_headers()
        self.wfile.write(resp)

    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"vibration-edge OK\n")

    def _error(self, code, msg):
        self.send_response(code)
        self.end_headers()
        self.wfile.write(msg.encode())

    def log_message(self, fmt, *args):
        pass


# ---------------------------------------------------------------------------
# 健康检查 / 指标 / 趋势 API
# ---------------------------------------------------------------------------
class MetricsHandler(BaseHTTPRequestHandler):
    client: MqttEdgeClient | None = None

    def do_GET(self):
        if self.path == "/health":
            self._json(200, {"status": "ok", "uptime_seconds": round(time.time() - self.server.start_time, 1)})

        elif self.path == "/dashboard":
            html = _load_dashboard()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", len(html))
            self.end_headers()
            self.wfile.write(html)

        elif self.path == "/metrics":
            if self.client:
                stats = self.client.store.get_stats()
                rms_th, peak_th, kurt_th = self.client.runtime_cfg.get()
                self._json(200, {
                    "analyses_total": self.client.analysis_count,
                    "alerts_total": self.client.alert_count,
                    "buffer_pending": self.client.buffer_pending,
                    "thresholds": {"rms": rms_th, "peak": peak_th, "kurtosis": kurt_th},
                    "db_analyses": stats["total_analyses"],
                    "db_alerts": stats["total_alerts"],
                    "last_analysis": stats["last_analysis"],
                })
            else:
                self._json(200, {"analyses_total": 0, "alerts_total": 0})

        elif self.path.startswith("/trend"):
            from urllib.parse import urlparse, parse_qs
            qs = parse_qs(urlparse(self.path).query)
            sensor = qs.get("sensor", [""])[0]
            limit = min(int(qs.get("limit", ["100"])[0]), 1000)
            if self.client:
                data = self.client.store.get_trend(sensor_id=sensor, limit=limit)
                self._json(200, {"sensor": sensor or "all", "count": len(data), "data": data})
            else:
                self._json(503, {"error": "not ready"})

        elif self.path.startswith("/alerts"):
            from urllib.parse import urlparse, parse_qs
            qs = parse_qs(urlparse(self.path).query)
            sensor = qs.get("sensor", [""])[0]
            limit = min(int(qs.get("limit", ["50"])[0]), 500)
            if self.client:
                data = self.client.store.get_alerts(limit=limit, sensor_id=sensor)
                self._json(200, {"sensor": sensor or "all", "count": len(data), "alerts": data})
            else:
                self._json(503, {"error": "not ready"})

        elif self.path == "/thresholds":
            if self.client:
                rms_th, peak_th, kurt_th = self.client.runtime_cfg.get()
                self._json(200, {
                    "rms_threshold": rms_th,
                    "peak_threshold": peak_th,
                    "kurtosis_threshold": kurt_th,
                })
            else:
                self._json(503, {"error": "not ready"})

        else:
            self._json(404, {"error": "not found"})

    def do_POST(self):
        if self.path == "/thresholds":
            if not self.client:
                self._json(503, {"error": "not ready"})
                return
            length = int(self.headers.get("Content-Length", 0))
            if length == 0:
                self._json(400, {"error": "empty body"})
                return
            try:
                body = self.rfile.read(length)
                payload = json.loads(body)
                self.client.runtime_cfg.apply_json(payload)
                rms_th, peak_th, kurt_th = self.client.runtime_cfg.get()
                logger.info("阈值已通过 HTTP API 更新: RMS=%.2f Peak=%.2f Kurtosis=%.2f", rms_th, peak_th, kurt_th)
                self._json(200, {
                    "rms_threshold": rms_th,
                    "peak_threshold": peak_th,
                    "kurtosis_threshold": kurt_th,
                })
            except (json.JSONDecodeError, ValueError) as e:
                self._json(400, {"error": str(e)})
        else:
            self._json(404, {"error": "not found"})

    def _json(self, code, data):
        body = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", len(body))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        pass


def _start_metrics_server(mqtt_client: MqttEdgeClient | None = None):
    MetricsHandler.client = mqtt_client
    server = HTTPServer((METRICS_HOST, METRICS_PORT), MetricsHandler)
    server.start_time = time.time()
    logger.info("端点: http://%s:%d/dashboard | /health | /metrics | /trend | /alerts | /thresholds", METRICS_HOST, METRICS_PORT)
    threading.Thread(target=server.serve_forever, daemon=True, name="metrics-server").start()
    return server


# ---------------------------------------------------------------------------
# 入口
# ---------------------------------------------------------------------------
def main():
    parser = argparse.ArgumentParser(description="Vibration Edge Analyzer — M590D Edge Controller")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--mqtt", action="store_true", help="MQTT 模式（默认，生产环境）")
    group.add_argument("--input", help="输入 CSV/NPY 文件路径")
    group.add_argument("--demo", action="store_true", help="演示模式")
    group.add_argument("--listen", help="HTTP 分析服务：host:port")
    args = parser.parse_args()

    if args.input:
        analyzer = VibrationEdgeAnalyzer()
        report = analyzer.analyze_file(args.input)
        analyzer.print_report(report)

    elif args.demo:
        _, raw_signal, _ = generate_demo_signal()
        analyzer = VibrationEdgeAnalyzer()
        logger.info("生成 %d 点模拟振动信号 (%.1fs)", len(raw_signal), len(raw_signal) / SAMPLE_RATE)
        report = analyzer.analyze_frame(raw_signal, sensor_id="demo_sensor_01")
        analyzer.print_report(report)

    elif args.listen:
        try:
            host, port = args.listen.rsplit(":", 1)
            port = int(port)
        except ValueError:
            logger.error("格式错误: %s，应使用 host:port", args.listen)
            sys.exit(1)
        server = HTTPServer((host, port), VibrationHandler)
        logger.info("HTTP 分析服务: %s:%d", host, port)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            logger.info("HTTP 服务已停止")
            server.shutdown()

    else:
        logger.info("振动边缘分析器 v1.2 启动 — MQTT 模式")
        logger.info("Broker: %s:%d | 订阅: %s | 配置: %s",
                     MQTT_BROKER, MQTT_PORT, MQTT_TOPIC_SUBSCRIBE, MQTT_TOPIC_CONFIG)
        logger.info("窗口: %d 点 | 缓冲区上限: %d | 多传感器: %s | TLS: %s | Modbus: %s",
                     WINDOW_SIZE, BUFFER_MAX_SIZE,
                     "启用" if MULTI_SENSOR else "关闭",
                     "启用" if MQTT_TLS_ENABLED else "关闭",
                     "启用" if MODBUS_ENABLED else "关闭")

        mqtt_client = MqttEdgeClient()
        _start_metrics_server(mqtt_client)

        if MODBUS_ENABLED:
            _start_modbus_poller(mqtt_client)

        mqtt_client.start()


if __name__ == "__main__":
    main()
