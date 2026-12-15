#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
luna-humanize v2.0 · 改后复测与左右对照审稿台生成器（100% 自研 · 零依赖）

核心能力：
1. 对改前稿与改后稿自动执行同口径量化复测（直接复用 scan_tone.py）。
2. 自动核查「事实锚点守恒」：检查原文中的关键数字、金额、百分比、日期是否被误删或篡改。
3. 计算改动比例（保留原句率），防止 AI 过度重写把作者本人声纹洗没。
4. 支持输出简洁 Markdown 复测简报（--format md）或高颜值轻盈玻璃感左右对照 HTML 审稿页（--format html）。

用法：
  python3 diff_report.py before.md after.md --genre wechat --format md
  python3 diff_report.py before.md after.md --genre wechat --format html --out review.html
"""

import argparse
import difflib
import html
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from scan_tone import scan_document  # noqa: E402


def compute_diff_stats(before_text: str, after_text: str, genre: str) -> Dict[str, Any]:
    before_res = scan_document(before_text, genre=genre)
    after_res = scan_document(after_text, genre=before_res["genre"])

    # 事实锚点守恒核查
    before_anchors = set(before_res["fact_anchors"])
    after_anchors = set(after_res["fact_anchors"])
    missing_anchors = sorted(before_anchors - after_anchors)
    added_anchors = sorted(after_anchors - before_anchors)

    # 文本相似度（衡量最小改写克制度）
    ratio = round(difflib.SequenceMatcher(None, before_text, after_text).ratio() * 100, 1)

    return {
        "genre": before_res["genre"],
        "before": before_res,
        "after": after_res,
        "similarity_pct": ratio,
        "missing_anchors": missing_anchors,
        "added_anchors": added_anchors,
        "score_delta": after_res["ai_tone_score"] - before_res["ai_tone_score"],
        "hits_delta": after_res["total_hard_hits"] - before_res["total_hard_hits"],
    }


def render_markdown_diff(stats: Dict[str, Any]) -> str:
    b = stats["before"]
    a = stats["after"]
    b_st = b["style_telemetry"]
    a_st = a["style_telemetry"]

    anchor_status = (
        "✅ 全部保留（0 丢失）"
        if not stats["missing_anchors"]
        else f"⚠️ 有 {len(stats['missing_anchors'])} 个数字/事实锚点未在改后稿出现：`{', '.join(stats['missing_anchors'][:8])}`"
    )

    lines = [
        "# luna-humanize v2.0 改后复测简报",
        "",
        "| 核心指标 | 改前原稿 | 改后活人稿 | 变化 |",
        "| :--- | :---: | :---: | :---: |",
        f"| **三态诊断** | 态 {b['state_code']} | **态 {a['state_code']}** | {'✅ 已改善' if a['ai_tone_score'] < b['ai_tone_score'] else '持平'} |",
        f"| **AI 腔指数（越低越像人）** | {b['ai_tone_score']} | **{a['ai_tone_score']}** | {stats['score_delta']:+d} |",
        f"| **硬指纹命中数** | {b['total_hard_hits']} 处 | **{a['total_hard_hits']} 处** | {stats['hits_delta']:+d} |",
        f"| **高危病灶数** | {b['high_severity_hits']} 处 | **{a['high_severity_hits']} 处** | {a['high_severity_hits'] - b['high_severity_hits']:+d} |",
        f"| **净汉字数** | {b_st['cjk_chars']} 字 | {a_st['cjk_chars']} 字 | {a_st['cjk_chars'] - b_st['cjk_chars']:+d} |",
        f"| **破折号 / 分号** | {b_st['em_dash_count']} / {b_st['semicolon_count']} | {a_st['em_dash_count']} / {a_st['semicolon_count']} | — |",
        "",
        f"- **原文声纹保留度**：`{stats['similarity_pct']}%`（建议保持克制，只动病灶不乱洗整篇）",
        f"- **事实锚点守恒**：{anchor_status}",
    ]

    if a["hits"]:
        lines.append("")
        lines.append("### 改后仍保留的命中项（如属刻意保留，请说明理由）")
        for h in a["hits"]:
            lines.append(f"- `[{h['code']}]` 第 {h['line']} 行：`{h['matched']}` — {h['context']}")

    return "\n".join(lines)


def _inline_char_diff(old: str, new: str) -> Tuple[str, str]:
    """生成单段字符级柔和 diff HTML（左删右增）。"""
    sm = difflib.SequenceMatcher(None, old, new)
    left_parts: List[str] = []
    right_parts: List[str] = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        l_txt = html.escape(old[i1:i2])
        r_txt = html.escape(new[j1:j2])
        if tag == "equal":
            left_parts.append(l_txt)
            right_parts.append(r_txt)
        elif tag == "delete":
            left_parts.append(f'<del class="hl-del">{l_txt}</del>')
        elif tag == "insert":
            right_parts.append(f'<ins class="hl-ins">{r_txt}</ins>')
        elif tag == "replace":
            left_parts.append(f'<del class="hl-del">{l_txt}</del>')
            right_parts.append(f'<ins class="hl-ins">{r_txt}</ins>')
    return "".join(left_parts), "".join(right_parts)


def build_paragraph_rows(before_text: str, after_text: str) -> str:
    b_paras = [p.strip() for p in before_text.splitlines() if p.strip()]
    a_paras = [p.strip() for p in after_text.splitlines() if p.strip()]

    sm = difflib.SequenceMatcher(None, b_paras, a_paras)
    rows_html: List[str] = []
    row_idx = 0

    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            for b_p, a_p in zip(b_paras[i1:i2], a_paras[j1:j2]):
                row_idx += 1
                esc = html.escape(b_p)
                rows_html.append(f"""
                <tr class="row-same">
                  <td class="col-idx">{row_idx}</td>
                  <td class="col-text">{esc}</td>
                  <td class="col-text">{esc}<span class="pill-keep">原句保留</span></td>
                </tr>""")
        else:
            b_slice = b_paras[i1:i2]
            a_slice = a_paras[j1:j2]
            max_len = max(len(b_slice), len(a_slice))
            for k in range(max_len):
                row_idx += 1
                bp = b_slice[k] if k < len(b_slice) else ""
                ap = a_slice[k] if k < len(a_slice) else ""
                if bp and ap:
                    l_html, r_html = _inline_char_diff(bp, ap)
                    badge = '<span class="pill-edit">已去 AI 腔</span>'
                elif bp:
                    l_html = f'<del class="hl-del">{html.escape(bp)}</del>'
                    r_html = '<span class="muted">（整段精简删除）</span>'
                    badge = ""
                else:
                    l_html = '<span class="muted">（新增过渡）</span>'
                    r_html = f'<ins class="hl-ins">{html.escape(ap)}</ins>'
                    badge = ""
                rows_html.append(f"""
                <tr class="row-changed">
                  <td class="col-idx">{row_idx}</td>
                  <td class="col-text">{l_html}</td>
                  <td class="col-text">{r_html}{badge}</td>
                </tr>""")
    return "\n".join(rows_html)


def render_html_diff(before_text: str, after_text: str, stats: Dict[str, Any], title: str = "luna-humanize v2.0 左右对照审稿台") -> str:
    b = stats["before"]
    a = stats["after"]
    b_st = b["style_telemetry"]
    a_st = a["style_telemetry"]

    missing_html = (
        '<span class="status-ok">0 丢失 · 事实锚点 100% 守恒</span>'
        if not stats["missing_anchors"]
        else f'<span class="status-warn">缺失 {len(stats["missing_anchors"])} 项：{html.escape(", ".join(stats["missing_anchors"][:6]))}</span>'
    )

    rows_html = build_paragraph_rows(before_text, after_text)
    after_js_str = json.dumps(after_text, ensure_ascii=False)

    genre_labels = {
        "xhs": "小红书图文",
        "video": "短视频口播",
        "wechat": "公众号长文",
        "moments": "微信朋友圈",
    }
    genre_cn = genre_labels.get(stats["genre"], stats["genre"])

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>{html.escape(title)}</title>
<style>
  :root {{
    --bg-a: #f5f7fc;
    --bg-b: #eef3fb;
    --glass: rgba(255, 255, 255, 0.84);
    --border: rgba(99, 122, 168, 0.22);
    --border-strong: rgba(79, 108, 168, 0.34);
    --ink: #1a2233;
    --ink-soft: #54627d;
    --accent: #3b6ef6;
    --accent-soft: rgba(59, 110, 246, 0.10);
    --mint: #12805c;
    --mint-bg: rgba(18, 128, 92, 0.11);
    --rose: #c63653;
    --rose-bg: rgba(198, 54, 83, 0.10);
    --amber: #a86408;
    --amber-bg: rgba(245, 166, 35, 0.16);
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    padding: 32px 24px 64px;
    font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif;
    color: var(--ink);
    background:
      radial-gradient(900px 520px at 8% -5%, rgba(114, 164, 255, 0.20), transparent 60%),
      radial-gradient(760px 460px at 92% 4%, rgba(143, 224, 198, 0.20), transparent 60%),
      linear-gradient(180deg, var(--bg-a), var(--bg-b));
    min-height: 100vh;
    line-height: 1.72;
  }}
  .wrap {{ max-width: 1220px; margin: 0 auto; }}
  .topbar {{
    display: flex; flex-wrap: wrap; align-items: flex-end; justify-content: space-between;
    gap: 16px; margin-bottom: 22px;
  }}
  .brand-tag {{
    display: inline-flex; align-items: center; gap: 8px;
    font-size: 12px; font-weight: 600; letter-spacing: 0.04em;
    color: var(--accent); background: var(--accent-soft);
    padding: 4px 12px; border-radius: 999px; margin-bottom: 10px;
  }}
  h1 {{
    margin: 0; font-size: 28px; font-weight: 700; letter-spacing: -0.02em;
  }}
  .subtitle {{ margin: 6px 0 0; color: var(--ink-soft); font-size: 14px; }}
  .actions {{ display: flex; gap: 10px; align-items: center; }}
  .btn {{
    appearance: none; border: 1px solid var(--border-strong);
    background: var(--glass); backdrop-filter: blur(14px);
    color: var(--ink); font-size: 14px; font-weight: 600;
    padding: 10px 18px; border-radius: 12px; cursor: pointer;
    transition: all .18s ease; box-shadow: 0 4px 14px rgba(32, 54, 98, 0.06);
  }}
  .btn:hover {{ transform: translateY(-1px); border-color: var(--accent); color: var(--accent); }}
  .btn-primary {{
    background: linear-gradient(135deg, #3b6ef6, #5c87ff);
    border-color: transparent; color: #fff;
  }}
  .btn-primary:hover {{ color: #fff; filter: brightness(1.05); }}

  .kpi-grid {{
    display: grid; grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 14px; margin-bottom: 20px;
  }}
  @media (max-width: 860px) {{ .kpi-grid {{ grid-template-columns: repeat(2, 1fr); }} }}
  .kpi {{
    background: var(--glass); backdrop-filter: blur(18px);
    border: 1px solid var(--border); border-radius: 18px;
    padding: 18px 20px; box-shadow: 0 10px 28px rgba(30, 52, 94, 0.05);
  }}
  .kpi-label {{ font-size: 12px; font-weight: 600; color: var(--ink-soft); }}
  .kpi-val {{
    margin-top: 8px; font-size: 28px; font-weight: 800; letter-spacing: -0.02em;
    display: flex; align-items: baseline; gap: 8px;
  }}
  .kpi-arrow {{ font-size: 14px; font-weight: 600; color: var(--mint); background: var(--mint-bg); padding: 2px 8px; border-radius: 999px; }}
  .kpi-sub {{ margin-top: 6px; font-size: 12.5px; color: var(--ink-soft); }}

  .guard-bar {{
    background: var(--glass); backdrop-filter: blur(14px);
    border: 1px solid var(--border); border-radius: 14px;
    padding: 12px 18px; margin-bottom: 20px;
    display: flex; flex-wrap: wrap; gap: 16px; align-items: center; justify-content: space-between;
    font-size: 13.5px;
  }}
  .status-ok {{ color: var(--mint); font-weight: 700; background: var(--mint-bg); padding: 3px 10px; border-radius: 8px; }}
  .status-warn {{ color: var(--amber); font-weight: 700; background: var(--amber-bg); padding: 3px 10px; border-radius: 8px; }}

  .card {{
    background: var(--glass); backdrop-filter: blur(20px);
    border: 1px solid var(--border-strong); border-radius: 20px;
    overflow: hidden; box-shadow: 0 14px 36px rgba(26, 46, 86, 0.07);
  }}
  .card-head {{
    display: flex; align-items: center; justify-content: space-between;
    padding: 16px 22px; border-bottom: 1px solid var(--border);
    background: rgba(248, 250, 255, 0.88);
  }}
  .card-title {{ font-size: 16px; font-weight: 700; }}
  .legend {{ display: flex; gap: 14px; font-size: 12.5px; color: var(--ink-soft); }}
  .dot-del {{ display: inline-block; width: 10px; height: 10px; border-radius: 3px; background: var(--rose-bg); border: 1px solid var(--rose); margin-right: 4px; }}
  .dot-ins {{ display: inline-block; width: 10px; height: 10px; border-radius: 3px; background: var(--mint-bg); border: 1px solid var(--mint); margin-right: 4px; }}

  table.diff-table {{ width: 100%; border-collapse: collapse; table-layout: fixed; }}
  table.diff-table th {{
    text-align: left; font-size: 13px; font-weight: 700; color: var(--ink-soft);
    padding: 12px 18px; background: rgba(240, 244, 252, 0.72);
    border-bottom: 1px solid var(--border-strong);
    border-right: 1px solid var(--border);
  }}
  table.diff-table th:last-child {{ border-right: none; }}
  table.diff-table td {{
    padding: 15px 18px; vertical-align: top; font-size: 14.5px;
    border-bottom: 1px solid var(--border);
    border-right: 1px solid var(--border);
    word-break: break-word;
  }}
  table.diff-table td:last-child {{ border-right: none; }}
  table.diff-table tr:last-child td {{ border-bottom: none; }}
  .col-idx {{ width: 52px; text-align: center; color: var(--ink-soft); font-size: 12.5px; font-weight: 600; background: rgba(246, 248, 253, 0.55); }}
  .row-changed {{ background: rgba(255, 255, 255, 0.75); }}
  .row-same {{ background: rgba(248, 250, 254, 0.42); color: #475569; }}

  del.hl-del {{
    text-decoration: line-through; text-decoration-color: rgba(198, 54, 83, 0.55);
    background: var(--rose-bg); color: var(--rose);
    padding: 1px 2px; border-radius: 4px;
  }}
  ins.hl-ins {{
    text-decoration: none;
    background: var(--mint-bg); color: #0e694b; font-weight: 500;
    padding: 1px 2px; border-radius: 4px;
  }}
  .pill-keep, .pill-edit {{
    display: inline-block; margin-left: 8px; font-size: 11px; font-weight: 600;
    padding: 1px 7px; border-radius: 999px; vertical-align: middle;
  }}
  .pill-keep {{ color: #64748b; background: rgba(100, 116, 139, 0.10); }}
  .pill-edit {{ color: var(--mint); background: var(--mint-bg); }}
  .muted {{ color: #94a3b8; font-style: italic; }}
</style>
</head>
<body>
<div class="wrap">
  <div class="topbar">
    <div>
      <div class="brand-tag">LUNA-HUMANIZE v2.0 · 活人声纹审稿台 · {html.escape(genre_cn)}</div>
      <h1>改前 vs 改后 · 量化复测与逐段对照</h1>
      <p class="subtitle">只动真正出戏的 AI 腔，完整守住你的事实数字、文章骨架和原本说话节奏。</p>
    </div>
    <div class="actions">
      <button class="btn" id="toggleSameBtn" onclick="toggleSame()">只看改动段</button>
      <button class="btn btn-primary" id="copyBtn" onclick="copyClean()">一键复制改后终稿</button>
    </div>
  </div>

  <div class="kpi-grid">
    <div class="kpi">
      <div class="kpi-label">AI 腔指数（越低越像活人）</div>
      <div class="kpi-val">{b['ai_tone_score']} → {a['ai_tone_score']} <span class="kpi-arrow">{stats['score_delta']:+d}</span></div>
      <div class="kpi-sub">三态变化：态 {b['state_code']} → 态 {a['state_code']}</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">硬指纹病灶清零情况</div>
      <div class="kpi-val">{b['total_hard_hits']} → {a['total_hard_hits']} 处</div>
      <div class="kpi-sub">高危病灶：{b['high_severity_hits']} 处 → {a['high_severity_hits']} 处</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">原文声纹保留度</div>
      <div class="kpi-val">{stats['similarity_pct']}%</div>
      <div class="kpi-sub">字数变化：{b_st['cjk_chars']} → {a_st['cjk_chars']} 汉字</div>
    </div>
    <div class="kpi">
      <div class="kpi-label">标点口音变化（破折号 / 分号）</div>
      <div class="kpi-val">{b_st['em_dash_count']}/{b_st['semicolon_count']} → {a_st['em_dash_count']}/{a_st['semicolon_count']}</div>
      <div class="kpi-sub">平均句长：{b_st['avg_sentence_cjk']} → {a_st['avg_sentence_cjk']} 字</div>
    </div>
  </div>

  <div class="guard-bar">
    <div><strong>事实守恒安检：</strong>{missing_html}</div>
    <div style="color:var(--ink-soft)">共锁定 {len(b['fact_anchors'])} 个数字/金额/日期锚点 · 100% 本地自研引擎复测</div>
  </div>

  <div class="card">
    <div class="card-head">
      <div class="card-title">逐段精修对照</div>
      <div class="legend">
        <span><i class="dot-del"></i>删去的机器腔</span>
        <span><i class="dot-ins"></i>换成的活人表达</span>
      </div>
    </div>
    <table class="diff-table">
      <thead>
        <tr>
          <th class="col-idx">#</th>
          <th>改前原稿（AI 腔标红）</th>
          <th>改后活人稿（精修标绿）</th>
        </tr>
      </thead>
      <tbody>
        {rows_html}
      </tbody>
    </table>
  </div>
</div>

<script>
  const CLEAN_TEXT = {after_js_str};
  let onlyChanged = false;
  function toggleSame() {{
    onlyChanged = !onlyChanged;
    document.querySelectorAll('.row-same').forEach(el => {{
      el.style.display = onlyChanged ? 'none' : '';
    }});
    document.getElementById('toggleSameBtn').textContent = onlyChanged ? '显示全部段落' : '只看改动段';
  }}
  function copyClean() {{
    navigator.clipboard.writeText(CLEAN_TEXT).then(() => {{
      const btn = document.getElementById('copyBtn');
      btn.textContent = '✅ 已复制终稿';
      setTimeout(() => btn.textContent = '一键复制改后终稿', 2000);
    }});
  }}
</script>
</body>
</html>
"""


def main() -> None:
    parser = argparse.ArgumentParser(description="luna-humanize v2.0 改后复测与对照报告生成器")
    parser.add_argument("before_file", help="改前原稿文件路径")
    parser.add_argument("after_file", help="改后终稿文件路径")
    parser.add_argument(
        "--genre",
        choices=["auto", "xhs", "video", "wechat", "moments"],
        default="auto",
        help="体裁模式",
    )
    parser.add_argument("--format", choices=["md", "html", "json"], default="md", help="输出格式")
    parser.add_argument("--out", help="输出文件路径")
    parser.add_argument("--title", default="luna-humanize v2.0 左右对照审稿台", help="HTML 页面标题")
    args = parser.parse_args()

    before_text = Path(args.before_file).read_text(encoding="utf-8")
    after_text = Path(args.after_file).read_text(encoding="utf-8")

    stats = compute_diff_stats(before_text, after_text, genre=args.genre)
    if args.format == "json":
        output = json.dumps(stats, ensure_ascii=False, indent=2)
    elif args.format == "html":
        output = render_html_diff(before_text, after_text, stats, title=args.title)
    else:
        output = render_markdown_diff(stats)

    if args.out:
        Path(args.out).write_text(output, encoding="utf-8")
    else:
        print(output)


if __name__ == "__main__":
    main()
