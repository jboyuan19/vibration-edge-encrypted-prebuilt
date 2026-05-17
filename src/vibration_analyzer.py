"""
振动分析聚合模块：时域 + 频域 + 包络分析 → 统一诊断报告
"""
import json
import time
import numpy as np

from config import (
    SAMPLE_RATE, FEATURE_WINDOW_SEC,
    ALERT_RMS_THRESHOLD, ALERT_PEAK_THRESHOLD, ALERT_KURTOSIS_THRESHOLD,
)
from fft_analyzer import FFTAnalyzer
from feature_extractor import (
    extract_time_domain,
    extract_frequency_domain,
    extract_envelope_spectrum,
)


class VibrationEdgeAnalyzer:
    """边缘端振动分析器，单帧 / 流式均可使用。"""

    def __init__(self, sample_rate: int = SAMPLE_RATE):
        self.sample_rate = sample_rate
        self.fft = FFTAnalyzer(sr=sample_rate)

    def analyze_frame(self, signal: np.ndarray, sensor_id: str = "") -> dict:
        """针对单帧信号执行全部分析并返回诊断报告。"""
        t_start = time.time()
        signal = np.asarray(signal, dtype=np.float64)

        td = extract_time_domain(signal)
        fd = extract_frequency_domain(signal, sr=self.sample_rate)
        fft_result = self.fft.analyze(signal)

        # 包络谱
        env_freqs, env_psd = extract_envelope_spectrum(signal, sr=self.sample_rate)
        env_peak_idx = np.argmax(env_psd)
        env_peak_freq = float(env_freqs[env_peak_idx])

        # 告警判断
        alerts = []
        if td["rms"] > ALERT_RMS_THRESHOLD:
            alerts.append(f"RMS 超阈值: {td['rms']:.2f} > {ALERT_RMS_THRESHOLD}")
        if td["peak"] > ALERT_PEAK_THRESHOLD:
            alerts.append(f"峰值超阈值: {td['peak']:.2f} > {ALERT_PEAK_THRESHOLD}")
        if td["kurtosis"] > ALERT_KURTOSIS_THRESHOLD:
            alerts.append(f"峭度过高: {td['kurtosis']:.2f} > {ALERT_KURTOSIS_THRESHOLD} (疑似轴承冲击)")

        elapsed_ms = (time.time() - t_start) * 1000

        return {
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "sensor_id": sensor_id,
            "sample_rate": self.sample_rate,
            "signal_length": len(signal),
            "time_domain": td,
            # Welch 功率谱特征
            "psd": fd,
            # FFT 频域特征
            "fft_dominant_freq": fft_result["dominant_freq"],
            "fft_spectral_centroid": fft_result["spectral_centroid"],
            "fft_spectral_bandwidth": fft_result["spectral_bandwidth"],
            "fft_spectral_rolloff": fft_result["spectral_rolloff"],
            # 包络谱
            "envelope_peak_freq": env_peak_freq,
            "alerts": alerts,
            "processing_ms": round(elapsed_ms, 2),
        }

    def analyze_file(self, path: str) -> dict:
        """从 CSV 或 npy 文件加载数据并分析。"""
        if path.endswith(".npy"):
            data = np.load(path)
        else:
            try:
                data = np.loadtxt(path, delimiter=",")
            except ValueError:
                data = np.loadtxt(path, delimiter=",", skiprows=1)
        if data.ndim > 1:
            data = data[:, 0]
        return self.analyze_frame(data, sensor_id=path)

    def print_report(self, report: dict):
        """打印格式化的分析报告。"""
        print(json.dumps(report, indent=2, ensure_ascii=False))
        if report.get("alerts"):
            print(f"\n[!!] 告警 ({len(report['alerts'])}):")
            for a in report["alerts"]:
                print(f"   - {a}")
