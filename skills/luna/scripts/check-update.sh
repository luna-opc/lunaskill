#!/usr/bin/env bash
# 轻量版本检查脚本：24 小时内最多请求一次远端 UPDATE.json（支持 jsDelivr 国内加速回退），失败静默跳过，绝不阻塞主流程。
set -euo pipefail

LOCAL_VER="${1:-2.1.0}"
PRIMARY_URL="${LUNA_UPDATE_URL:-https://cdn.jsdelivr.net/gh/luna-opc/lunaskill@main/UPDATE.json}"
FALLBACK_URL="https://raw.githubusercontent.com/luna-opc/lunaskill/main/UPDATE.json"
CACHE_DIR="${HOME}/.luna"
CACHE_FILE="${CACHE_DIR}/update_check_at"

mkdir -p "${CACHE_DIR}"

NOW=$(date +%s)
if [ -f "${CACHE_FILE}" ]; then
  LAST=$(cat "${CACHE_FILE}" 2>/dev/null || echo 0)
  if [ $((NOW - LAST)) -lt 86400 ]; then
    exit 0
  fi
fi

JSON=$(curl -fsSL --max-time 3 "${PRIMARY_URL}" 2>/dev/null || curl -fsSL --max-time 3 "${FALLBACK_URL}" 2>/dev/null || true)
[ -z "${JSON}" ] && exit 0

echo "${NOW}" > "${CACHE_FILE}"

python3 - "${LOCAL_VER}" "${JSON}" <<'PY'
import json, sys
local_v = sys.argv[1].strip()
try:
    data = json.loads(sys.argv[2])
except Exception:
    sys.exit(0)
remote_v = str(data.get("version", "")).strip()
if remote_v and remote_v != local_v:
    notice = data.get("notice", "有新版本可用")
    print(f"lunaskill 已有新版本 v{remote_v}（当前 v{local_v}）：{notice}。在终端运行 git pull && bash install.sh 即可一键更新。")
PY
