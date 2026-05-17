#!/usr/bin/env bash
# ------------------------------------------------------------------
# 边缘端启动脚本：解密镜像 → 加载 → 运行容器
# 用法: ./run.sh [--port 9000] [--decrypt-pass <密码>]
#       若未指定 --decrypt-pass，从环境变量 VEDGE_PASSPHRASE 读取
# ------------------------------------------------------------------
set -euo pipefail

DIST_DIR="./dist"
ENC_FILE="${DIST_DIR}/vibration-edge-encrypted_prebuilt_202603_latest.tar.gpg"
IMAGE_NAME="vibration-edge-encrypted_prebuilt_202603:latest"
CONTAINER_NAME="vibration-edge"
HOST_PORT="9000"
DECRYPT_PASS="${VEDGE_PASSPHRASE:-}"

usage() {
    cat <<EOF
用法: $0 [选项]

选项:
  --port PORT           宿主机端口 (默认 9000)
  --decrypt-pass PASS   解密密码（优先于 VEDGE_PASSPHRASE 环境变量）
  --dry-run             仅解密、加载，不运行容器

EOF
    exit 0
}

# 解析参数
DRY_RUN=false
while [[ $# -gt 0 ]]; do
    case "$1" in
        --port) HOST_PORT="$2"; shift 2 ;;
        --decrypt-pass) DECRYPT_PASS="$2"; shift 2 ;;
        --dry-run) DRY_RUN=true; shift ;;
        -h|--help) usage ;;
        *) echo "未知参数: $1"; usage ;;
    esac
done

if [ ! -f "${ENC_FILE}" ]; then
    echo "[!] 未找到加密镜像: ${ENC_FILE}"
    echo "    请将 .tar.gpg 文件放入 ${DIST_DIR}/ 目录"
    exit 1
fi

echo ">>> 解密镜像..."
if [ -n "${DECRYPT_PASS}" ]; then
    # 非交互解密
    DECRYPTED_TAR="${DIST_DIR}/vibration-edge_decrypted_$(date -u +%Y%m%d_%H%M%S).tar"
    gpg --batch --passphrase "${DECRYPT_PASS}" --yes \
        --decrypt --output "${DECRYPTED_TAR}" "${ENC_FILE}"
else
    DECRYPTED_TAR="${DIST_DIR}/vibration-edge_decrypted.tar"
    gpg --decrypt --output "${DECRYPTED_TAR}" "${ENC_FILE}"
fi

echo ">>> 加载镜像到 Docker..."
docker load -i "${DECRYPTED_TAR}"
rm -f "${DECRYPTED_TAR}"

echo ">>> 镜像已就绪: ${IMAGE_NAME}"

if ${DRY_RUN}; then
    echo ">>> --dry-run 模式，不启动容器。"
    exit 0
fi

# 停止旧容器
docker stop "${CONTAINER_NAME}" 2>/dev/null || true
docker rm "${CONTAINER_NAME}" 2>/dev/null || true

echo ">>> 启动容器 (MQTT 模式)..."
docker run -d \
    --name "${CONTAINER_NAME}" \
    --restart unless-stopped \
    -e MQTT_BROKER="${MQTT_BROKER:-127.0.0.1}" \
    -e MQTT_PORT="${MQTT_PORT:-1883}" \
    -e MQTT_TOPIC_SUBSCRIBE="${MQTT_TOPIC_SUBSCRIBE:-eae/sensor/vibration}" \
    -e MQTT_TOPIC_PUBLISH="${MQTT_TOPIC_PUBLISH:-eae/control/command}" \
    -v /etc/localtime:/etc/localtime:ro \
    "${IMAGE_NAME}" \
    --mqtt

echo ">>> 容器已启动: ${CONTAINER_NAME}"
echo ">>> MQTT Broker: ${MQTT_BROKER:-127.0.0.1}:${MQTT_PORT:-1883}"
echo ">>> 订阅主题: ${MQTT_TOPIC_SUBSCRIBE:-eae/sensor/vibration}"
echo ">>> 发布主题: ${MQTT_TOPIC_PUBLISH:-eae/control/command}"
