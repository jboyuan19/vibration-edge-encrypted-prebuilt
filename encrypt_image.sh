#!/usr/bin/env bash
# ------------------------------------------------------------------
# Docker 镜像导出 + GPG 加密脚本
# 用法: ./encrypt_image.sh [recipient]
#   不传 recipient 则使用对称加密（密码短语）
# ------------------------------------------------------------------
set -euo pipefail

IMAGE_NAME="${IMAGE_NAME:-vibration-edge-encrypted_prebuilt_202603}"
IMAGE_TAG="${IMAGE_TAG:-latest}"
OUTPUT_DIR="${OUTPUT_DIR:-./dist}"
RECIPIENT="${1:-}"

TIMESTAMP=$(date -u +%Y%m%d_%H%M%S)
TAR_FILE="${OUTPUT_DIR}/${IMAGE_NAME}_${IMAGE_TAG}.tar"
ENC_FILE="${TAR_FILE}.gpg"

mkdir -p "${OUTPUT_DIR}"

echo ">>> 导出镜像: ${IMAGE_NAME}:${IMAGE_TAG}"
docker save -o "${TAR_FILE}" "${IMAGE_NAME}:${IMAGE_TAG}"

echo ">>> 加密镜像..."
if [ -n "${RECIPIENT}" ]; then
    # 非对称加密 — 需要 GPG 公钥
    gpg --trust-model always --yes --output "${ENC_FILE}" \
        --encrypt --recipient "${RECIPIENT}" "${TAR_FILE}"
    echo ">>> 已加密（RSA/ECC 公钥）-> ${ENC_FILE}"
else
    # 对称加密 — 交互式输入密码
    echo "请输入加密密码:"
    gpg --symmetric --cipher-algo AES256 --yes --output "${ENC_FILE}" "${TAR_FILE}"
    echo ">>> 已加密（AES-256 对称）-> ${ENC_FILE}"
fi

# 构建清单
SHA256=$(sha256sum "${ENC_FILE}" | awk '{print $1}')
SIZE=$(du -h "${ENC_FILE}" | cut -f1)

cat > "${OUTPUT_DIR}/manifest.json" <<MANIFEST
{
  "project": "${IMAGE_NAME}",
  "tag": "${IMAGE_TAG}",
  "timestamp": "${TIMESTAMP}",
  "file": "${ENC_FILE}",
  "sha256": "${SHA256}",
  "size": "${SIZE}",
  "encryption": "$([ -n "${RECIPIENT}" ] && echo 'asymmetric' || echo 'symmetric-aes256')"
}
MANIFEST

echo ">>> 清单: ${OUTPUT_DIR}/manifest.json"
echo ">>> 完成。边缘端使用 run.sh 解密加载此镜像。"
