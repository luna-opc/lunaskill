#!/usr/bin/env bash
# 初始化用户本地 ~/.luna/ 业务档案与存档目录（不覆盖已有文件）
set -euo pipefail

LUNA_DIR="${HOME}/.luna"
mkdir -p "${LUNA_DIR}/archives" "${LUNA_DIR}/decisions"

if [ ! -f "${LUNA_DIR}/profile.md" ]; then
  cat > "${LUNA_DIR}/profile.md" <<'EOF'
# 我的业务与人设档案（lunaskill 本地记忆）

> 此文件仅存在你自己的电脑上，用于让所有 lunaskill 记住你的背景，不必每次重讲。

## 1. 基本盘
- 身份/行业：
- 当前阶段：（还没开始 / 发过内容没变现 / 已有 1-10 个付费客户 / 已有稳定收入）
- 目前卖什么 & 客单价：
- 主要获客渠道：

## 2. 写作声纹（4 条可用「是/否」检验的习惯）
- 习惯 1：
- 习惯 2：
- 习惯 3：
- 习惯 4：

## 3. 已否决的方向（防止 AI 反复推荐）
- （暂无）

## 4. 最近动向与待验证假设
- （暂无）
EOF
fi
