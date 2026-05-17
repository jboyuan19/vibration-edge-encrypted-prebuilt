"""
时域 / 频域特征提取，用于机械状态监测与故障诊断
"""
import numpy as np
from scipy import stats
from scipy.integrate import trapezoid
from scipy.signal import welch

from config import SAMPLE_RATE, FFT_SIZE


def extract_time_domain(signal: np.ndarray) -> dict:
    """计算时域统计特征。"""
    if len(signal) == 0:
        return {}
    rms = float(np.sqrt(np.mean(np.square(signal))))
    peak = float(np.max(np.abs(signal)))
    crest_factor = peak / rms if rms > 0 else 0.0
    return {
        "rms": rms,
        "peak": peak,
        "crest_factor": crest_factor,
        "mean": float(np.mean(signal)),
        "std": float(np.std(signal)),
        "skewness": float(stats.skew(signal)),
        "kurtosis": float(stats.kurtosis(signal)),
        "peak_to_peak": float(np.ptp(signal)),
        "zero_crossing_rate": _zero_crossing_rate(signal),
    }


def extract_frequency_domain(signal: np.ndarray,
                              sr: int = SAMPLE_RATE,
                              nperseg: int = FFT_SIZE) -> dict:
    """通过 Welch 功率谱估计提取频域特征。"""
    if len(signal) < nperseg:
        nperseg = max(len(signal) // 2, 64)
    freqs, psd = welch(signal, sr, nperseg=nperseg, scaling="density")
    total_power = float(trapezoid(psd, freqs))

    # 分频带能量
    bands = {
        "band_low": (10, 100),
        "band_mid": (100, 1000),
        "band_high": (1000, sr / 2),
    }
    band_energy = {}
    for name, (lo, hi) in bands.items():
        mask = (freqs >= lo) & (freqs < hi)
        band_energy[name] = float(trapezoid(psd[mask], freqs[mask])) if np.any(mask) else 0.0

    # 频谱形状
    spec_centroid = float(np.sum(freqs * psd) / np.sum(psd)) if np.sum(psd) > 0 else 0.0
    peak_freq = float(freqs[np.argmax(psd)])

    # 1x 谐波检测：假设基频在 10–200 Hz 范围
    lo_mask = (freqs >= 10) & (freqs <= 200)
    base_idx = np.argmax(psd[lo_mask]) if np.any(lo_mask) else 0
    base_freqs = freqs[lo_mask]
    base_freq = float(base_freqs[base_idx]) if np.any(lo_mask) else 0.0
    harmonics = {}
    for n in range(1, 6):
        target = n * base_freq
        idx = np.argmin(np.abs(freqs - target))
        harmonics[f"harmonic_{n}x"] = float(psd[idx]) if idx < len(psd) else 0.0

    return {
        "total_power": total_power,
        "peak_freq": peak_freq,
        "spectral_centroid": spec_centroid,
        "band_energy": band_energy,
        "harmonics": harmonics,
    }


def extract_envelope_spectrum(signal: np.ndarray,
                               sr: int = SAMPLE_RATE) -> np.ndarray:
    """Hilbert 包络谱分析，适用于轴承/齿轮故障特征频率检测。"""
    from scipy.signal import hilbert
    analytic = hilbert(signal)
    envelope = np.abs(analytic)
    freqs, psd = welch(envelope, sr, nperseg=min(FFT_SIZE, len(signal)))
    return freqs, psd


def _zero_crossing_rate(signal: np.ndarray) -> float:
    if len(signal) < 2:
        return 0.0
    return float(np.sum(np.abs(np.diff(np.sign(signal)))) / (2 * len(signal)))
