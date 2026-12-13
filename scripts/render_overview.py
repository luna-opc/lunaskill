#!/usr/bin/env python3
"""lunaskill 全景地图高清渲染器（零依赖）。

一键生成两张高清 PNG 架构全景图：
  1. docs/assets/lunaskill-overview-16x9.png (1920x1080) — GitHub README 首页 + 横屏视频展示
  2. docs/assets/lunaskill-overview-3x4.png  (1200x1600) — 小红书 / 朋友圈竖版海报
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "docs" / "assets"

CHROME_CANDIDATES = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    shutil.which("google-chrome") or "",
    shutil.which("chromium") or "",
]


def find_chrome() -> str:
    for c in CHROME_CANDIDATES:
        if c and os.path.isfile(c):
            return c
    raise RuntimeError("未检测到本机 Chrome/Chromium")


SECTIONS = [
    {
        "badge": "01 · 核心变现",
        "title": "直接搞钱与成交",
        "count": "7 个满配",
        "accent": "#B45309",
        "bg": "#FFFBEB",
        "border": "#FDE68A",
        "items": [
            ("商业模式体检", "5层消解 + Python无付费一票否决", "脚本"),
            ("成交诊断", "15组高客单嫌贵/沉默破冰话术", "弹药"),
            ("选品与定价", "10大行业Offer改造 + 3档梯队", "弹药"),
            ("客户为什么买", "10组功能卖点→掏钱场景翻译", "弹药"),
            ("IP定位入门卡", "12组换人测试 + 35字主页简介", "弹药"),
            ("新人自媒体起步", "30天逐周检查表 + 10大死坑", "弹药"),
            ("执行力诊断", "6种卡点反问 + 15分钟破冰菜单", "弹药"),
        ],
    },
    {
        "badge": "02 · 老板直接出活",
        "title": "获客与出成品王牌",
        "count": "5 个硬工具",
        "accent": "#1D4ED8",
        "bg": "#EFF6FF",
        "border": "#BFDBFE",
        "items": [
            ("GEO AI搜索获客", "让豆包/DeepSeek/Kimi推荐你家产品", "2026热词"),
            ("一鱼多吃改写", "一段语音出小红书/口播/朋友圈/公众号", "弹药"),
            ("获客短视频脚本", "6套老板模板，直出60秒带留资口播", "弹药"),
            ("图文卡片工作室", "5套爆款模板 + 一键批量出3:4组图", "脚本"),
            ("公众号1秒排版", "5套内联风格 + 浏览器一键复制不散版", "脚本"),
        ],
    },
    {
        "badge": "03 · 流量与风控",
        "title": "爆款内容与排雷",
        "count": "8 个实战",
        "accent": "#047857",
        "bg": "#ECFDF5",
        "border": "#A7F3D0",
        "items": [
            ("对标筛选", "5重过滤 + 15维颗粒度表防盲抄", "弹药"),
            ("小红书标题", "50条编号公式 + 20字硬限制", "弹药"),
            ("短视频开头", "质量闸门 + 18种前3秒留人钩子", "弹药"),
            ("逐字稿留存体检", "8大流失病灶，找出哪秒划走", "弹药"),
            ("去AI味（基础版）", "24条中文AI指纹 + 4平台防误伤", "弹药"),
            ("发布排雷", "三平台红线 + 30组改法 + 三行贴片", "弹药"),
            ("想法工作台", "3轮短问答把吐槽变能发选题", ""),
            ("长内容切片", "直播/长文切3~5条短视频脚本", ""),
        ],
    },
    {
        "badge": "04 · 记忆与决策",
        "title": "底座与顾问参谋",
        "count": "6 个底座",
        "accent": "#4338CA",
        "bg": "#EEF2FF",
        "border": "#C7D2FE",
        "items": [
            ("总入口 /luna", "不甩菜单无缝带路 + 国内自动查更新", "入口"),
            ("Luna教练", "贴2段旧文建本地档案 + 已否决病历", "记忆"),
            ("存档与续上", "跨会话存进度 + 一键合成一页简报", ""),
            ("个人知识库", "零代码整理本地乱文件夹 + 4句指令", ""),
            ("目标审计卡", "30天可验收目标 + 3条不做清单", ""),
            ("多视角圆桌讨论", "3~4专家交锋 + 强制反对派戳盲区", ""),
        ],
    },
]


def render_items_html(items: list, accent: str, compact: bool = False) -> str:
    rows = []
    for name, desc, tag in items:
        tag_html = (
            f'<span class="pill" style="color:{accent};border-color:{accent}33;background:{accent}12;">{tag}</span>'
            if tag
            else ""
        )
        rows.append(
            f"""<div class="item {'compact' if compact else ''}">
              <div class="item-top"><span class="item-name">{name}</span>{tag_html}</div>
              <div class="item-desc">{desc}</div>
            </div>"""
        )
    return "\n".join(rows)


def build_html_16x9() -> str:
    cards = []
    for sec in SECTIONS:
        cards.append(
            f"""<div class="panel" style="border-color:{sec['border']};">
              <div class="panel-head" style="background:{sec['bg']};border-bottom:1px solid {sec['border']};">
                <div>
                  <div class="sec-badge" style="color:{sec['accent']};">{sec['badge']}</div>
                  <div class="sec-title">{sec['title']}</div>
                </div>
                <div class="sec-count" style="background:{sec['accent']};">{sec['count']}</div>
              </div>
              <div class="panel-body">
                {render_items_html(sec['items'], sec['accent'], compact=False)}
              </div>
            </div>"""
        )
    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8" /><style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: 1920px; height: 1080px; overflow: hidden;
    background: linear-gradient(135deg, #F8FAFC 0%, #EEF2F6 100%);
    font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif;
    color: #0F172A;
    padding: 40px 48px 34px;
    display: flex; flex-direction: column; justify-content: space-between;
  }}
  .header {{
    display: flex; align-items: flex-end; justify-content: space-between;
    padding-bottom: 22px; border-bottom: 2px solid #E2E8F0;
  }}
  .brand-kicker {{
    font-size: 18px; font-weight: 700; color: #2563EB; letter-spacing: 1.5px; text-transform: uppercase; margin-bottom: 6px;
  }}
  .brand-title {{ font-size: 42px; font-weight: 900; letter-spacing: -0.5px; color: #0F172A; }}
  .brand-sub {{ font-size: 20px; color: #475569; margin-top: 6px; font-weight: 500; }}
  .stats {{ display: flex; gap: 14px; }}
  .stat {{
    background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 14px;
    padding: 12px 20px; text-align: center; box-shadow: 0 4px 14px rgba(15,23,42,0.04);
  }}
  .stat-num {{ font-size: 28px; font-weight: 900; color: #0F172A; line-height: 1.1; }}
  .stat-num.amber {{ color: #B45309; }}
  .stat-num.blue {{ color: #1D4ED8; }}
  .stat-label {{ font-size: 14px; color: #64748B; margin-top: 4px; font-weight: 600; }}
  .grid {{
    display: grid; grid-template-columns: repeat(4, 1fr); gap: 20px;
    flex: 1; margin: 22px 0;
  }}
  .panel {{
    background: #FFFFFF; border: 1.5px solid #E2E8F0; border-radius: 20px;
    display: flex; flex-direction: column; overflow: hidden;
    box-shadow: 0 10px 28px rgba(15,23,42,0.05);
  }}
  .panel-head {{
    padding: 18px 20px; display: flex; align-items: center; justify-content: space-between;
  }}
  .sec-badge {{ font-size: 13px; font-weight: 800; letter-spacing: 0.5px; }}
  .sec-title {{ font-size: 23px; font-weight: 800; color: #0F172A; margin-top: 2px; }}
  .sec-count {{
    color: #FFFFFF; font-size: 13px; font-weight: 700; padding: 5px 12px; border-radius: 999px; white-space: nowrap;
  }}
  .panel-body {{
    padding: 14px 18px 16px; display: flex; flex-direction: column; gap: 10px; flex: 1; justify-content: space-between;
  }}
  .item {{
    padding: 8px 10px; border-radius: 10px; background: #F8FAFC; border: 1px solid #F1F5F9;
  }}
  .item-top {{ display: flex; align-items: center; justify-content: space-between; gap: 6px; }}
  .item-name {{ font-size: 17px; font-weight: 800; color: #0F172A; }}
  .pill {{
    font-size: 11px; font-weight: 700; padding: 2px 8px; border-radius: 999px; border: 1px solid; white-space: nowrap;
  }}
  .item-desc {{ font-size: 13.5px; color: #475569; margin-top: 3px; line-height: 1.35; font-weight: 500; }}
  .footer {{
    display: flex; align-items: center; justify-content: space-between;
    background: #0F172A; color: #F8FAFC; padding: 14px 24px; border-radius: 14px;
    font-size: 16px; font-weight: 600;
  }}
  .cmd {{
    font-family: Menlo, Consolas, monospace; background: rgba(255,255,255,0.12);
    color: #FDE68A; padding: 5px 14px; border-radius: 8px; font-size: 15px;
  }}
  .hosts {{ color: #CBD5E1; font-size: 15px; }}
</style></head><body>
  <div class="header">
    <div>
      <div class="brand-kicker">OPEN-SOURCE AI GROWTH TOOLKIT · V2.2</div>
      <div class="brand-title">lunaskill · 面向老板与一人公司的开源搞钱与 AI 获客地图</div>
      <div class="brand-sub">装上就能算账、定价、谈单、抢 AI 搜索与批量出成品 · 全部本地秒响应 · 零爹味说教</div>
    </div>
    <div class="stats">
      <div class="stat"><div class="stat-num amber">26</div><div class="stat-label">免费开源 Skill</div></div>
      <div class="stat"><div class="stat-num blue">16</div><div class="stat-label">套实战弹药库</div></div>
      <div class="stat"><div class="stat-num">3</div><div class="stat-label">零依赖真脚本</div></div>
    </div>
  </div>
  <div class="grid">{''.join(cards)}</div>
  <div class="footer">
    <div>开源地址：github.com/luna-opc/lunaskill</div>
    <div class="cmd">npx -y skills add luna-opc/lunaskill -g --all</div>
    <div class="hosts">支持 WorkBuddy · Claude Code · Codex · 豆包</div>
  </div>
</body></html>"""


def build_html_3x4() -> str:
    cards = []
    for sec in SECTIONS:
        cards.append(
            f"""<div class="panel" style="border-color:{sec['border']};">
              <div class="panel-head" style="background:{sec['bg']};border-bottom:1px solid {sec['border']};">
                <div class="sec-left">
                  <span class="sec-badge" style="color:{sec['accent']};">{sec['badge']}</span>
                  <span class="sec-title">{sec['title']}</span>
                </div>
                <span class="sec-count" style="background:{sec['accent']};">{sec['count']}</span>
              </div>
              <div class="panel-grid">
                {render_items_html(sec['items'], sec['accent'], compact=True)}
              </div>
            </div>"""
        )
    return f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8" /><style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: 1200px; height: 1600px; overflow: hidden;
    background: linear-gradient(160deg, #F8FAFC 0%, #E8EEF5 100%);
    font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif;
    color: #0F172A;
    padding: 26px 34px 24px;
    display: flex; flex-direction: column; justify-content: space-between;
  }}
  .header {{
    display: flex; align-items: center; justify-content: space-between;
    padding-bottom: 12px; border-bottom: 2px solid #DCE3EC;
  }}
  .kicker {{ font-size: 15px; font-weight: 800; color: #2563EB; letter-spacing: 1px; }}
  .title {{ font-size: 35px; font-weight: 900; margin-top: 2px; letter-spacing: -0.5px; }}
  .sub {{ font-size: 16px; color: #475569; margin-top: 4px; font-weight: 500; }}
  .badges {{ display: flex; gap: 10px; }}
  .b {{
    background: #FFFFFF; border: 1px solid #DCE3EC; border-radius: 12px;
    padding: 8px 14px; text-align: center;
  }}
  .bn {{ font-size: 24px; font-weight: 900; color: #0F172A; line-height: 1.1; }}
  .bn.amber {{ color: #B45309; }}
  .bn.blue {{ color: #1D4ED8; }}
  .bl {{ font-size: 12px; color: #64748B; font-weight: 600; margin-top: 2px; }}
  .stack {{
    display: flex; flex-direction: column; gap: 10px; flex: 1; margin: 12px 0; justify-content: space-between;
  }}
  .panel {{
    background: #FFFFFF; border: 1.5px solid #E2E8F0; border-radius: 16px; overflow: hidden;
    box-shadow: 0 6px 18px rgba(15,23,42,0.05);
  }}
  .panel-head {{
    padding: 9px 16px; display: flex; align-items: center; justify-content: space-between;
  }}
  .sec-left {{ display: flex; align-items: baseline; gap: 10px; }}
  .sec-badge {{ font-size: 13px; font-weight: 800; }}
  .sec-title {{ font-size: 20px; font-weight: 900; color: #0F172A; }}
  .sec-count {{ color: #fff; font-size: 12px; font-weight: 700; padding: 3px 10px; border-radius: 999px; }}
  .panel-grid {{
    padding: 9px 14px 10px; display: grid; grid-template-columns: repeat(2, 1fr); gap: 7px 10px;
  }}
  .item.compact {{
    padding: 6px 10px; border-radius: 9px; background: #F8FAFC; border: 1px solid #F1F5F9;
  }}
  .item-top {{ display: flex; align-items: center; justify-content: space-between; gap: 6px; }}
  .item-name {{ font-size: 16px; font-weight: 800; color: #0F172A; }}
  .pill {{
    font-size: 10.5px; font-weight: 700; padding: 1.5px 7px; border-radius: 999px; border: 1px solid; white-space: nowrap;
  }}
  .item-desc {{ font-size: 13px; color: #475569; margin-top: 2px; line-height: 1.25; font-weight: 500; }}
  .footer {{
    background: #0F172A; color: #F8FAFC; padding: 12px 20px; border-radius: 12px;
    display: flex; align-items: center; justify-content: space-between;
  }}
  .f-left {{ font-size: 17px; font-weight: 700; }}
  .f-sub {{ font-size: 13.5px; color: #CBD5E1; margin-top: 3px; font-weight: 500; }}
  .cmd {{
    font-family: Menlo, Consolas, monospace; background: rgba(255,255,255,0.12);
    color: #FDE68A; padding: 8px 14px; border-radius: 8px; font-size: 14px; font-weight: 600;
  }}
</style></head><body>
  <div class="header">
    <div>
      <div class="kicker">LUNASKILL V2.2 · 全部免费开源</div>
      <div class="title">一图看懂：26 个搞钱与 AI 获客 Skill</div>
      <div class="sub">适合有产品/服务的老板 & 一人公司 · 装上直接出活 · 本地秒响应</div>
    </div>
    <div class="badges">
      <div class="b"><div class="bn amber">26</div><div class="bl">实战Skill</div></div>
      <div class="b"><div class="bn blue">16</div><div class="bl">弹药库</div></div>
      <div class="b"><div class="bn">3</div><div class="bl">真脚本</div></div>
    </div>
  </div>
  <div class="stack">{''.join(cards)}</div>
  <div class="footer">
    <div>
      <div class="f-left">GitHub 开源：github.com/luna-opc/lunaskill</div>
      <div class="f-sub">支持 WorkBuddy · Claude Code · Codex · 豆包 · 永久免费开源</div>
    </div>
    <div class="cmd">npx -y skills add luna-opc/lunaskill -g --all</div>
  </div>
</body></html>"""


def render_png(chrome: str, html_str: str, width: int, height: int, out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", suffix=".html", encoding="utf-8", delete=False) as tf:
        tf.write(html_str)
        tmp_html = tf.name
    tmp_profile = tempfile.mkdtemp(prefix="lunaskill_overview_")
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
            f"--window-size={width},{height}",
            "--force-device-scale-factor=1",
            f"--screenshot={out_path}",
            f"file://{tmp_html}",
        ]
        proc = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=60)
        if proc.returncode != 0 or not out_path.is_file():
            raise RuntimeError(f"渲染失败：{out_path}")
    finally:
        try:
            os.remove(tmp_html)
        except OSError:
            pass
        shutil.rmtree(tmp_profile, ignore_errors=True)


def main() -> None:
    chrome = find_chrome()
    out_16x9 = ASSETS / "lunaskill-overview-16x9.png"
    out_3x4 = ASSETS / "lunaskill-overview-3x4.png"
    render_png(chrome, build_html_16x9(), 1920, 1080, out_16x9)
    print(f"✅ 横版全景图（16:9）：{out_16x9} ({out_16x9.stat().st_size // 1024} KB)")
    render_png(chrome, build_html_3x4(), 1200, 1600, out_3x4)
    print(f"✅ 竖版海报图（3:4）：{out_3x4} ({out_3x4.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"❌ {exc}", file=sys.stderr)
        sys.exit(1)
