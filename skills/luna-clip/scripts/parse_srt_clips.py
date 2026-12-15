#!/usr/bin/env python3
"""lunaskill 长内容字幕/时间戳切片解析脚本（零外部依赖 · Python 3）。

用法：
    python3 parse_srt_clips.py --input <file.srt|file.vtt|file.txt> [--chunk-seconds 60] [--out <output.md>]

功能：
  1. 自动识别并解析 `.srt`、`.vtt` 或带时间戳的纯文本（如 `[01:23]` / `00:01:23`）。
  2. 将碎片字幕按 `--chunk-seconds`（默认 60 秒）合并为高可读性的时间窗口段落（`MM:SS - MM:SS`）。
  3. 自动扫描每个时间段的爆点信号（数字/量化锚点、强提问、反常识/对比/避坑词如「但是/其实/千万别/真相/坑」），
     打分并筛选出 Top 3~5 候选切片窗口。
  4. 输出结构化 Markdown 时间轴逐字稿 + 剪映（Jianying）切点对照表 + FFmpeg 无损一键切片命令模板。
"""

import argparse
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

# Cue detectors
RE_NUMBER = re.compile(
    r"(\d+(?:\.\d+)?\s*(?:%|％|万|千|百|亿|块|元|天|小时|分钟|秒|倍|个月|年|条|个|步|招|成|折))"
)
RE_QUESTION = re.compile(r"[？?]|(?:为什么|怎么|是不是|到底|凭什么|难道|有没有)")
CONTRAST_WORDS = [
    "但是", "其实", "千万别", "真相", "坑", "错了", "反常识", "最怕",
    "别再", "不要再", "血亏", "翻车", "秘密", "核心", "本质", "误区",
    "扎心", "真相是", "90%", "99%", "压根", "根本不是", "恰恰相反",
    "变现", "成交", "获客", "赚钱", "免费", "高客单",
]


@dataclass
class CueEntry:
    start: float  # seconds
    end: float    # seconds
    text: str


@dataclass
class Segment:
    index: int
    start: float
    end: float
    texts: list[str] = field(default_factory=list)
    score: int = 0
    tags: list[str] = field(default_factory=list)
    best_quote: str = ""

    @property
    def full_text(self) -> str:
        return " ".join(self.texts).strip()


def parse_timestamp(ts: str) -> float:
    """Convert HH:MM:SS,mmm / HH:MM:SS.mmm / MM:SS.mmm / MM:SS to seconds."""
    ts = ts.strip().replace(",", ".")
    parts = ts.split(":")
    if len(parts) == 3:
        h, m, s = int(parts[0]), int(parts[1]), float(parts[2])
        return h * 3600 + m * 60 + s
    if len(parts) == 2:
        m, s = int(parts[0]), float(parts[1])
        return m * 60 + s
    return float(ts)


def fmt_mmss(seconds: float) -> str:
    sec = max(0, int(round(seconds)))
    h = sec // 3600
    m = (sec % 3600) // 60
    s = sec % 60
    if h > 0:
        return f"{h:02d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


def fmt_ffmpeg(seconds: float) -> str:
    sec = max(0, int(round(seconds)))
    h = sec // 3600
    m = (sec % 3600) // 60
    s = sec % 60
    return f"{h:02d}:{m:02d}:{s:02d}"


def clean_subtitle_line(line: str) -> str:
    # Strip HTML/VTT tags like <c>, <i>, {\an8}
    line = re.sub(r"<[^>]+>", "", line)
    line = re.sub(r"\{\\[^}]+\}", "", line)
    return line.strip()


def parse_srt_or_vtt(raw: str) -> list[CueEntry]:
    entries: list[CueEntry] = []
    # Normalize line endings & strip BOM
    text = raw.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    blocks = re.split(r"\n\s*\n", text)

    time_range_re = re.compile(
        r"(\d{1,2}:\d{2}(?::\d{2})?(?:[.,]\d{1,3})?)\s*-->\s*(\d{1,2}:\d{2}(?::\d{2})?(?:[.,]\d{1,3})?)"
    )

    for block in blocks:
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        if not lines:
            continue
        if lines[0].upper().startswith("WEBVTT") or lines[0].upper().startswith("NOTE"):
            continue

        time_idx = -1
        m = None
        for idx, ln in enumerate(lines[:3]):
            m = time_range_re.search(ln)
            if m:
                time_idx = idx
                break
        if time_idx == -1 or m is None:
            continue

        start = parse_timestamp(m.group(1))
        end = parse_timestamp(m.group(2))
        body_lines = [clean_subtitle_line(ln) for ln in lines[time_idx + 1 :]]
        body = " ".join(ln for ln in body_lines if ln).strip()
        if body:
            entries.append(CueEntry(start=start, end=end, text=body))
    return entries


def parse_timestamped_txt(raw: str) -> list[CueEntry]:
    text = raw.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    line_ts_re = re.compile(
        r"^\s*[\[\(]?(\d{1,2}:\d{2}(?::\d{2})?)[\]\)]?\s*(?:[-–—:]\s*)?(.*)$"
    )
    entries: list[CueEntry] = []
    for ln in text.splitlines():
        ln = ln.strip()
        if not ln:
            continue
        m = line_ts_re.match(ln)
        if m:
            t = parse_timestamp(m.group(1))
            content = m.group(2).strip()
            if content:
                entries.append(CueEntry(start=t, end=t + 5.0, text=content))
        elif entries:
            entries[-1].text = (entries[-1].text + " " + ln).strip()

    # Fill end times from next entry's start time
    for i in range(len(entries) - 1):
        if entries[i + 1].start > entries[i].start:
            entries[i].end = entries[i + 1].start
    return entries


def parse_plain_fallback(raw: str, chunk_seconds: int) -> list[CueEntry]:
    """Fallback for plain text without timestamps (assumes ~220 chars/min speaking pace)."""
    text = raw.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n").strip()
    if not text:
        return []
    sentences = [s.strip() for s in re.split(r"(?<=[。！？!?])\s*|\n+", text) if s.strip()]
    chars_per_sec = 220.0 / 60.0
    entries: list[CueEntry] = []
    cursor = 0.0
    for s in sentences:
        dur = max(2.0, len(s) / chars_per_sec)
        entries.append(CueEntry(start=cursor, end=cursor + dur, text=s))
        cursor += dur
    return entries


def load_entries(path: Path, chunk_seconds: int) -> tuple[list[CueEntry], str]:
    raw = path.read_text(encoding="utf-8", errors="replace")
    ext = path.suffix.lower()

    if ext in (".srt", ".vtt") or "-->" in raw:
        entries = parse_srt_or_vtt(raw)
        if entries:
            fmt = "VTT" if (ext == ".vtt" or raw.lstrip().upper().startswith("WEBVTT")) else "SRT"
            return entries, fmt

    entries = parse_timestamped_txt(raw)
    if entries:
        return entries, "带时间戳文本"

    entries = parse_plain_fallback(raw, chunk_seconds)
    return entries, "纯文本（按 220 字/分钟估算时间轴）"


def chunk_entries(entries: list[CueEntry], chunk_seconds: int) -> list[Segment]:
    if not entries:
        return []

    segments: list[Segment] = []
    cur = Segment(index=1, start=entries[0].start, end=entries[0].end, texts=[entries[0].text])

    for ent in entries[1:]:
        # Start a new chunk when exceeding chunk_seconds from segment start
        if (ent.start - cur.start) >= chunk_seconds and cur.texts:
            segments.append(cur)
            cur = Segment(
                index=len(segments) + 1,
                start=ent.start,
                end=ent.end,
                texts=[ent.text],
            )
        else:
            cur.end = max(cur.end, ent.end)
            cur.texts.append(ent.text)

    if cur.texts:
        segments.append(cur)
    return segments


def score_segments(segments: list[Segment]) -> None:
    for seg in segments:
        txt = seg.full_text
        tags: list[str] = []
        score = 0

        # 1. Numbers / metrics
        nums = RE_NUMBER.findall(txt)
        if nums:
            score += min(4, len(nums) * 2)
            sample_num = "、".join(dict.fromkeys(n.strip() for n in nums[:3]))
            tags.append(f"🔢 量化数字({sample_num})")

        # 2. Questions
        qs = RE_QUESTION.findall(txt)
        if qs:
            score += min(3, len(qs) * 2)
            tags.append("❓ 强提问钩子")

        # 3. Contrast / contrarian / pain words
        matched_words = [w for w in CONTRAST_WORDS if w in txt]
        if matched_words:
            score += min(6, len(matched_words) * 2)
            tags.append(f"⚡ 强反差/痛点词({'/'.join(matched_words[:3])})")

        # Bonus for good clip density (neither too short nor empty)
        if len(txt) >= 80:
            score += 1

        seg.score = score
        seg.tags = tags

        # Pick best quote sentence inside the segment
        sentences = [s.strip() for s in re.split(r"[。！？!?\n]+", txt) if len(s.strip()) >= 8]
        best_s = ""
        best_s_score = -1
        for s in sentences:
            s_score = 0
            if RE_NUMBER.search(s):
                s_score += 2
            if RE_QUESTION.search(s):
                s_score += 2
            s_score += sum(2 for w in CONTRAST_WORDS if w in s)
            if s_score > best_s_score:
                best_s_score = s_score
                best_s = s
        if not best_s:
            best_s = txt[:60] + ("…" if len(txt) > 60 else "")
        seg.best_quote = best_s[:80] + ("…" if len(best_s) > 80 else "")


def render_report(path: Path, fmt: str, chunk_seconds: int, segments: list[Segment]) -> str:
    total_dur = segments[-1].end if segments else 0.0
    ranked = sorted(segments, key=lambda s: (-s.score, s.index))
    top_k = ranked[: min(5, len(ranked))]
    # Display top candidates ordered by score desc (keep only those with score > 0, else first 3)
    top_candidates = [s for s in top_k if s.score > 0] or segments[: min(3, len(segments))]

    lines: list[str] = []
    lines.append(f"# 🎬 长内容切片时间轴与高光候选 — {path.name}")
    lines.append("")
    lines.append("## 📊 解析概览")
    lines.append("")
    lines.append("| 指标 | 数值 |")
    lines.append("| :--- | :--- |")
    lines.append(f"| 源文件 | `{path.name}`（识别格式：{fmt}） |")
    lines.append(f"| 总时长 | `{fmt_mmss(total_dur)}` |")
    lines.append(f"| 合并窗口 | 每段约 `{chunk_seconds} 秒`，共 **{len(segments)} 段** |")
    lines.append(f"| 自动命中高光候选 | **{len(top_candidates)} 条** |")
    lines.append("")

    # Top candidates table
    lines.append("## 🔥 自动识别的高光切片候选（Top 推荐）")
    lines.append("")
    lines.append("| 候选 | 时间段 | 爆点分 | 命中信号 | 最有劲原句 |")
    lines.append("| :--- | :--- | ---: | :--- | :--- |")
    for rank_i, seg in enumerate(top_candidates, start=1):
        t_range = f"`{fmt_mmss(seg.start)} - {fmt_mmss(seg.end)}`"
        tag_str = " · ".join(seg.tags) if seg.tags else "常规内容"
        quote = seg.best_quote.replace("|", "\\|")
        lines.append(f"| 候选 {rank_i}（片段 {seg.index:02d}） | {t_range} | {seg.score} | {tag_str} | {quote} |")
    lines.append("")

    # Full timeline
    lines.append("## 🕒 合并后的分段逐字稿时间轴")
    lines.append("")
    for seg in segments:
        t_range = f"{fmt_mmss(seg.start)} - {fmt_mmss(seg.end)}"
        badge = f" · {' | '.join(seg.tags)}" if seg.tags else ""
        lines.append(f"### 片段 {seg.index:02d} `[{t_range}]`{badge}")
        lines.append("")
        lines.append(seg.full_text)
        lines.append("")

    # Jianying cut table + FFmpeg commands
    lines.append("## ✂️ 剪映（Jianying）切点对照表与 FFmpeg 一键无损切片命令")
    lines.append("")
    lines.append("### 1. 剪映手工粗剪切点表")
    lines.append("")
    lines.append("| 切片编号 | 入点（In） | 出点（Out） | 预计时长 | 建议用途 |")
    lines.append("| :--- | :--- | :--- | :--- | :--- |")
    for rank_i, seg in enumerate(top_candidates, start=1):
        dur = max(1, int(round(seg.end - seg.start)))
        lines.append(
            f"| `clip_{rank_i:02d}` | `{fmt_mmss(seg.start)}` | `{fmt_mmss(seg.end)}` | 约 {dur} 秒 | 口播切片 / 竖屏短视频 |"
        )
    lines.append("")

    lines.append("### 2. FFmpeg 一键无损切片命令模板（把 `input.mp4` 换成你的原视频路径）")
    lines.append("")
    lines.append("```bash")
    lines.append('INPUT_VIDEO="input.mp4"')
    for rank_i, seg in enumerate(top_candidates, start=1):
        ss = fmt_ffmpeg(seg.start)
        to = fmt_ffmpeg(seg.end)
        lines.append(
            f'ffmpeg -ss {ss} -to {to} -i "$INPUT_VIDEO" -c copy "clip_{rank_i:02d}_seg{seg.index:02d}.mp4"'
        )
    lines.append("```")
    lines.append("")
    lines.append("> 💡 如遇 `-c copy` 开头有 1~2 秒黑屏（关键帧对齐问题），把 `-c copy` 换成 `-c:v libx264 -c:a aac` 即可精准帧级切出。")
    lines.append("")

    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser(
        description="lunaskill 字幕/时间戳逐字稿解析与高光切片工具（零依赖）"
    )
    ap.add_argument(
        "--input",
        required=True,
        help="输入文件路径（支持 .srt / .vtt / 带时间戳的 .txt 或纯文本）",
    )
    ap.add_argument(
        "--chunk-seconds",
        type=int,
        default=60,
        help="合并时间窗口长度（秒，默认 60）",
    )
    ap.add_argument(
        "--out",
        default="",
        help="可选：将 Markdown 结果写入指定文件（不传则直接输出到终端）",
    )
    args = ap.parse_args()

    in_path = Path(args.input).expanduser().resolve()
    if not in_path.exists() or not in_path.is_file():
        print(f"❌ 找不到输入文件：{in_path}", file=sys.stderr)
        sys.exit(1)

    if args.chunk_seconds < 10:
        print("❌ --chunk-seconds 不能小于 10 秒。", file=sys.stderr)
        sys.exit(1)

    entries, fmt = load_entries(in_path, args.chunk_seconds)
    if not entries:
        print(f"❌ 文件内容为空或无法解析：{in_path}", file=sys.stderr)
        sys.exit(1)

    segments = chunk_entries(entries, args.chunk_seconds)
    score_segments(segments)
    report = render_report(in_path, fmt, args.chunk_seconds, segments)

    if args.out.strip():
        out_path = Path(args.out).expanduser().resolve()
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(report, encoding="utf-8")
        print(f"✅ 解析完成（{fmt}，共 {len(segments)} 段），已输出：{out_path}")
    else:
        print(report)


if __name__ == "__main__":
    main()
