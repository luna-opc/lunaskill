#!/usr/bin/env python3
"""lunaskill 图文卡片工作室渲染器（零外部依赖 · v2.1 5 模板 + 批量组图版）。

调用本机 Chrome/Chromium 无头模式，将文字确定性渲染为 1080x1440 (3:4) 高清 PNG 图文卡片。
内置 5 套小红书/朋友圈高点击模板：
  - minimal   极简白卡（高级暖灰背景 + 居中留白白卡，适合干货金句）
  - editorial 杂志暗金（深炭黑 + 暖金点缀，适合强观点/商业洞察）
  - warm      暖纸笔记（米白手账底 + 琥珀标签，适合复盘/故事）
  - memo      备忘录风（仿手机备忘录顶部栏 + 暖黄高亮，小红书超高点击率）
  - poster    大字报风（黑黄/高反差大标题视觉冲击，适合反常识/避坑/对比）

支持单张生成（--text）与一键批量出组图（--batch-file，按 --- 分隔每张卡片）。
"""
import argparse
import html
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

CHROME_CANDIDATES = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    shutil.which("google-chrome") or "",
    shutil.which("chromium") or "",
    shutil.which("chromium-browser") or "",
]


def find_chrome() -> str:
    for c in CHROME_CANDIDATES:
        if c and os.path.isfile(c):
            return c
    raise RuntimeError(
        "未检测到本机 Chrome/Chromium。请先安装 Google Chrome（https://www.google.com/chrome/）后再试。"
    )


def pick_font_size(text: str, is_poster: bool = False) -> int:
    n = len(text.strip())
    base = 56 if is_poster else 52
    if n <= 35:
        return base
    if n <= 75:
        return base - 8
    if n <= 130:
        return base - 14
    if n <= 220:
        return base - 18
    return 30


import re

def render_inline_md(s: str) -> str:
    esc = html.escape(s)
    esc = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", esc)
    esc = re.sub(r"`([^`]+)`", r"<code>\1</code>", esc)
    return esc


def format_paragraphs(text: str) -> str:
    normalized = text.replace("\\n", "\n").strip()
    if not normalized:
        return "<p></p>"
    blocks = [b.strip() for b in normalized.split("\n\n") if b.strip()]
    paras = []
    for block in blocks:
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        if not lines:
            continue
        rendered = []
        for ln in lines:
            if ln.startswith("> "):
                rendered.append(f'<span class="inline-quote">{render_inline_md(ln[2:].strip())}</span>')
            elif ln.startswith(("- ", "• ")):
                rendered.append(f"• {render_inline_md(ln[2:].strip())}")
            else:
                rendered.append(render_inline_md(ln))
        paras.append(f"<p>{'<br/>'.join(rendered)}</p>")
    return "\n".join(paras) if paras else "<p></p>"


THEMES = {
    "minimal": {
        "page_bg": "linear-gradient(145deg, #EAECEF 0%, #DCE1E8 100%)",
        "card_bg": "#FFFFFF",
        "card_border": "1px solid rgba(15, 23, 42, 0.06)",
        "card_shadow": "0 32px 72px rgba(15, 23, 42, 0.12), 0 4px 16px rgba(15, 23, 42, 0.05)",
        "tag_bg": "#111827",
        "tag_color": "#FFFFFF",
        "title_color": "#0F172A",
        "text_color": "#1E293B",
        "muted_color": "#64748B",
        "accent": "#2563EB",
        "divider": "#E2E8F0",
        "avatar_bg": "#111827",
        "avatar_color": "#FFFFFF",
    },
    "editorial": {
        "page_bg": "radial-gradient(circle at 20% 15%, #232730 0%, #111318 100%)",
        "card_bg": "#181B22",
        "card_border": "1px solid rgba(212, 175, 55, 0.28)",
        "card_shadow": "0 36px 80px rgba(0, 0, 0, 0.55)",
        "tag_bg": "rgba(212, 175, 55, 0.16)",
        "tag_color": "#E5C158",
        "title_color": "#F8FAFC",
        "text_color": "#E2E8F0",
        "muted_color": "#94A3B8",
        "accent": "#E5C158",
        "divider": "rgba(255, 255, 255, 0.10)",
        "avatar_bg": "#E5C158",
        "avatar_color": "#111318",
    },
    "warm": {
        "page_bg": "linear-gradient(155deg, #F5EFE6 0%, #EADBC8 100%)",
        "card_bg": "#FFFDF9",
        "card_border": "1px solid rgba(180, 130, 80, 0.18)",
        "card_shadow": "0 28px 64px rgba(120, 82, 42, 0.12)",
        "tag_bg": "#FEF3C7",
        "tag_color": "#92400E",
        "title_color": "#292524",
        "text_color": "#44403C",
        "muted_color": "#78716C",
        "accent": "#D97706",
        "divider": "#F0E6D8",
        "avatar_bg": "#D97706",
        "avatar_color": "#FFFFFF",
    },
    "memo": {
        "page_bg": "#F2F2F7",
        "card_bg": "#FFFFFF",
        "card_border": "1px solid rgba(0, 0, 0, 0.08)",
        "card_shadow": "0 24px 60px rgba(0, 0, 0, 0.08)",
        "tag_bg": "#FEF08A",
        "tag_color": "#854D0E",
        "title_color": "#1C1C1E",
        "text_color": "#2C2C2E",
        "muted_color": "#8E8E93",
        "accent": "#EAB308",
        "divider": "#EFEFF4",
        "avatar_bg": "#F59E0B",
        "avatar_color": "#FFFFFF",
    },
    "poster": {
        "page_bg": "#0B0D12",
        "card_bg": "#11141C",
        "card_border": "4px solid #FACC15",
        "card_shadow": "0 36px 90px rgba(0, 0, 0, 0.7)",
        "tag_bg": "#FACC15",
        "tag_color": "#0B0D12",
        "title_color": "#FACC15",
        "text_color": "#F8FAFC",
        "muted_color": "#94A3B8",
        "accent": "#FACC15",
        "divider": "rgba(250, 204, 21, 0.25)",
        "avatar_bg": "#FACC15",
        "avatar_color": "#0B0D12",
    },
}


def build_html(
    text: str,
    title: str,
    tag: str,
    name: str,
    handle: str,
    dt: str,
    theme_key: str,
    page_badge: str = "",
) -> str:
    t = THEMES[theme_key]
    is_poster = theme_key == "poster"
    is_memo = theme_key == "memo"
    fs = pick_font_size(text, is_poster=is_poster)
    avatar_char = html.escape(((name or "").strip() or "L")[0])
    tag_html = f'<div class="tag">{html.escape(tag)}</div>' if tag else ""
    title_escaped = "<br/>".join(html.escape(ln) for ln in title.replace("\\n", "\n").splitlines()) if title else ""
    title_html = f'<h1 class="title">{title_escaped}</h1>' if title_escaped else ""
    body_html = format_paragraphs(text)
    right_top = (
        f'<div class="page-badge">{html.escape(page_badge)}</div>'
        if page_badge
        else ('<div class="memo-nav">完成</div>' if is_memo else '<div class="quote-mark">“</div>')
    )
    memo_bar = (
        f'<div class="memo-bar"><span>‹ 备忘录</span><span class="memo-time">{html.escape(dt)}</span><span>•••</span></div>'
        if is_memo
        else ""
    )
    title_size = 64 if is_poster else 54
    card_radius = 24 if is_poster else 40

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: 1080px;
    height: 1440px;
    overflow: hidden;
    background: {t["page_bg"]};
    font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif;
    display: flex;
    align-items: center;
    justify-content: center;
    padding: 68px;
  }}
  .card {{
    width: 100%;
    min-height: 980px;
    max-height: 1304px;
    background: {t["card_bg"]};
    border: {t["card_border"]};
    border-radius: {card_radius}px;
    box-shadow: {t["card_shadow"]};
    padding: 68px 72px 60px;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
  }}
  .memo-bar {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    color: #D97706;
    font-size: 28px;
    font-weight: 600;
    padding-bottom: 28px;
    margin-bottom: 32px;
    border-bottom: 2px solid #F3F4F6;
  }}
  .memo-time {{ color: #8E8E93; font-size: 24px; font-weight: 500; }}
  .top {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 40px;
  }}
  .tag {{
    display: inline-block;
    background: {t["tag_bg"]};
    color: {t["tag_color"]};
    font-size: 26px;
    font-weight: 700;
    padding: 10px 26px;
    border-radius: {8 if is_poster else 999}px;
    letter-spacing: 1px;
  }}
  .quote-mark {{
    font-size: 84px;
    line-height: 1;
    color: {t["accent"]};
    opacity: 0.35;
    font-family: Georgia, serif;
  }}
  .memo-nav {{ color: #D97706; font-size: 26px; font-weight: 600; }}
  .page-badge {{
    font-size: 26px;
    font-weight: 700;
    color: {t["muted_color"]};
    letter-spacing: 2px;
  }}
  .content {{
    flex: 1;
    display: flex;
    flex-direction: column;
    justify-content: center;
  }}
  .title {{
    font-size: {title_size}px;
    line-height: 1.28;
    font-weight: 900;
    color: {t["title_color"]};
    margin-bottom: 36px;
    letter-spacing: -0.5px;
  }}
  .body p {{
    font-size: {fs}px;
    line-height: 1.65;
    color: {t["text_color"]};
    font-weight: {600 if is_poster else 500};
    margin-bottom: 28px;
    word-break: break-word;
  }}
  .body p:last-child {{ margin-bottom: 0; }}
  .footer {{
    margin-top: 48px;
    padding-top: 32px;
    border-top: 2px solid {t["divider"]};
    display: flex;
    align-items: center;
    justify-content: space-between;
  }}
  .author {{ display: flex; align-items: center; gap: 20px; }}
  .avatar {{
    width: 66px;
    height: 66px;
    border-radius: 50%;
    background: {t["avatar_bg"]};
    color: {t["avatar_color"]};
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 30px;
    font-weight: 800;
  }}
  .author-name {{ font-size: 28px; font-weight: 700; color: {t["title_color"] if not is_poster else "#FFFFFF"}; }}
  .author-handle {{ font-size: 23px; color: {t["muted_color"]}; margin-top: 4px; }}
  .date {{ font-size: 24px; color: {t["muted_color"]}; font-weight: 500; }}
</style>
</head>
<body>
  <div class="card">
    {memo_bar}
    <div class="top">
      {tag_html}
      {right_top}
    </div>
    <div class="content">
      {title_html}
      <div class="body">{body_html}</div>
    </div>
    <div class="footer">
      <div class="author">
        <div class="avatar">{avatar_char}</div>
        <div>
          <div class="author-name">{html.escape(name)}</div>
          <div class="author-handle">{html.escape(handle)}</div>
        </div>
      </div>
      <div class="date">{html.escape(dt)}</div>
    </div>
  </div>
</body>
</html>
"""


def render_one(chrome: str, html_content: str, out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", suffix=".html", encoding="utf-8", delete=False) as tf:
        tf.write(html_content)
        tmp_html = tf.name
    tmp_profile = tempfile.mkdtemp(prefix="lunacard_chrome_")
    try:
        cmd = [
            chrome,
            "--headless=new",
            "--disable-gpu",
            "--no-sandbox",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-extensions",
            "--disable-background-networking",
            "--disable-sync",
            "--hide-scrollbars",
            f"--user-data-dir={tmp_profile}",
            "--window-size=1080,1440",
            "--force-device-scale-factor=1",
            f"--screenshot={out_path}",
            f"file://{tmp_html}",
        ]
        proc = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
        if proc.returncode != 0 or not out_path.is_file():
            raise RuntimeError("Chrome 无头渲染失败，请确认本机 Chrome 可正常运行。")
    finally:
        try:
            os.remove(tmp_html)
        except OSError:
            pass
        shutil.rmtree(tmp_profile, ignore_errors=True)


def parse_batch(md_path: Path) -> list:
    raw = md_path.read_text(encoding="utf-8")
    slides = [s.strip() for s in raw.split("\n---\n") if s.strip()]
    items = []
    for s in slides:
        lines = s.splitlines()
        title = ""
        body_lines = []
        for idx, ln in enumerate(lines):
            if idx == 0 and ln.lstrip().startswith("#"):
                title = ln.lstrip("#").strip()
            else:
                body_lines.append(ln)
        items.append((title, "\n".join(body_lines).strip()))
    return items


def main() -> None:
    ap = argparse.ArgumentParser(description="lunaskill 3:4 图文卡片确定性渲染脚本（5 模板 + 批量组图）")
    ap.add_argument("--text", default="", help="单张模式：卡片正文（支持 \\n 分段）")
    ap.add_argument("--title", default="", help="单张模式：可选大标题")
    ap.add_argument("--batch-file", default="", help="批量组图模式：Markdown 文件路径（用 --- 分隔每张卡片，首行 # 为标题）")
    ap.add_argument("--tag", default="干货笔记", help="左上角标签")
    ap.add_argument("--name", default="Luna 笔记", help="底部作者名")
    ap.add_argument("--handle", default="@lunaskill", help="底部副标/账号")
    ap.add_argument("--date", default=date.today().isoformat(), help="日期")
    ap.add_argument("--theme", default="minimal", choices=list(THEMES.keys()), help="风格模板：minimal / editorial / warm / memo / poster")
    ap.add_argument("--out", required=True, help="单张模式为 PNG 路径；批量模式为输出目录路径")
    args = ap.parse_args()

    chrome = find_chrome()

    if args.batch_file:
        slides = parse_batch(Path(args.batch_file).expanduser().resolve())
        if not slides:
            raise RuntimeError("批量文件中没有可渲染的卡片内容。")
        out_dir = Path(args.out).expanduser().resolve()
        out_dir.mkdir(parents=True, exist_ok=True)
        total = len(slides)
        for idx, (title, body) in enumerate(slides, start=1):
            badge = f"{idx:02d} / {total:02d}"
            html_content = build_html(body, title, args.tag, args.name, args.handle, args.date, args.theme, page_badge=badge)
            out_file = out_dir / f"card_{idx:02d}_{args.theme}.png"
            render_one(chrome, html_content, out_file)
            print(f"✅ [{badge}] {out_file} ({out_file.stat().st_size // 1024} KB)")
        return

    if not args.text.strip():
        raise RuntimeError("请提供 --text（单张模式）或 --batch-file（批量组图模式）。")

    out_path = Path(args.out).expanduser().resolve()
    html_content = build_html(args.text, args.title, args.tag, args.name, args.handle, args.date, args.theme)
    render_one(chrome, html_content, out_path)
    print(f"✅ 已生成卡片（{args.theme}）：{out_path} ({out_path.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"❌ 渲染失败：{exc}", file=sys.stderr)
        sys.exit(1)
