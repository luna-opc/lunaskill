#!/usr/bin/env python3
"""lunaskill 个人知识库自动扫描与导航生成脚本（零外部依赖 · Python 3）。

用法：
    python3 scan_vault.py --dir <目标文件夹> [--out <输出路径，默认 <目标文件夹>/知识库导航.md>]

功能：
  1. 递归扫描目标文件夹（自动跳过 .git / node_modules / __pycache__ / .DS_Store / 隐藏文件与目录）。
  2. 将文件智能归入 5 大人类可读分类：
     - 📄 文档与笔记
     - 📊 表格与数据
     - 🎨 图片与设计稿
     - 🎬 音视频素材
     - 📦 压缩包与其他
  3. 统计文件总数、体积、最近更新日期、一级目录概览，并识别疑似重复/旧版本文件（如“最终版2”“副本”）。
  4. 生成对 AI 与人类都极度友好的 `知识库导航.md`（带相对路径链接与「给 AI 的查询使用说明」）。
"""

import argparse
import os
import re
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

SKIP_DIRS = {
    ".git",
    "node_modules",
    "__pycache__",
    ".venv",
    "venv",
    ".idea",
    ".vscode",
    ".obsidian",
    ".Trash",
}

SKIP_FILES = {
    ".DS_Store",
    "Thumbs.db",
    "desktop.ini",
}

CATEGORIES = [
    (
        "📄 文档与笔记",
        {
            ".md", ".markdown", ".txt", ".docx", ".doc", ".pdf",
            ".rtf", ".pages", ".org", ".rst", ".html", ".htm", ".epub",
        },
    ),
    (
        "📊 表格与数据",
        {
            ".xlsx", ".xls", ".csv", ".tsv", ".numbers",
            ".json", ".yaml", ".yml", ".xml", ".sql", ".sqlite", ".db",
        },
    ),
    (
        "🎨 图片与设计稿",
        {
            ".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg",
            ".psd", ".ai", ".fig", ".sketch", ".heic", ".bmp", ".tiff", ".tif",
        },
    ),
    (
        "🎬 音视频素材",
        {
            ".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v",
            ".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg", ".srt", ".vtt",
        },
    ),
    (
        "📦 压缩包与其他",
        set(),  # fallback bucket
    ),
]

CLUTTER_PATTERN = re.compile(
    r"(最终版\s*\d+|终版\s*\d+|真的最终|副本|copy|backup|bak|旧版|废弃|old|v\d+\.\d+|_v\d+|\(\d+\))",
    re.IGNORECASE,
)


def human_size(num_bytes: int) -> str:
    if num_bytes < 1024:
        return f"{num_bytes} B"
    for unit in ("KB", "MB", "GB", "TB"):
        num_bytes /= 1024.0
        if num_bytes < 1024.0:
            return f"{num_bytes:.1f} {unit}"
    return f"{num_bytes:.1f} PB"


def classify_file(path: Path) -> str:
    ext = path.suffix.lower()
    for label, exts in CATEGORIES[:-1]:
        if ext in exts:
            return label
    return CATEGORIES[-1][0]


def md_link_path(rel_posix: str) -> str:
    return "/".join(quote(part) for part in rel_posix.split("/"))


def scan_directory(root: Path, out_file: Path) -> dict:
    files_by_cat: dict[str, list[dict]] = {label: [] for label, _ in CATEGORIES}
    top_dirs: dict[str, dict] = defaultdict(lambda: {"count": 0, "size": 0, "latest": 0.0})
    clutter_candidates: list[dict] = []

    total_count = 0
    total_size = 0
    latest_mtime = 0.0

    out_resolved = out_file.resolve()

    for dirpath, dirnames, filenames in os.walk(root):
        # Prune skipped and hidden directories in-place
        dirnames[:] = sorted(
            d for d in dirnames
            if d not in SKIP_DIRS and not d.startswith(".")
        )

        cur_dir = Path(dirpath)
        for fname in sorted(filenames):
            if fname in SKIP_FILES or fname.startswith("."):
                continue
            fpath = cur_dir / fname
            try:
                if fpath.is_symlink():
                    continue
                if fpath.resolve() == out_resolved:
                    continue
                st = fpath.stat()
            except OSError:
                continue

            rel_path = fpath.relative_to(root)
            rel_posix = rel_path.as_posix()
            top_bucket = rel_path.parts[0] if len(rel_path.parts) > 1 else "（根目录散落文件）"
            parent_label = rel_path.parent.as_posix() if len(rel_path.parts) > 1 else "根目录"

            size = st.st_size
            mtime = st.st_mtime
            mtime_str = datetime.fromtimestamp(mtime).strftime("%Y-%m-%d")

            item = {
                "name": fname,
                "rel_posix": rel_posix,
                "parent": parent_label,
                "size": size,
                "size_str": human_size(size),
                "mtime": mtime,
                "mtime_str": mtime_str,
            }

            cat = classify_file(fpath)
            files_by_cat[cat].append(item)

            top_dirs[top_bucket]["count"] += 1
            top_dirs[top_bucket]["size"] += size
            if mtime > top_dirs[top_bucket]["latest"]:
                top_dirs[top_bucket]["latest"] = mtime

            total_count += 1
            total_size += size
            if mtime > latest_mtime:
                latest_mtime = mtime

            if CLUTTER_PATTERN.search(fname):
                clutter_candidates.append(item)

    # Sort each category by latest modified descending
    for cat in files_by_cat:
        files_by_cat[cat].sort(key=lambda x: (-x["mtime"], x["rel_posix"]))

    return {
        "files_by_cat": files_by_cat,
        "top_dirs": dict(top_dirs),
        "clutter": clutter_candidates,
        "total_count": total_count,
        "total_size": total_size,
        "latest_mtime": latest_mtime,
    }


def render_markdown(root: Path, data: dict) -> str:
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
    latest_str = (
        datetime.fromtimestamp(data["latest_mtime"]).strftime("%Y-%m-%d")
        if data["latest_mtime"] > 0
        else "暂无"
    )

    lines: list[str] = []
    lines.append(f"# 📚 知识库导航 — {root.name}")
    lines.append("")
    lines.append("> **给 AI 的查询使用说明（每次开工先读这里）**")
    lines.append("> 1. 本文件是当前本地知识库的总地图，优先根据下方分类与路径定位最相关的 1~3 份文件，再按需读取原文，避免盲目全盘扫描。")
    lines.append("> 2. 同一主题若存在多个版本，默认以**最近更新日期较新**或标注为真源的文件为准；严禁静默删除用户原文件。")
    lines.append("> 3. 用户新增或归档资料后，可重新运行 `scan_vault.py` 一键刷新本导航。")
    lines.append("")
    lines.append("## 🧭 资料总览")
    lines.append("")
    lines.append("| 指标 | 数值 |")
    lines.append("| :--- | :--- |")
    lines.append(f"| 知识库根目录 | `{root}` |")
    lines.append(f"| 文件总数 | **{data['total_count']} 份** |")
    lines.append(f"| 总占用空间 | **{human_size(data['total_size'])}** |")
    lines.append(f"| 最近资料更新 | `{latest_str}` |")
    lines.append(f"| 导航生成时间 | `{now_str}` |")
    lines.append("")

    # Category summary table
    lines.append("### 按类型分布")
    lines.append("")
    lines.append("| 分类 | 文件数 | 占用空间 |")
    lines.append("| :--- | ---: | ---: |")
    for label, _ in CATEGORIES:
        items = data["files_by_cat"][label]
        cat_size = sum(x["size"] for x in items)
        lines.append(f"| {label} | {len(items)} 份 | {human_size(cat_size)} |")
    lines.append("")

    # Top-level directory overview
    if data["top_dirs"]:
        lines.append("## 🗂️ 一级目录结构")
        lines.append("")
        lines.append("| 目录 / 区域 | 文件数 | 占用空间 | 最近更新 |")
        lines.append("| :--- | ---: | ---: | :--- |")
        sorted_dirs = sorted(
            data["top_dirs"].items(),
            key=lambda kv: (kv[0] == "（根目录散落文件）", -kv[1]["count"], kv[0]),
        )
        for dname, info in sorted_dirs:
            d_latest = (
                datetime.fromtimestamp(info["latest"]).strftime("%Y-%m-%d")
                if info["latest"] > 0
                else "-"
            )
            lines.append(
                f"| `{dname}` | {info['count']} 份 | {human_size(info['size'])} | {d_latest} |"
            )
        lines.append("")

    # Detailed categorized file maps
    lines.append("## 🗺️ 分类文件地图")
    lines.append("")
    if data["total_count"] == 0:
        lines.append("_当前文件夹为空，放进第一批笔记或资料后重新扫描即可。_")
        lines.append("")
    else:
        for label, _ in CATEGORIES:
            items = data["files_by_cat"][label]
            if not items:
                continue
            cat_size = sum(x["size"] for x in items)
            lines.append(f"### {label}（{len(items)} 份 · {human_size(cat_size)}）")
            lines.append("")
            lines.append("| 文件 | 所在位置 | 大小 | 更新日期 |")
            lines.append("| :--- | :--- | ---: | :--- |")
            for it in items:
                link = f"[{it['name']}]({md_link_path(it['rel_posix'])})"
                lines.append(
                    f"| {link} | `{it['parent']}` | {it['size_str']} | {it['mtime_str']} |"
                )
            lines.append("")

    # Duplicate / old-version alerts
    if data["clutter"]:
        lines.append("## ⚠️ 疑似旧稿 / 重复版本提醒")
        lines.append("")
        lines.append("以下文件名包含「最终版2 / 副本 / 旧版 / copy / v数字」等特征，建议确认最新真源后把旧稿挪进 `99-旧稿储藏室`（切勿直接误删）：")
        lines.append("")
        for it in data["clutter"][:20]:
            lines.append(f"- [{it['rel_posix']}]({md_link_path(it['rel_posix'])})（更新于 {it['mtime_str']}）")
        if len(data["clutter"]) > 20:
            lines.append(f"- ……以及另外 {len(data['clutter']) - 20} 份类似文件")
        lines.append("")

    # Maintenance rules
    lines.append("## 📌 3 条极简维护规矩")
    lines.append("")
    lines.append("1. **统一命名**：新文件用 `YYYY-MM-DD-主题` 命名（例：`2026-05-客户访谈纪要.md`），告别「新建文档 / 最终版2」。")
    lines.append("2. **先放再理**：新资料按主题放进对应大类；拿不准就先丢根目录，随时让 AI 帮你归位并刷新本导航。")
    lines.append("3. **旧稿进储藏室**：改版后的旧文件统一挪进 `99-旧稿储藏室`，绝不让过时版本污染最新真源。")
    lines.append("")

    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser(
        description="lunaskill 个人知识库自动扫描与导航生成脚本（零依赖）"
    )
    ap.add_argument("--dir", required=True, help="要扫描的目标文件夹路径")
    ap.add_argument(
        "--out",
        default="",
        help="输出 Markdown 路径（默认：<目标文件夹>/知识库导航.md）",
    )
    args = ap.parse_args()

    root = Path(args.dir).expanduser().resolve()
    if not root.exists() or not root.is_dir():
        print(f"❌ 目标文件夹不存在或不是目录：{root}", file=sys.stderr)
        sys.exit(1)

    out_path = (
        Path(args.out).expanduser().resolve()
        if args.out.strip()
        else (root / "知识库导航.md")
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)

    data = scan_directory(root, out_path)
    md = render_markdown(root, data)
    out_path.write_text(md, encoding="utf-8")

    print(f"✅ 扫描完成：{root}")
    print(f"   共收录 {data['total_count']} 份文件（总大小 {human_size(data['total_size'])}）")
    for label, _ in CATEGORIES:
        cnt = len(data["files_by_cat"][label])
        if cnt:
            print(f"   - {label}：{cnt} 份")
    if data["clutter"]:
        print(f"   ⚠️ 发现 {len(data['clutter'])} 份疑似旧稿/重复版本，已写入提醒清单")
    print(f"📄 已生成导航：{out_path}")


if __name__ == "__main__":
    main()
