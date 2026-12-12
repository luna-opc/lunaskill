#!/usr/bin/env python3
"""商业模式体检确定性打分器（零依赖）。

绝不让大模型靠散文和稀泥：6 项硬指标各 1-5 分（总分 30），内置两条一票否决红线：
1. 付费证据 (paid_proof) == 1（0 个非亲友付费客户）→ 结论强制封顶「先收前 3 单再投入」
2. 毛利/交付比 (margin_delivery) == 1（做一单亏时间又亏钱）→ 强制提示「必须先改定价或交付形态」
"""
import argparse
import json
import sys

DIMS = [
    ("pain", "痛点刚需度（1=伪需求/锦上添花，5=客户正在为此花钱或极度焦虑）"),
    ("paid_proof", "付费验证度（1=0个陌生付费，2=亲友捧场，3=1-3个陌生付费，4=10+付费，5=稳定复购）"),
    ("margin_delivery", "毛利与交付健康度（1=低价重交付累死，5=高毛利且可标准化/轻交付）"),
    ("reachability", "客户触达难度（1=完全不知道人在哪，5=已有明确渠道或精准触达路径）"),
    ("price_ladder", "客单与复购空间（1=一次性极低价，5=有清晰一转/利润款或复购逻辑）"),
    ("founder_fit", "创始人匹配度（1=纯跟风无积累，5=自带真实案例、经验或圈层优势）"),
]


def evaluate(scores: dict) -> dict:
    total = sum(scores.values())
    vetoes = []

    if total >= 24:
        verdict = "值得重仓推进（进入放量获客阶段）"
        stage = "放量期"
    elif total >= 18:
        verdict = "可小步跑通（先补齐最低分项，边卖边迭代）"
        stage = "验证期"
    else:
        verdict = "暂缓重投入（先砍掉重做或换切入点）"
        stage = "重塑期"

    # 一票否决 1：没有真实陌生人付费证据，哪怕其他项满分也强制封顶
    if scores["paid_proof"] <= 1:
        vetoes.append("paid_proof=1：目前没有陌生人掏钱的硬证据，禁止先做复杂体系/囤课/砸钱投流。")
        if total >= 18:
            verdict = "【一票否决封顶】先拿到 3 个非亲友付费单，再谈系统化投入"
            stage = "0-1 付费验证期"

    # 一票否决 2：低价重交付陷阱
    if scores["margin_delivery"] <= 1:
        vetoes.append("margin_delivery=1：交付过重或毛利过低，卖得越多越累，必须先调价或砍掉重人工环节。")

    weakest_key = min(scores, key=lambda k: scores[k])
    weakest_label = dict(DIMS)[weakest_key].split("（")[0]

    return {
        "total": total,
        "max_total": 30,
        "stage": stage,
        "verdict": verdict,
        "vetoes": vetoes,
        "weakest_dim": weakest_label,
        "weakest_score": scores[weakest_key],
        "scores": scores,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="lunaskill 商业模式 6 维确定性打分器")
    for k, desc in DIMS:
        ap.add_argument(f"--{k}", type=int, required=True, choices=range(1, 6), help=desc)
    ap.add_argument("--json", action="store_true", help="输出 JSON 格式")
    args = ap.parse_args()

    scores = {k: getattr(args, k) for k, _ in DIMS}
    res = evaluate(scores)

    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return

    print(f"总分：{res['total']} / {res['max_total']}  |  所处阶段：{res['stage']}")
    print(f"硬核裁决：{res['verdict']}")
    if res["vetoes"]:
        print("触发红线：")
        for v in res["vetoes"]:
            print(f"  - {v}")
    print(f"当前最大短板：{res['weakest_dim']}（{res['weakest_score']} 分）")


if __name__ == "__main__":
    main()
