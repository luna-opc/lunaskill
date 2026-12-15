#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
luna-humanize v2.0 · 零依赖中文 AI 写作指纹量化扫描引擎（100% 自研）

核心能力：
1. 按 Luna 自建 A01~A24 指纹体系，精准定位可确定性识别的硬病灶（行号 + 原句 + 编号 + 建议）。
2. 内置四平台体裁防误伤闸门（xhs / video / wechat / moments），严防把正常活人表达误判为 AI 味。
3. 计算风格与节奏仪表盘（净汉字数、句长分布、节拍器检测、破折号/分号/顿号三连密度）。
4. 提取事实锚点清单（数字/金额/日期/百分比），供改后复测脚本校验「信息守恒，零篡改」。
5. 自动抽取语义复核候选（车轱辘同义反复、万物皆三、结尾升华），辅助模型精准聚焦、不盲改。

用法：
  python3 scan_tone.py article.md --genre wechat --json > before.json
  python3 scan_tone.py article.md --genre xhs
  cat article.md | python3 scan_tone.py --stdin --genre auto
"""

import argparse
import json
import math
import re
import statistics
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

# ---------------- 1. 规则定义（基于 Luna 自建 A01~A24 体系） ----------------

# 每条规则: (code, name, tier, severity, pattern, advice, ignore_genres)
# tier: "hard" (直接可改硬病灶) | "context" (需结合上下文确认)
# severity: "high" | "medium" | "low"
HARD_RULES: List[Tuple[str, str, str, str, str, str, Tuple[str, ...]]] = [
    (
        "A01", "互联网公文黑话", "hard", "high",
        r"(?:赋能|抓手|商业闭环|内容闭环|流量闭环|颗粒度|生态位|心智占领|底层逻辑|方法论沉淀|价值势能|全链路)",
        "换成大白话具体动作，比如把「赋能/闭环」说成「帮客户省事/让加进来的人愿意买单」。",
        ()
    ),
    (
        "A02", "抽象万能动词", "context", "medium",
        r"(?:助力|撬动|实现跃迁|实现跨越|全面重构|深度赋能|打造核心竞争力|构建完整体系)",
        "换成具体动词，说清到底省了多少时间、多赚了多少钱或少了哪一步麻烦。",
        ()
    ),
    (
        "A03", "空洞形容词过载", "hard", "high",
        r"(?:极其震撼|深度剖析|颠覆认知|彻底打通|前所未有|淋漓尽致|重磅来袭|一针见血地指出)",
        "删掉夸张形容词，直接补一句真实发生过的数字、动作或结果。",
        ()
    ),
    (
        "A04", "翻译腔与冗余话题壳", "hard", "medium",
        r"(?:在一个[^，。！？\n]{2,14}的背景下|它允许你|这允许你|对于[^，。！？\n]{2,12}来说[，,]|就[^，。！？\n]{2,12}而言[，,]|当[^，。！？\n]{3,18}(?<!的时候)时[，,])",
        "去掉「对于…来说 / 当…时 / 在…背景下」外壳，直接把主语放前面说人话。",
        ()
    ),
    (
        "A05", "书面半文言套词", "hard", "high",
        r"(?:诚然[，,]|毋庸置疑|不言而喻|亟待|亦然|可见一斑|无疑是)",
        "日常分享/口播别用文言书面词，换成「确实 / 肯定 / 最该先改的」。",
        ()
    ),
    (
        "A06", "「不是X，而是Y」翻案腔", "hard", "high",
        r"(?:从来不是|根本不是|绝不是|不是|并非|与其说)[^，。！？\n]{1,22}[，,]?(?:而是|不如说)",
        "直接正面下判断，砍掉前面虚构的靶子（除非读者真的常犯这个误区）。",
        ()
    ),
    (
        "A07", "强行抬高/预告结论冒号", "hard", "medium",
        r"(?:——\s*(?:这才是|本质上|说白了|恰恰是)|(?:一句话总结|核心在于|关键在于|原因如下|结论是|本质上是)[：:])",
        "删掉预告标签直接说内容；破折号硬抬高度的直接拆成两句短句。",
        ()
    ),
    (
        "A08", "假客观平衡句", "context", "medium",
        r"(?:一方面[^。！？\n]{3,30}另一方面|既要[^，。！？\n]{2,16}[，,]?又要)",
        "别各打五十大板，给出你真实的取舍立场和优先级。",
        ()
    ),
    (
        "A09", "阶梯套娃递进", "context", "medium",
        r"不仅[^，。！？\n]{2,22}[，,]?(?:而且|还)[^，。！？\n]{2,22}[，,]?更重要的是",
        "拆成平实的短句，别像高中议论文一样硬搭三层阶梯。",
        ()
    ),
    (
        "A11", "宏观时代起手式", "hard", "high",
        r"(?:随着[^，。！？\n]{2,14}的(?:飞速|快速|不断|蓬勃)发展|在当今(?:这个)?时代|在这个信息爆炸的|越来越多的人(?:开始|发现|意识到))",
        "砍掉宏大背景铺垫，直接从你最近亲历的一件具体小事切入。",
        ()
    ),
    (
        "A13", "假逻辑连接词开段", "hard", "high",
        r"(?:^|\n)\s*(?:值得注意的是|不可否认的是|与此同时|综上所述|由此可见|总而言之|换言之|不仅如此)[，,：:]?",
        "删掉公文过渡词，直接说这一段的新事实或新观点。",
        ()
    ),
    (
        "A15", "机械 Emoji+加粗套壳列表", "hard", "high",
        r"(?:^|\n)\s*[\U0001F300-\U0001FAFF\u2600-\u27BF]\s*\*\*[^*\n]{2,10}\*\*\s*[：:]",
        "去掉统一模板的「Emoji+四字加粗+冒号」，改成自然段落或清爽短句。",
        ()
    ),
    (
        "A16", "替读者装傻再纠正", "hard", "high",
        r"(?:你是不是以为[^？?\n]{2,24}[？?]|你以为[^，。！？\n]{2,20}[，,]?(?:其实|大错特错)|大错特错[！!])",
        "别居高临下教训读者，改成「我以前也踩过这个坑，后来发现…」。",
        ()
    ),
    (
        "A17", "塑料真实感情绪细节", "hard", "high",
        r"(?:凌晨\s*[234]\s*点\s*\d{1,2}\s*分|凉透的咖啡|咖啡早已凉透|盯着屏幕眼眶湿润|突然热泪盈眶|窗外(?:的城市)?灯火通明)",
        "删掉 AI 高频剧本细节，换成你真实发生过的朴素画面。",
        ()
    ),
    (
        "A18", "万能虚构路人案例", "hard", "high",
        r"(?:我有个朋友小[王李张陈刘赵]|某\s*95\s*后宝妈|一位三线城市(?:实体店)?老板)",
        "绝不编造虚构路人，改成真实经历或直接留空 `[补一句你真实聊过的案例]`。",
        ()
    ),
    (
        "A19", "居高临下说教反问", "hard", "medium",
        r"(?:醒醒吧[！!]?|别再傻傻地|你必须明白|你仔细想想[，,]?是不是这个道理)",
        "收起爹味说教，平视读者讲利害和做法。",
        ("video",)  # 口播里偶尔带情绪口头禅需人工复核，不直接一刀切
    ),
    (
        "A20", "假神秘与夸大比例", "hard", "high",
        r"(?:99%的人都不知道|大多数人一辈子都想不明白|冒着被同行(?:骂|喷)的风险)",
        "去掉营销号浮夸话术，直接说清楚「身边好几个做这行的朋友都踩过」。",
        ()
    ),
    (
        "A21", "空洞鸡汤宏大升华", "hard", "high",
        r"(?:更是一场修行|让我们一起拥抱变化|未来可期|星辰大海|在喧嚣中守住初心|双向奔赴)",
        "砍掉空洞升华结尾，落回一个读者今天花 10 分钟就能做的最小动作。",
        ()
    ),
    (
        "A22", "100% 绝对神谕断言", "context", "medium",
        r"(?:绝无例外|必将翻倍|毫无悬念|100%\s*(?:成功|有效|成交|爆单))",
        "加上真实边界条件（比如适用人群、前提条件），活人说话留有余地。",
        ()
    ),
]

# 明确受保护、严禁误判为 AI 味的模式（仅记录保护计数，绝不计入扣分）
PROTECTED_PATTERNS = [
    ("序数小标题", r"(?:^|\n)\s*#{1,6}\s*[一二三四五六七八九十\d]+[、.．]"),
    ("自然设问句", r"[^。！？\n]{4,35}[？?]"),
]

# ---------------- 2. 文本清洗与分句工具 ----------------

CJK_RE = re.compile(r"[\u4e00-\u9fff]")
FACT_ANCHOR_RE = re.compile(
    r"(?:¥|￥|\$)?\d+(?:[.,]\d+)?(?:\s*(?:%|％|万|亿|千|百|元|块|天|小时|分钟|秒|次|单|人|篇|条|倍|年|月|日))?"
)


def strip_non_prose_lines(raw_text: str) -> Tuple[str, List[Tuple[int, str]]]:
    """剥离 YAML frontmatter 和代码块，同时保留 1-based 原始行号。"""
    lines = raw_text.splitlines()
    prose_lines: List[Tuple[int, str]] = []
    in_code = False
    in_frontmatter = False

    for idx, line in enumerate(lines, start=1):
        stripped = line.strip()
        if idx == 1 and stripped == "---":
            in_frontmatter = True
            continue
        if in_frontmatter:
            if stripped == "---":
                in_frontmatter = False
            continue
        if stripped.startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            continue
        # 移除行内代码与 URL，避免误报标点
        cleaned = re.sub(r"`[^`]+`", "", line)
        cleaned = re.sub(r"https?://\S+", "", cleaned)
        prose_lines.append((idx, cleaned))

    prose_text = "\n".join(text for _, text in prose_lines)
    return prose_text, prose_lines


def detect_genre(prose_text: str, char_count: int) -> str:
    """启发式自动识别体裁：xhs / video / wechat / moments。"""
    has_headings = bool(re.search(r"(?:^|\n)\s*#{1,3}\s+\S", prose_text))
    has_hashtags = bool(re.search(r"#[^#\s]{2,16}", prose_text))
    spoken_cues = len(re.findall(r"(?:你想啊|说真的|听我一句|姐妹们|家人们|大家好|今天聊一个)", prose_text))

    if spoken_cues >= 2:
        return "video"
    if char_count >= 1100 or has_headings:
        return "wechat"
    if has_hashtags or (300 <= char_count < 1100 and prose_text.count("\n") >= 8):
        return "xhs"
    return "moments"


def split_sentences(prose_text: str) -> List[str]:
    """按中文句末标点切分有效正文句子（跳过 Markdown 标题行）。"""
    sentences: List[str] = []
    for line in prose_text.splitlines():
        s = line.strip()
        if not s or s.startswith("#") or s.startswith("|") or re.match(r"^[-*]{3,}$", s):
            continue
        # 去掉列表前缀
        s = re.sub(r"^(?:[-*+•]|\d+[.)、])\s*", "", s)
        parts = re.split(r"[。！？!?]+", s)
        for p in parts:
            p = p.strip(" 「」『』\"'（）()")
            if len(CJK_RE.findall(p)) >= 4:
                sentences.append(p)
    return sentences


def extract_paragraphs(prose_lines: List[Tuple[int, str]]) -> List[Dict[str, Any]]:
    """按空行合并段落并保留起止行号。"""
    paras: List[Dict[str, Any]] = []
    buf: List[Tuple[int, str]] = []
    for ln, txt in prose_lines:
        if txt.strip():
            buf.append((ln, txt.strip()))
        else:
            if buf:
                text = " ".join(t for _, t in buf)
                paras.append({
                    "start_line": buf[0][0],
                    "end_line": buf[-1][0],
                    "text": text,
                    "cjk_len": len(CJK_RE.findall(text)),
                })
                buf = []
    if buf:
        text = " ".join(t for _, t in buf)
        paras.append({
            "start_line": buf[0][0],
            "end_line": buf[-1][0],
            "text": text,
            "cjk_len": len(CJK_RE.findall(text)),
        })
    return paras


def find_line_for_offset(prose_lines: List[Tuple[int, str]], offset: int) -> Tuple[int, str]:
    """根据拼接文本中的字符偏移量定位原始行号与所在行文本。"""
    cursor = 0
    for ln, txt in prose_lines:
        end = cursor + len(txt) + 1  # +1 for '\n'
        if offset < end:
            return ln, txt.strip()
        cursor = end
    return (prose_lines[-1][0], prose_lines[-1][1].strip()) if prose_lines else (1, "")


# ---------------- 3. 核心扫描逻辑 ----------------

def scan_document(raw_text: str, genre: str = "auto") -> Dict[str, Any]:
    prose_text, prose_lines = strip_non_prose_lines(raw_text)
    cjk_count = len(CJK_RE.findall(prose_text))
    k_factor = max(cjk_count / 1000.0, 0.1)

    resolved_genre = detect_genre(prose_text, cjk_count) if genre == "auto" else genre
    sentences = split_sentences(prose_text)
    paragraphs = extract_paragraphs(prose_lines)

    # 1) 硬指纹精确扫描
    hits: List[Dict[str, Any]] = []
    rule_summary: Dict[str, Dict[str, Any]] = {}

    for code, name, tier, severity, pattern, advice, ignore_genres in HARD_RULES:
        if resolved_genre in ignore_genres:
            continue
        matches = list(re.finditer(pattern, prose_text))
        if not matches:
            continue
        rule_summary[code] = {
            "code": code,
            "name": name,
            "tier": tier,
            "severity": severity,
            "count": len(matches),
            "per_1k": round(len(matches) / k_factor, 2),
            "advice": advice,
        }
        for m in matches:
            raw_match = m.group(0)
            lead_ws = len(raw_match) - len(raw_match.lstrip())
            ln, line_text = find_line_for_offset(prose_lines, m.start() + lead_ws)
            hits.append({
                "code": code,
                "name": name,
                "tier": tier,
                "severity": severity,
                "line": ln,
                "matched": raw_match.strip(),
                "context": line_text[:120] + ("…" if len(line_text) > 120 else ""),
                "advice": advice,
            })

    # 按行号排序，方便顺序阅读
    hits.sort(key=lambda x: (x["line"], x["code"]))

    # 2) 风格与节奏仪表盘
    sent_lengths = [len(CJK_RE.findall(s)) for s in sentences]
    avg_len = round(statistics.mean(sent_lengths), 1) if sent_lengths else 0.0
    std_len = round(statistics.stdev(sent_lengths), 1) if len(sent_lengths) >= 2 else 0.0
    short_ratio = round(sum(1 for x in sent_lengths if x <= 12) / len(sent_lengths), 2) if sent_lengths else 0.0
    long_sentences = [s for s in sentences if len(CJK_RE.findall(s)) >= 40]

    # A10 节拍器检测：连续 4 句长度极度均匀且都在中档（14~32字）
    metronome_runs: List[Dict[str, Any]] = []
    if len(sent_lengths) >= 4:
        i = 0
        while i <= len(sent_lengths) - 4:
            window = sent_lengths[i:i + 4]
            mean_w = statistics.mean(window)
            if 14 <= mean_w <= 34:
                cv = statistics.stdev(window) / mean_w if mean_w else 1.0
                if cv < 0.14:
                    metronome_runs.append({
                        "code": "A10",
                        "lengths": window,
                        "sample": "。".join(sentences[i:i + 4])[:110] + "…",
                    })
                    i += 4
                    continue
            i += 1

    # 标点与模型口音指纹（仅观测提示，不盲删）
    em_dash_count = prose_text.count("——")
    semicolon_count = prose_text.count("；") + prose_text.count(";")
    dunhao_triple_count = len(re.findall(
        r"[^，。！？；：、\n]{1,12}、[^，。！？；：、\n]{1,12}、[^，。！？；：、\n]{1,12}",
        prose_text,
    ))
    question_count = prose_text.count("？") + prose_text.count("?")

    style_telemetry = {
        "cjk_chars": cjk_count,
        "paragraphs": len(paragraphs),
        "sentences": len(sentences),
        "avg_sentence_cjk": avg_len,
        "std_sentence_cjk": std_len,
        "short_sentence_ratio": short_ratio,
        "long_sentence_count": len(long_sentences),
        "metronome_runs_A10": len(metronome_runs),
        "em_dash_count": em_dash_count,
        "em_dash_per_1k": round(em_dash_count / k_factor, 2),
        "semicolon_count": semicolon_count,
        "semicolon_per_1k": round(semicolon_count / k_factor, 2),
        "dunhao_triple_count": dunhao_triple_count,
        "question_count": question_count,
        "model_accent_hints": [],
    }

    if style_telemetry["em_dash_per_1k"] >= 2.5 and em_dash_count >= 2:
        style_telemetry["model_accent_hints"].append(
            f"破折号密度偏高（{em_dash_count} 处，{style_telemetry['em_dash_per_1k']}/千字），偏典型 Claude 书面腔，建议把非必要的解释型破折号改成句号或逗号。"
        )
    if style_telemetry["semicolon_per_1k"] >= 2.5 and semicolon_count >= 2:
        style_telemetry["model_accent_hints"].append(
            f"分号密度偏高（{semicolon_count} 处，{style_telemetry['semicolon_per_1k']}/千字），偏典型 GPT 并列腔，建议把长分号句拆成自然短句。"
        )
    if resolved_genre == "video" and len(long_sentences) >= 2:
        style_telemetry["model_accent_hints"].append(
            f"口播稿里有 {len(long_sentences)} 句超 40 字长句，念起来容易一口气喘不上来，建议拆短。"
        )

    # 3) 语义复核候选队列（把需要模型动脑子判的段落精准挑出来）
    semantic_candidates: List[Dict[str, Any]] = []

    # A12 万物皆三检测
    for p in paragraphs:
        if re.search(r"(?:三大|三个维度|三条铁律|三个核心|三步走|一是[^。]+二是[^。]+三是)", p["text"]):
            semantic_candidates.append({
                "code": "A12",
                "type": "疑似万物皆三凑数",
                "line": p["start_line"],
                "excerpt": p["text"][:120],
                "check_question": "核查这 3 点是否真有 3 个独立意思，还是硬把 2 点拆成 3 点凑齐？",
            })

    # A23 车轱辘同义反复检测（同段内相邻两句汉字 2-gram 重合度偏高）
    for p in paragraphs:
        p_sents = [s.strip() for s in re.split(r"[。！？!?]+", p["text"]) if len(CJK_RE.findall(s)) >= 8]
        for a, b in zip(p_sents, p_sents[1:]):
            bg_a = {a[i:i + 2] for i in range(len(a) - 1) if CJK_RE.match(a[i]) and CJK_RE.match(a[i + 1])}
            bg_b = {b[i:i + 2] for i in range(len(b) - 1) if CJK_RE.match(b[i]) and CJK_RE.match(b[i + 1])}
            if bg_a and bg_b:
                jaccard = len(bg_a & bg_b) / len(bg_a | bg_b)
                if jaccard >= 0.32:
                    semantic_candidates.append({
                        "code": "A23",
                        "type": "疑似车轱辘同义反复",
                        "line": p["start_line"],
                        "excerpt": f"{a}。{b}"[:130],
                        "check_question": "判断这两句是不是换个说法重复同一层意思；如果是，合并成一句。",
                    })
                    break

    # 结尾段必查 A21 升华
    if paragraphs:
        last_p = paragraphs[-1]
        if last_p["cjk_len"] >= 20:
            semantic_candidates.append({
                "code": "A21/收尾复核",
                "type": "结尾段自然度检查",
                "line": last_p["start_line"],
                "excerpt": last_p["text"][:130],
                "check_question": "检查结尾是落地的真实动作/收尾，还是空转的宏大总结与鸡汤升华？",
            })

    # 4) 事实锚点清单（用于改后复测核查信息守恒）
    raw_anchors = FACT_ANCHOR_RE.findall(prose_text)
    fact_anchors = sorted({a.strip() for a in raw_anchors if len(a.strip()) >= 2})

    # 5) 保护项统计（避免误伤）
    protected_counts = {
        name: len(re.findall(pat, prose_text))
        for name, pat in PROTECTED_PATTERNS
    }

    # 6) 三态诊断判定 + 模式推荐
    high_hits = sum(1 for h in hits if h["severity"] == "high")
    total_hits = len(hits) + len(metronome_runs)
    density_per_1k = round(total_hits / k_factor, 2)

    if high_hits >= 4 or total_hits >= 6 or (cjk_count >= 500 and density_per_1k >= 6.0):
        diagnosis_state = "态 A（AI 味偏重，建议去壳精修）"
        state_code = "A"
    elif total_hits >= 1 or style_telemetry["model_accent_hints"]:
        diagnosis_state = "态 B（已有真人语感，仅局部微调标红句）"
        state_code = "B"
    else:
        diagnosis_state = "态 C（已经很像活人写的，劝住别瞎改）"
        state_code = "C"

    recommended_mode = "deep" if cjk_count >= 800 else "fast"

    # 透明 AI 腔指数（0 = 极度自然，100 = 浓重机器味）
    raw_score = min(
        100,
        int(
            high_hits * 11
            + (total_hits - high_hits) * 5
            + len(metronome_runs) * 8
            + len(style_telemetry["model_accent_hints"]) * 7
        ),
    )

    return {
        "schema_version": "luna-humanize-2.0",
        "genre": resolved_genre,
        "recommended_mode": recommended_mode,
        "state_code": state_code,
        "diagnosis_state": diagnosis_state,
        "ai_tone_score": raw_score,
        "total_hard_hits": len(hits),
        "high_severity_hits": high_hits,
        "hits_per_1k": density_per_1k,
        "style_telemetry": style_telemetry,
        "rule_summary": list(rule_summary.values()),
        "hits": hits,
        "metronome_runs": metronome_runs,
        "semantic_candidates": semantic_candidates,
        "fact_anchors": fact_anchors,
        "protected_counts": protected_counts,
    }


def render_markdown_report(result: Dict[str, Any], max_hits: int = 12) -> str:
    st = result["style_telemetry"]
    lines = [
        "# luna-humanize v2.0 量化体检报告",
        "",
        f"- **体裁判定**：`{result['genre']}` ｜ **建议模式**：`{'深度精修 (deep)' if result['recommended_mode'] == 'deep' else '轻快微调 (fast)'}`",
        f"- **三态结论**：**{result['diagnosis_state']}**",
        f"- **AI 腔指数**：`{result['ai_tone_score']} / 100`（越低越像活人）｜**硬指纹命中**：`{result['total_hard_hits']} 处`（其中高危 `{result['high_severity_hits']} 处`，密度 `{result['hits_per_1k']} 处/千字`）",
        f"- **篇幅与节奏**：净汉字 `{st['cjk_chars']}` 字 / `{st['paragraphs']}` 段 / `{st['sentences']}` 句 ｜ 平均句长 `{st['avg_sentence_cjk']}` 字（短句占比 `{int(st['short_sentence_ratio']*100)}%`）",
        f"- **标点指纹**：破折号 `{st['em_dash_count']}`（`{st['em_dash_per_1k']}/千字`）｜分号 `{st['semicolon_count']}`（`{st['semicolon_per_1k']}/千字`）｜顿号三连 `{st['dunhao_triple_count']}`｜自然提问 `{st['question_count']}`",
        f"- **事实锚点已锁定**：`{len(result['fact_anchors'])}` 个（改写后将自动核查信息守恒）",
        "",
    ]

    if st["model_accent_hints"]:
        lines.append("## 模型口音与节奏提示")
        for hint in st["model_accent_hints"]:
            lines.append(f"- {hint}")
        lines.append("")

    if result["hits"]:
        lines.append(f"## 精确命中的硬病灶（展示前 {min(max_hits, len(result['hits']))} / {len(result['hits'])} 处）")
        lines.append("")
        for idx, h in enumerate(result["hits"][:max_hits], start=1):
            badge = "🔴" if h["severity"] == "high" else "🟡"
            lines.append(f"{idx}. {badge} **`[{h['code']}] {h['name']}`**（第 {h['line']} 行｜命中：`{h['matched']}`）")
            lines.append(f"   - 原句：{h['context']}")
            lines.append(f"   - 改法：{h['advice']}")
        lines.append("")
    else:
        lines.append("## 精确命中的硬病灶\n\n未检出明显硬性 AI 指纹，请遵循 Leave-it-alone 原则，切勿过度润色。\n")

    if result["semantic_candidates"]:
        lines.append("## 语义复核候选（由模型结合上下文人工判读）")
        for c in result["semantic_candidates"]:
            lines.append(f"- **`[{c['code']}]` {c['type']}**（第 {c['line']} 行）：{c['excerpt']}……")
            lines.append(f"  - 复核要点：{c['check_question']}")
        lines.append("")

    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="luna-humanize v2.0 中文 AI 写作指纹量化扫描引擎")
    parser.add_argument("file", nargs="?", help="待检测的 Markdown 或纯文本文件路径")
    parser.add_argument("--stdin", action="store_true", help="从标准输入读取文本")
    parser.add_argument(
        "--genre",
        choices=["auto", "xhs", "video", "wechat", "moments"],
        default="auto",
        help="体裁模式（默认 auto 自动识别）",
    )
    parser.add_argument("--json", action="store_true", help="输出结构化 JSON（供改后复测脚本使用）")
    parser.add_argument("--out", help="将输出写入指定文件")
    parser.add_argument("--max-hits", type=int, default=12, help="Markdown 报告最多展示的命中条数")
    args = parser.parse_args()

    if args.stdin:
        raw_text = sys.stdin.read()
    elif args.file:
        raw_text = Path(args.file).read_text(encoding="utf-8")
    else:
        parser.error("请提供文件路径或传入 --stdin")

    result = scan_document(raw_text, genre=args.genre)
    output = json.dumps(result, ensure_ascii=False, indent=2) if args.json else render_markdown_report(result, max_hits=args.max_hits)

    if args.out:
        Path(args.out).write_text(output, encoding="utf-8")
    else:
        print(output)


if __name__ == "__main__":
    main()
