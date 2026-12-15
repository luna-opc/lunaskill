#!/usr/bin/env python3
"""lunaskill 公众号一键排版转换器（零外部依赖）。

1 秒将 Markdown 转为 100% 内联样式（inline style）的微信公众号安全 HTML，
附带可视化预览页与「一键复制全文到公众号后台」按钮，彻底解决粘贴散版问题。

内置 5 套风格：
  - minimal   极简商务（深墨蓝标题 + 克制灰引用）
  - warm      暖纸专栏（暖棕主色 + 米黄引用块，适合个人故事/复盘）
  - editorial 杂志深蓝（左竖线大标题 + 杂志感行距，适合深度分析）
  - fresh     清新青绿（青绿点缀，适合干货教程/清单）
  - sharp     锐评黑金（炭黑胶囊标题 + 暖金分割，适合强观点/商业洞察）
"""
import argparse
import html
import re
import sys
from pathlib import Path

THEMES = {
    "minimal": {
        "label": "极简商务",
        "primary": "#1E3A8A",
        "accent": "#2563EB",
        "text": "#262626",
        "muted": "#6B7280",
        "quote_bg": "#F8FAFC",
        "quote_border": "#2563EB",
        "code_bg": "#F1F5F9",
        "code_color": "#0F172A",
        "hr": "#E5E7EB",
        "h2_style": "border-left: 4px solid #2563EB; padding-left: 12px;",
    },
    "warm": {
        "label": "暖纸专栏",
        "primary": "#78350F",
        "accent": "#D97706",
        "text": "#332E2A",
        "muted": "#78716C",
        "quote_bg": "#FFFBEB",
        "quote_border": "#D97706",
        "code_bg": "#FEF3C7",
        "code_color": "#78350F",
        "hr": "#E7E5E4",
        "h2_style": "border-bottom: 2px solid #FDE68A; padding-bottom: 6px;",
    },
    "editorial": {
        "label": "杂志深蓝",
        "primary": "#0F172A",
        "accent": "#0284C7",
        "text": "#1E293B",
        "muted": "#64748B",
        "quote_bg": "#F0F9FF",
        "quote_border": "#0284C7",
        "code_bg": "#F1F5F9",
        "code_color": "#0369A1",
        "hr": "#CBD5E1",
        "h2_style": "border-left: 5px solid #0F172A; padding-left: 12px;",
    },
    "fresh": {
        "label": "清新青绿",
        "primary": "#065F46",
        "accent": "#10B981",
        "text": "#1F2937",
        "muted": "#6B7280",
        "quote_bg": "#ECFDF5",
        "quote_border": "#10B981",
        "code_bg": "#F0FDF4",
        "code_color": "#065F46",
        "hr": "#D1FAE5",
        "h2_style": "background: #ECFDF5; border-left: 4px solid #10B981; padding: 6px 12px; border-radius: 4px;",
    },
    "sharp": {
        "label": "锐评黑金",
        "primary": "#111827",
        "accent": "#B45309",
        "text": "#1F2937",
        "muted": "#6B7280",
        "quote_bg": "#FAF7F2",
        "quote_border": "#B45309",
        "code_bg": "#F3F4F6",
        "code_color": "#111827",
        "hr": "#E5E7EB",
        "h2_style": "display: inline-block; background: #111827; color: #FDE68A; padding: 5px 14px; border-radius: 4px;",
    },
}


def render_inline(text: str, t: dict) -> str:
    s = html.escape(text)
    s = re.sub(
        r"`([^`]+)`",
        lambda m: (
            f'<code style="background:{t["code_bg"]};color:{t["code_color"]};'
            f'padding:2px 6px;border-radius:4px;font-size:14px;'
            f'font-family:Menlo,Consolas,monospace;">{m.group(1)}</code>'
        ),
        s,
    )
    s = re.sub(
        r"\*\*([^*]+)\*\*",
        lambda m: f'<strong style="color:{t["primary"]};font-weight:700;">{m.group(1)}</strong>',
        s,
    )
    s = re.sub(r"\*([^*]+)\*", r'<em style="font-style:italic;">\1</em>', s)
    s = re.sub(
        r"\[([^\]]+)\]\((https?://[^)]+)\)",
        lambda m: f'<span style="color:{t["accent"]};border-bottom:1px solid {t["accent"]};">{m.group(1)}</span>',
        s,
    )
    return s


def md_to_wechat_inner(md: str, theme_key: str) -> str:
    t = THEMES[theme_key]
    lines = md.splitlines()
    out = []
    i = 0
    in_code = False
    code_buf = []

    def flush_list(items: list, ordered: bool) -> None:
        tag = "ol" if ordered else "ul"
        li_html = "".join(
            f'<li style="margin:6px 0;line-height:1.8;color:{t["text"]};">{render_inline(it, t)}</li>'
            for it in items
        )
        out.append(
            f'<{tag} style="margin:14px 0;padding-left:24px;font-size:15px;">{li_html}</{tag}>'
        )

    while i < len(lines):
        raw = lines[i]
        stripped = raw.strip()

        if stripped.startswith("```"):
            if not in_code:
                in_code = True
                code_buf = []
            else:
                in_code = False
                code_text = html.escape("\n".join(code_buf))
                out.append(
                    f'<pre style="background:{t["code_bg"]};color:{t["code_color"]};padding:14px 16px;'
                    f'border-radius:8px;overflow-x:auto;font-size:13px;line-height:1.6;'
                    f'font-family:Menlo,Consolas,monospace;margin:16px 0;"><code>{code_text}</code></pre>'
                )
            i += 1
            continue

        if in_code:
            code_buf.append(raw)
            i += 1
            continue

        if not stripped:
            i += 1
            continue

        if re.match(r"^([-*_])\1{2,}$", stripped):
            out.append(f'<hr style="border:none;border-top:1px solid {t["hr"]};margin:24px 0;"/>')
            i += 1
            continue

        m_img = re.match(r"^!\[([^\]]*)\]\(([^)]+)\)$", stripped)
        if m_img:
            alt_text = html.escape(m_img.group(1).strip())
            img_url = html.escape(m_img.group(2).strip())
            cap = f'<p style="text-align:center;font-size:12px;color:{t["muted"]};margin:6px 0 0;">{alt_text}</p>' if alt_text else ""
            out.append(
                f'<figure style="margin:18px 0;text-align:center;">'
                f'<img src="{img_url}" alt="{alt_text}" style="max-width:100%;height:auto;border-radius:8px;display:block;margin:0 auto;"/>'
                f'{cap}</figure>'
            )
            i += 1
            continue

        # Markdown Table support (header | --- | rows)
        if "|" in stripped and i + 1 < len(lines) and re.match(r"^\s*\|?[\s:-]+\|[\s|:-]+\s*$", lines[i + 1]):
            def split_row(ln: str) -> list:
                s_ln = ln.strip()
                if s_ln.startswith("|"):
                    s_ln = s_ln[1:]
                if s_ln.endswith("|"):
                    s_ln = s_ln[:-1]
                return [c.strip() for c in s_ln.split("|")]

            headers = split_row(lines[i])
            i += 2
            body_rows = []
            while i < len(lines) and "|" in lines[i] and lines[i].strip():
                body_rows.append(split_row(lines[i]))
                i += 1

            th_html = "".join(
                f'<th style="background:{t["quote_bg"]};color:{t["primary"]};font-weight:700;'
                f'padding:8px 10px;border:1px solid {t["hr"]};text-align:left;font-size:13.5px;">{render_inline(h, t)}</th>'
                for h in headers
            )
            tr_html = "".join(
                "<tr>" + "".join(
                    f'<td style="padding:8px 10px;border:1px solid {t["hr"]};color:{t["text"]};'
                    f'font-size:13.5px;line-height:1.6;">{render_inline(c, t)}</td>'
                    for c in row
                ) + "</tr>"
                for row in body_rows
            )
            out.append(
                f'<table style="width:100%;border-collapse:collapse;margin:16px 0;border:1px solid {t["hr"]};">'
                f'<thead><tr>{th_html}</tr></thead><tbody>{tr_html}</tbody></table>'
            )
            continue

        m_h = re.match(r"^(#{1,4})\s+(.+)$", stripped)
        if m_h:
            lvl = len(m_h.group(1))
            content = render_inline(m_h.group(2).strip(), t)
            if lvl == 1:
                out.append(
                    f'<h1 style="font-size:22px;font-weight:800;color:{t["primary"]};'
                    f'line-height:1.4;margin:26px 0 14px;">{content}</h1>'
                )
            elif lvl == 2:
                out.append(
                    f'<h2 style="font-size:18px;font-weight:700;color:{t["primary"]};'
                    f'line-height:1.45;margin:24px 0 12px;{t["h2_style"]}">{content}</h2>'
                )
            elif lvl == 3:
                out.append(
                    f'<h3 style="font-size:16px;font-weight:700;color:{t["accent"]};'
                    f'line-height:1.5;margin:18px 0 8px;">{content}</h3>'
                )
            else:
                out.append(
                    f'<h4 style="font-size:15px;font-weight:700;color:{t["primary"]};'
                    f'line-height:1.5;margin:14px 0 6px;">{content}</h4>'
                )
            i += 1
            continue

        if stripped.startswith(">"):
            q_lines = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                q_lines.append(re.sub(r"^>\s?", "", lines[i].strip()))
                i += 1
            q_html = "<br/>".join(render_inline(ql, t) for ql in q_lines if ql)
            out.append(
                f'<blockquote style="margin:16px 0;padding:12px 16px;background:{t["quote_bg"]};'
                f'border-left:4px solid {t["quote_border"]};color:{t["muted"]};'
                f'font-size:14px;line-height:1.8;border-radius:0 6px 6px 0;">{q_html}</blockquote>'
            )
            continue

        if re.match(r"^[-*+]\s+", stripped):
            items = []
            while i < len(lines) and re.match(r"^\s*[-*+]\s+", lines[i]):
                items.append(re.sub(r"^\s*[-*+]\s+", "", lines[i]).strip())
                i += 1
            flush_list(items, ordered=False)
            continue

        if re.match(r"^\d+\.\s+", stripped):
            items = []
            while i < len(lines) and re.match(r"^\s*\d+\.\s+", lines[i]):
                items.append(re.sub(r"^\s*\d+\.\s+", "", lines[i]).strip())
                i += 1
            flush_list(items, ordered=True)
            continue

        p_lines = []
        while i < len(lines):
            cur = lines[i].strip()
            if (
                not cur
                or cur.startswith(("#", ">", "```"))
                or re.match(r"^[-*+]\s+", cur)
                or re.match(r"^\d+\.\s+", cur)
                or re.match(r"^([-*_])\1{2,}$", cur)
            ):
                break
            p_lines.append(cur)
            i += 1
        p_html = "<br/>".join(render_inline(pl, t) for pl in p_lines)
        out.append(
            f'<p style="margin:14px 0;font-size:15px;line-height:1.85;letter-spacing:0.4px;'
            f'color:{t["text"]};text-align:justify;">{p_html}</p>'
        )

    body = "\n".join(out)
    return (
        f'<section style="max-width:677px;margin:0 auto;padding:8px 4px;'
        f'font-family:-apple-system,BlinkMacSystemFont,\'PingFang SC\',\'Hiragino Sans GB\',\'Microsoft YaHei\',sans-serif;">'
        f"{body}</section>"
    )


def wrap_preview_page(inner_html: str, theme_key: str) -> str:
    label = THEMES[theme_key]["label"]
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>lunaskill 公众号排版预览（{label}）</title>
</head>
<body style="background:#F3F4F6;margin:0;padding:24px 16px 64px;font-family:-apple-system,BlinkMacSystemFont,'PingFang SC',sans-serif;">
  <div style="max-width:720px;margin:0 auto 18px;display:flex;align-items:center;justify-content:space-between;background:#111827;color:#fff;padding:12px 18px;border-radius:10px;">
    <span style="font-size:14px;">lunaskill 公众号排版 · 当前风格：<b>{label}</b>（{theme_key}）</span>
    <button id="copyBtn" onclick="copyArticle()" style="background:#10B981;color:#fff;border:none;padding:8px 16px;border-radius:6px;font-size:14px;font-weight:600;cursor:pointer;">一键复制到公众号后台</button>
  </div>
  <div id="wechat-article" style="max-width:720px;margin:0 auto;background:#fff;padding:32px 28px;border-radius:12px;box-shadow:0 8px 28px rgba(0,0,0,0.06);">
    {inner_html}
  </div>
  <script>
    function copyArticle() {{
      const el = document.getElementById('wechat-article');
      const range = document.createRange();
      range.selectNodeContents(el);
      const sel = window.getSelection();
      sel.removeAllRanges();
      sel.addRange(range);
      document.execCommand('copy');
      sel.removeAllRanges();
      const btn = document.getElementById('copyBtn');
      btn.textContent = '已复制！直接去公众号后台 Ctrl+V / Cmd+V';
      setTimeout(() => btn.textContent = '一键复制到公众号后台', 2500);
    }}
  </script>
</body>
</html>
"""


def main() -> None:
    ap = argparse.ArgumentParser(description="lunaskill Markdown 转公众号 inline-CSS HTML（零依赖）")
    ap.add_argument("--input", required=True, help="输入 Markdown 文件路径")
    ap.add_argument("--out", required=True, help="输出 HTML 文件路径")
    ap.add_argument("--theme", default="minimal", choices=list(THEMES.keys()), help="风格主题")
    ap.add_argument("--raw", action="store_true", help="仅输出纯内联片段（不带预览外壳）")
    args = ap.parse_args()

    src = Path(args.input).expanduser().resolve()
    if not src.is_file():
        print(f"❌ 找不到输入文件：{src}", file=sys.stderr)
        sys.exit(1)

    md_text = src.read_text(encoding="utf-8")
    inner = md_to_wechat_inner(md_text, args.theme)
    result = inner if args.raw else wrap_preview_page(inner, args.theme)

    out_path = Path(args.out).expanduser().resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(result, encoding="utf-8")
    print(f"✅ 已生成公众号排版（{THEMES[args.theme]['label']}）：{out_path} ({out_path.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
