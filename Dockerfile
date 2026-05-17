FROM python:3.12-slim-bookworm

LABEL project="vibration-edge-encrypted_prebuilt_202603"
LABEL vendor="edge-analytics"
LABEL version="1.2.0"

WORKDIR /app

# 运行时目录 — chmod 777 兼容 M590D IOTWebHub 动态非 root UID
RUN mkdir -p /app/logs /app/data /app/config \
    && chmod 777 /app/logs /app/data /app/config

# 系统依赖
RUN apt-get update -qq \
    && apt-get install -y -qq --no-install-recommends \
        libopenblas0 \
        ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Python 依赖
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 源码
COPY src/ ./src/

# 确保任何 UID 都能读取所有文件
RUN chmod -R a+rX /app

# 9001: 健康检查 + 指标 | 9000: HTTP 分析服务（调试用）
EXPOSE 9000 9001

ENTRYPOINT ["python", "/app/src/entrypoint.py"]
