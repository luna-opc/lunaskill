#!/usr/bin/env bash
# 一键安装 lunaskill 全部 15 个 Skill 到本机常见 Agent 宿主目录，并初始化 ~/.luna/
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKILLS_SRC="${ROOT_DIR}/skills"
DRY_RUN="${1:-}"

TARGETS=(
  "${HOME}/.agents/skills"
  "${HOME}/.claude/skills"
  "${HOME}/.workbuddy/skills"
)

if [ "${DRY_RUN}" = "--dry-run" ]; then
  echo "[dry-run] 源目录: ${SKILLS_SRC}"
  for s in "${SKILLS_SRC}"/*; do
    [ -d "${s}" ] && echo "  - $(basename "${s}")"
  done
  echo "[dry-run] 目标目录: ${TARGETS[*]}"
  exit 0
fi

bash "${ROOT_DIR}/scripts/luna-init.sh"

for target in "${TARGETS[@]}"; do
  mkdir -p "${target}"
  for skill_dir in "${SKILLS_SRC}"/*; do
    [ -d "${skill_dir}" ] || continue
    name="$(basename "${skill_dir}")"
    dst="${target}/${name}"
    if [ -d "${dst}" ] && [ ! -L "${dst}" ]; then
      bak="${target}/_backups/${name}.bak.$(date +%Y%m%d%H%M%S)"
      mkdir -p "${target}/_backups"
      mv "${dst}" "${bak}"
      echo "⚠️  检测到已有同名实体目录，已自动备份至 ${bak}"
    fi
    ln -sfn "${skill_dir}" "${dst}"
  done
  echo "✅ 已桥接全部 lunaskill 到 ${target}"
done

echo ""
echo "🎉 lunaskill 安装完成！已初始化本地业务档案：${HOME}/.luna/profile.md"
echo "👉 回到你的 AI 工具里输入：/luna 新手入门"
