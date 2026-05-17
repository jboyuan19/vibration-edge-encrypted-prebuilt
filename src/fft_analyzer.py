"""
FFT 频谱分析模块：窗函数、频谱计算、频域特征提取
"""
import numpy as np
from numpy.fft import rfft, rfftfreq
from scipy.signal import get_window

from config import SAMPLE_RATE, FFT_SIZE, OVERLAP, WINDOW


def compute_fft(signal: np.ndarray,
                sr: int = SAMPLE_RATE,
                n_fft: int = FFT_SIZE,
                window: str = WINDOW,
                win: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray]:
    """对单帧信号计算加窗 FFT，返回 (freqs, magnitude_spectrum)。
    若提供 win 则复用预计算的窗函数，避免重复调用 get_window()。"""
    if len(signal) < n_fft:
        signal = np.pad(signal, (0, n_fft - len(signal)))
    if win is None:
        win = get_window(window, n_fft)
    spectrum = rfft(signal[:n_fft] * win)
    mag = np.abs(spectrum) / n_fft
    mag[1:-1] *= 2
    freqs = rfftfreq(n_fft, 1 / sr)
    return freqs, mag


def stft_spectrogram(signal: np.ndarray,
                     sr: int = SAMPLE_RATE,
                     n_fft: int = FFT_SIZE,
                     overlap: float = OVERLAP,
                     window: str = WINDOW) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """短时傅里叶变换：返回 (times, freqs, spectrogram_2d)。"""
    hop = int(n_fft * (1 - overlap))
    if len(signal) < n_fft:
        signal = np.pad(signal, (0, n_fft - len(signal)))
    num_frames = (len(signal) - n_fft) // hop + 1
    win = get_window(window, n_fft)
    n_freq_bins = n_fft // 2 + 1
    spec = np.zeros((num_frames, n_freq_bins), dtype=np.float64)

    for i in range(num_frames):
        start = i * hop
        frame = signal[start:start + n_fft] * win
        mag = np.abs(rfft(frame)) / n_fft
        mag[1:-1] *= 2
        spec[i, :] = mag

    times = np.arange(num_frames) * hop / sr
    freqs = rfftfreq(n_fft, 1 / sr)
    return times, freqs, spec


class FFTAnalyzer:
    """封装 FFT 分析流程，支持实时流式传入帧。"""

    def __init__(self, sr: int = SAMPLE_RATE, n_fft: int = FFT_SIZE,
                 overlap: float = OVERLAP, window: str = WINDOW):
        self.sr = sr
        self.n_fft = n_fft
        self.hop = int(n_fft * (1 - overlap))
        self.window = window
        self.win = get_window(window, n_fft)

    def analyze(self, signal: np.ndarray) -> dict:
        """对输入信号计算频谱并返回频域特征。"""
        freqs, mag = compute_fft(signal, self.sr, self.n_fft, self.window, win=self.win)
        spec_centroid = _spectral_centroid(freqs, mag)
        spec_bandwidth = _spectral_bandwidth(freqs, mag, spec_centroid)
        spec_rolloff = _spectral_rolloff(freqs, mag)
        dominant_freq = freqs[np.argmax(mag)]
        return {
            "freqs": freqs,
            "spectrum": mag,
            "spectral_centroid": spec_centroid,
            "spectral_bandwidth": spec_bandwidth,
            "spectral_rolloff": spec_rolloff,
            "dominant_freq": dominant_freq,
        }


def _spectral_centroid(freqs: np.ndarray, mag: np.ndarray) -> float:
    total = np.sum(mag)
    if total == 0:
        return 0.0
    return float(np.sum(freqs * mag) / total)


def _spectral_bandwidth(freqs: np.ndarray, mag: np.ndarray, centroid: float) -> float:
    total = np.sum(mag)
    if total == 0:
        return 0.0
    return float(np.sqrt(np.sum(((freqs - centroid) ** 2) * mag) / total))


def _spectral_rolloff(freqs: np.ndarray, mag: np.ndarray, roll_percent: float = 0.85) -> float:
    cumsum = np.cumsum(mag)
    total = cumsum[-1]
    if total == 0:
        return 0.0
    idx = np.searchsorted(cumsum, roll_percent * total)
    return float(freqs[min(idx, len(freqs) - 1)])
