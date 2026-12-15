#!/usr/bin/env python3
"""lunaskill 图文卡片工作室渲染器（零外部依赖 · v3.0 小红书爆款杂志美学引擎）。

调用本机 Chrome/Chromium 无头模式，将文字确定性渲染为 1080x1440 (3:4) 高清 PNG 图文卡片。
核心视觉升级（告别传统小框鸡汤图）：
  - 全出血 1080×1440 杂志级版面 + 封面(01)/内页(02+) 自动差异化构图
  - 标题核心句自动荧光笔高亮 + 列表项自动转为编号实体卡片 / iOS 备忘录勾选条
  - 5 套高审美爆款皮肤：
      * minimal   液态玻璃（Apple 柔和光感渐变 + 通透白玻璃卡片 + 靛蓝点缀）
      * warm      手账杂志（全出血奶油米纸微点阵 + 陶土棕强调 + 黄荧光笔高亮）
      * memo      真备忘录（高还原 iPhone 备忘录横线纸 + 琥珀顶栏 + 勾选圆圈）
      * editorial 高定画报（象牙白 + 炭黑杂志刊头 + 细线网格 + 暖金徽标）
      * poster    包豪斯大字报（暖白高反差黑框 + 酸性荧光黄冲击条）

支持单张生成（--text）与一键批量出组图（--batch-file，按 --- 分隔每张卡片）。
"""
import argparse
import html
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

CHROME_CANDIDATES = [
    # macOS
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    # Windows default Chrome / Edge install paths
    os.path.join(os.environ.get("PROGRAMFILES", r"C:\Program Files"), "Google", "Chrome", "Application", "chrome.exe"),
    os.path.join(os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)"), "Google", "Chrome", "Application", "chrome.exe"),
    os.path.join(os.environ.get("LOCALAPPDATA", ""), "Google", "Chrome", "Application", "chrome.exe"),
    os.path.join(os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)"), "Microsoft", "Edge", "Application", "msedge.exe"),
    os.path.join(os.environ.get("PROGRAMFILES", r"C:\Program Files"), "Microsoft", "Edge", "Application", "msedge.exe"),
    # Linux / PATH fallback
    shutil.which("google-chrome") or "",
    shutil.which("chromium") or "",
    shutil.which("chromium-browser") or "",
    shutil.which("chrome") or "",
    shutil.which("msedge") or "",
]


def find_chrome() -> str:
    for c in CHROME_CANDIDATES:
        if c and os.path.isfile(c):
            return c
    raise RuntimeError(
        "未检测到本机 Chrome/Chromium。请先安装 Google Chrome（https://www.google.com/chrome/）后再试。"
    )


def render_inline_md(s: str) -> str:
    esc = html.escape(s)
    esc = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", esc)
    esc = re.sub(r"`([^`]+)`", r"<code>\1</code>", esc)
    return esc


def style_cover_title(title: str) -> str:
    """将标题自动分段并为关键后半句加上荧光笔高亮，提升小红书双列点击率。"""
    raw = title.replace("\\n", "\n").strip()
    if not raw:
        return ""
    if "\n" in raw:
        lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
        if len(lines) >= 2:
            head = "<br/>".join(html.escape(x) for x in lines[:-1])
            tail = html.escape(lines[-1])
            return f'{head}<br/><span class="hl">{tail}</span>'
        return html.escape(lines[0])
    # 按中文冒号 / 逗号 / 问号切分出视觉钩子句
    for sep in ("：", ":", "？", "?", "，", ","):
        if sep in raw:
            idx = raw.find(sep)
            left = raw[: idx + 1]
            right = raw[idx + 1 :].strip()
            if len(left) >= 3 and len(right) >= 3:
                return f'{html.escape(left)}<br/><span class="hl">{html.escape(right)}</span>'
    return html.escape(raw)


def parse_structured_body(text: str, is_memo: bool = False) -> tuple[str, int]:
    """将列表项自动转成编号卡片/勾选条，引用行转成高亮金句块，告别纯文字堆砌。"""
    normalized = text.replace("\\n", "\n").strip()
    if not normalized:
        return "", 0

    lines = [ln.strip() for ln in normalized.splitlines() if ln.strip()]
    items_html = []
    bullet_idx = 0
    total_chars = len(normalized)

    for ln in lines:
        if ln.startswith("> "):
            quote_text = render_inline_md(ln[2:].strip())
            items_html.append(f'<div class="callout-quote"><span class="q-bar"></span><div>{quote_text}</div></div>')
        elif re.match(r"^([-•*·]|(\d+[.、\)]))\s*", ln):
            bullet_idx += 1
            clean = re.sub(r"^([-•*·]|(\d+[.、\)]))\s*", "", ln).strip()
            # 如果包含冒号，将前半段加粗作为要点小标题
            formatted = render_inline_md(clean)
            if "：" in clean and "**" not in clean:
                p1, p2 = clean.split("：", 1)
                if 2 <= len(p1) <= 12:
                    formatted = f'<strong>{html.escape(p1)}：</strong>{render_inline_md(p2)}'
            if is_memo:
                marker = '<span class="memo-check">✓</span>'
            else:
                marker = f'<span class="item-num">{bullet_idx:02d}</span>'
            items_html.append(f'<div class="point-row">{marker}<div class="point-text">{formatted}</div></div>')
        else:
            items_html.append(f'<p class="lead-para">{render_inline_md(ln)}</p>')

    return "\n".join(items_html), total_chars


THEMES = {
    "minimal": {
        "name": "液态玻璃",
        "page_bg": (
            "radial-gradient(circle at 12% 10%, rgba(196, 181, 253, 0.42) 0%, transparent 46%),"
            "radial-gradient(circle at 88% 16%, rgba(251, 207, 232, 0.45) 0%, transparent 45%),"
            "radial-gradient(circle at 75% 88%, rgba(167, 243, 208, 0.36) 0%, transparent 50%),"
            "linear-gradient(160deg, #F6F8FF 0%, #FAF7FF 52%, #F4FBF8 100%)"
        ),
        "texture": "none",
        "ink": "#0F172A",
        "sub_ink": "#334155",
        "muted": "#64748B",
        "accent": "#4F46E5",
        "accent_soft": "rgba(79, 70, 229, 0.10)",
        "hl_bg": "linear-gradient(180deg, transparent 54%, rgba(165, 180, 252, 0.55) 54%)",
        "row_bg": "rgba(255, 255, 255, 0.78)",
        "row_border": "1.5px solid rgba(255, 255, 255, 0.96)",
        "row_shadow": "0 10px 30px rgba(79, 70, 229, 0.06)",
        "tag_bg": "rgba(255, 255, 255, 0.88)",
        "tag_color": "#4F46E5",
        "tag_border": "1.5px solid rgba(79, 70, 229, 0.22)",
        "divider": "rgba(15, 23, 42, 0.08)",
        "avatar_bg": "linear-gradient(135deg, #6366F1, #EC4899)",
        "avatar_color": "#FFFFFF",
    },
    "warm": {
        "name": "手账杂志",
        "page_bg": "linear-gradient(170deg, #FBF7F0 0%, #F5ECDF 100%)",
        "texture": "radial-gradient(rgba(160, 120, 80, 0.14) 1.4px, transparent 1.4px)",
        "ink": "#1F1916",
        "sub_ink": "#3F3530",
        "muted": "#8A796D",
        "accent": "#C85A32",
        "accent_soft": "rgba(200, 90, 50, 0.11)",
        "hl_bg": "linear-gradient(180deg, transparent 56%, rgba(253, 215, 102, 0.65) 56%)",
        "row_bg": "rgba(255, 253, 248, 0.88)",
        "row_border": "1.5px solid rgba(190, 152, 114, 0.24)",
        "row_shadow": "0 8px 24px rgba(120, 82, 42, 0.05)",
        "tag_bg": "#C85A32",
        "tag_color": "#FFFDF9",
        "tag_border": "none",
        "divider": "rgba(138, 121, 109, 0.22)",
        "avatar_bg": "#C85A32",
        "avatar_color": "#FFFDF9",
    },
    "memo": {
        "name": "真备忘录",
        "page_bg": "#FFFEFA",
        "texture": "repeating-linear-gradient(180deg, transparent 0px, transparent 71px, rgba(217, 179, 108, 0.16) 71px, rgba(217, 179, 108, 0.16) 73px)",
        "ink": "#1C1C1E",
        "sub_ink": "#2C2C2E",
        "muted": "#8E8E93",
        "accent": "#D98A00",
        "accent_soft": "rgba(245, 158, 11, 0.14)",
        "hl_bg": "linear-gradient(180deg, transparent 52%, rgba(254, 226, 98, 0.78) 52%)",
        "row_bg": "rgba(255, 255, 255, 0.84)",
        "row_border": "1.5px solid rgba(217, 138, 0, 0.16)",
        "row_shadow": "0 6px 20px rgba(0, 0, 0, 0.03)",
        "tag_bg": "#FEF3C7",
        "tag_color": "#92400E",
        "tag_border": "1px solid rgba(217, 138, 0, 0.28)",
        "divider": "rgba(0, 0, 0, 0.08)",
        "avatar_bg": "#F59E0B",
        "avatar_color": "#FFFFFF",
    },
    "editorial": {
        "name": "高定画报",
        "page_bg": "linear-gradient(165deg, #F8F7F4 0%, #EFECE6 100%)",
        "texture": "none",
        "ink": "#111111",
        "sub_ink": "#2B2B2B",
        "muted": "#737373",
        "accent": "#111111",
        "accent_soft": "rgba(17, 17, 17, 0.07)",
        "hl_bg": "linear-gradient(180deg, transparent 62%, rgba(217, 185, 118, 0.52) 62%)",
        "row_bg": "rgba(255, 255, 255, 0.76)",
        "row_border": "1px solid rgba(17, 17, 17, 0.12)",
        "row_shadow": "none",
        "tag_bg": "#111111",
        "tag_color": "#F8F7F4",
        "tag_border": "none",
        "divider": "rgba(17, 17, 17, 0.18)",
        "avatar_bg": "#111111",
        "avatar_color": "#E5C158",
    },
    "poster": {
        "name": "包豪斯大字报",
        "page_bg": "#FFFDF4",
        "texture": "none",
        "ink": "#111111",
        "sub_ink": "#1F1F1F",
        "muted": "#525252",
        "accent": "#111111",
        "accent_soft": "#FFE600",
        "hl_bg": "linear-gradient(180deg, transparent 42%, #FFE600 42%)",
        "row_bg": "#FFFFFF",
        "row_border": "3px solid #111111",
        "row_shadow": "8px 8px 0px #111111",
        "tag_bg": "#FFE600",
        "tag_color": "#111111",
        "tag_border": "3px solid #111111",
        "divider": "#111111",
        "avatar_bg": "#111111",
        "avatar_color": "#FFE600",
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
    is_cover: bool = False,
) -> str:
    t = THEMES[theme_key]
    is_poster = theme_key == "poster"
    is_memo = theme_key == "memo"
    is_editorial = theme_key == "editorial"

    avatar_char = html.escape(((name or "").strip() or "L")[0])
    body_html, total_chars = parse_structured_body(text, is_memo=is_memo)

    # 动态字号：封面更炸裂，内页重阅读舒适度
    if is_cover:
        title_size = 80 if len(title) <= 18 else (70 if len(title) <= 26 else 62)
        point_fs = 36 if total_chars <= 95 else (32 if total_chars <= 150 else 28)
    else:
        title_size = 64 if len(title) <= 20 else 56
        point_fs = 37 if total_chars <= 110 else (33 if total_chars <= 170 else 29)

    title_styled = style_cover_title(title) if title else ""
    title_html = f'<h1 class="hero-title">{title_styled}</h1>' if title_styled else ""

    # 顶栏设计
    if is_memo:
        top_chrome = f"""
        <div class="memo-chrome">
          <div class="memo-left">‹ 备忘录</div>
          <div class="memo-center">{html.escape(dt)}</div>
          <div class="memo-right">•••</div>
        </div>"""
    elif is_editorial:
        top_chrome = f"""
        <div class="editorial-masthead">
          <span>ISSUE · {html.escape(dt[:7])}</span>
          <span>{html.escape(tag or 'EDITORIAL')}</span>
          <span>{html.escape(page_badge or 'FEATURE')}</span>
        </div>"""
    else:
        top_chrome = ""

    tag_pill = f'<div class="tag-pill">{html.escape(tag)}</div>' if (tag and not is_editorial) else ""
    page_pill = (
        f'<div class="page-pill">{html.escape(page_badge)}</div>'
        if (page_badge and not is_editorial)
        else ('<div class="page-pill">SWIPE →</div>' if (is_cover and not is_editorial) else "")
    )
    meta_bar = (
        f'<div class="meta-bar">{tag_pill}{page_pill}</div>'
        if (tag_pill or page_pill)
        else ""
    )

    swipe_hint = (
        '<div class="swipe-chip">右滑看下一页 →</div>'
        if is_cover and page_badge
        else f'<div class="date-label">{html.escape(dt)}</div>'
    )

    bg_size = "28px 28px" if theme_key == "warm" else "auto"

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
    font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Hiragino Sans GB", "Noto Sans CJK SC", "Microsoft YaHei", sans-serif;
    color: {t["ink"]};
    -webkit-font-smoothing: antialiased;
  }}
  .canvas {{
    width: 1080px;
    height: 1440px;
    position: relative;
    background-image: {t["texture"]};
    background-size: {bg_size};
    padding: { '64px 76px 60px' if not is_poster else '58px 70px 58px' };
    display: flex;
    flex-direction: column;
    justify-content: space-between;
  }}
  /* 杂志顶部装饰细线 */
  .top-accent-line {{
    position: absolute;
    top: 0; left: 0; right: 0;
    height: { '14px' if is_poster else '8px' };
    background: { '#FFE600' if is_poster else t["accent"] };
    opacity: { '1' if is_poster else '0.85' };
  }}
  .memo-chrome {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding-bottom: 24px;
    margin-bottom: 24px;
    border-bottom: 2px solid rgba(217, 138, 0, 0.18);
    font-size: 30px;
    font-weight: 700;
    color: #D98A00;
  }}
  .memo-center {{
    font-size: 24px;
    font-weight: 600;
    color: #8E8E93;
  }}
  .editorial-masthead {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding-bottom: 22px;
    margin-bottom: 34px;
    border-top: 3px solid #111111;
    border-bottom: 1.5px solid #111111;
    padding-top: 18px;
    font-size: 24px;
    font-weight: 800;
    letter-spacing: 3px;
    text-transform: uppercase;
    color: #111111;
  }}
  .meta-bar {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-bottom: { '34px' if is_cover else '28px' };
  }}
  .tag-pill {{
    display: inline-flex;
    align-items: center;
    gap: 10px;
    padding: 12px 28px;
    border-radius: { '10px' if is_poster else '999px' };
    background: {t["tag_bg"]};
    color: {t["tag_color"]};
    border: {t["tag_border"]};
    font-size: 27px;
    font-weight: 800;
    letter-spacing: 0.5px;
    box-shadow: { '4px 4px 0px #111111' if is_poster else '0 6px 18px rgba(15,23,42,0.06)' };
  }}
  .page-pill {{
    font-size: 26px;
    font-weight: 800;
    color: {t["muted"]};
    letter-spacing: 2px;
    padding: 8px 20px;
    border-radius: 999px;
    background: {t["accent_soft"]};
    color: {t["accent"]};
  }}
  .main-stage {{
    flex: 1;
    display: flex;
    flex-direction: column;
    justify-content: center;
    gap: { '42px' if is_cover else '34px' };
  }}
  .hero-title {{
    font-size: {title_size}px;
    line-height: 1.24;
    font-weight: 900;
    letter-spacing: -1.5px;
    color: {t["ink"]};
    word-break: break-word;
  }}
  .hero-title .hl {{
    background: {t["hl_bg"]};
    padding: 0 8px 4px;
    border-radius: 8px;
    box-decoration-break: clone;
    -webkit-box-decoration-break: clone;
  }}
  .body-stack {{
    display: flex;
    flex-direction: column;
    gap: { '22px' if is_cover else '24px' };
  }}
  .point-row {{
    display: flex;
    align-items: flex-start;
    gap: 22px;
    padding: { '26px 30px' if not is_memo else '22px 28px' };
    border-radius: { '16px' if is_poster else '24px' };
    background: {t["row_bg"]};
    border: {t["row_border"]};
    box-shadow: {t["row_shadow"]};
  }}
  .item-num {{
    flex-shrink: 0;
    width: 52px;
    height: 52px;
    border-radius: { '10px' if is_poster else '16px' };
    background: { '#FFE600' if is_poster else t["accent_soft"] };
    color: { '#111111' if is_poster else t["accent"] };
    border: { '2.5px solid #111111' if is_poster else 'none' };
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 24px;
    font-weight: 900;
    margin-top: 2px;
  }}
  .memo-check {{
    flex-shrink: 0;
    width: 44px;
    height: 44px;
    border-radius: 50%;
    background: #F59E0B;
    color: #FFFFFF;
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 24px;
    font-weight: 900;
    margin-top: 4px;
  }}
  .point-text {{
    font-size: {point_fs}px;
    line-height: 1.48;
    font-weight: 600;
    color: {t["sub_ink"]};
    word-break: break-word;
  }}
  .point-text strong {{
    color: {t["ink"]};
    font-weight: 900;
  }}
  .lead-para {{
    font-size: {point_fs + 2}px;
    line-height: 1.62;
    font-weight: 600;
    color: {t["sub_ink"]};
  }}
  .callout-quote {{
    display: flex;
    gap: 20px;
    padding: 26px 30px;
    border-radius: 20px;
    background: {t["accent_soft"]};
    font-size: {point_fs}px;
    line-height: 1.5;
    font-weight: 800;
    color: {t["ink"]};
  }}
  .q-bar {{
    width: 8px;
    border-radius: 999px;
    background: {t["accent"]};
    flex-shrink: 0;
  }}
  .footer {{
    margin-top: 34px;
    padding-top: 28px;
    border-top: { '3px solid #111111' if is_poster else f'2px solid {t["divider"]}' };
    display: flex;
    align-items: center;
    justify-content: space-between;
  }}
  .author {{
    display: flex;
    align-items: center;
    gap: 20px;
  }}
  .avatar {{
    width: 68px;
    height: 68px;
    border-radius: 50%;
    background: {t["avatar_bg"]};
    color: {t["avatar_color"]};
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 30px;
    font-weight: 900;
    box-shadow: 0 6px 16px rgba(15, 23, 42, 0.12);
  }}
  .author-name {{
    font-size: 29px;
    font-weight: 800;
    color: {t["ink"]};
  }}
  .author-handle {{
    font-size: 23px;
    font-weight: 600;
    color: {t["muted"]};
    margin-top: 3px;
  }}
  .date-label {{
    font-size: 24px;
    font-weight: 600;
    color: {t["muted"]};
  }}
  .swipe-chip {{
    font-size: 25px;
    font-weight: 800;
    padding: 12px 26px;
    border-radius: 999px;
    background: { '#111111' if is_poster else t["accent"] };
    color: { '#FFE600' if is_poster else '#FFFFFF' };
    letter-spacing: 0.5px;
  }}
</style>
</head>
<body>
  <div class="canvas">
    <div class="top-accent-line"></div>
    <div>
      {top_chrome}
      {meta_bar}
    </div>
    <div class="main-stage">
      {title_html}
      <div class="body-stack">{body_html}</div>
    </div>
    <div class="footer">
      <div class="author">
        <div class="avatar">{avatar_char}</div>
        <div>
          <div class="author-name">{html.escape(name)}</div>
          <div class="author-handle">{html.escape(handle)}</div>
        </div>
      </div>
      {swipe_hint}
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
    slides = [s.strip() for s in re.split(r"\n\s*---\s*\n", raw) if s.strip()]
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
    ap = argparse.ArgumentParser(description="lunaskill 3:4 图文卡片确定性渲染脚本（v3.0 5 模板 + 批量组图）")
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
            html_content = build_html(
                body, title, args.tag, args.name, args.handle, args.date, args.theme,
                page_badge=badge, is_cover=(idx == 1),
            )
            out_file = out_dir / f"card_{idx:02d}_{args.theme}.png"
            render_one(chrome, html_content, out_file)
            print(f"✅ [{badge}] {out_file} ({out_file.stat().st_size // 1024} KB)")
        return

    if not args.text.strip():
        raise RuntimeError("请提供 --text（单张模式）或 --batch-file（批量组图模式）。")

    out_path = Path(args.out).expanduser().resolve()
    html_content = build_html(
        args.text, args.title, args.tag, args.name, args.handle, args.date, args.theme,
        is_cover=bool(args.title.strip()),
    )
    render_one(chrome, html_content, out_path)
    print(f"✅ 已生成卡片（{args.theme}）：{out_path} ({out_path.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"❌ 渲染失败：{exc}", file=sys.stderr)
        sys.exit(1)
