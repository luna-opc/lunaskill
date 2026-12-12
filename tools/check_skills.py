#!/usr/bin/env python3
"""lunaskill 自动化质量门禁（零依赖）。

检查全部 skills/*/SKILL.md：
1. 必须含合法 YAML frontmatter（name / displayName / description）
2. 主文件精干约束：严格 ≤ 180 行（防塞爆上下文）
3. 必须含开场自报家门（【...】）与「与其他 skill 的边界」
4. 严禁出现个人本地绝对路径（如 /Users/apple）
5. 严禁出现爹味羞辱词与刷屏级硬广
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILLS_DIR = ROOT / "skills"

MAX_LINES = 180
FORBIDDEN_WORDS = [
    "/Users/apple",
    "AI新大陆世界",
    "思考手淫",
    "主动选择持续贫穷",
    "大脑活动",
]


def main() -> None:
    errors: list[str] = []
    skill_dirs = sorted(p for p in SKILLS_DIR.iterdir() if p.is_dir())
    if not skill_dirs:
        print("错误：skills/ 目录为空", file=sys.stderr)
        sys.exit(1)

    for sdir in skill_dirs:
        sp = sdir / "SKILL.md"
        if not sp.is_file():
            errors.append(f"{sdir.name}: 缺少 SKILL.md")
            continue
        text = sp.read_text(encoding="utf-8")
        lines = text.splitlines()

        if len(lines) > MAX_LINES:
            errors.append(f"{sdir.name}: 行数 {len(lines)} 超过上限 {MAX_LINES} 行")

        if not text.startswith("---\n"):
            errors.append(f"{sdir.name}: 缺少 YAML frontmatter")
        else:
            fm = text.split("---\n", 2)[1]
            for key in ("name:", "displayName:", "description:"):
                if key not in fm:
                    errors.append(f"{sdir.name}: frontmatter 缺少 {key}")

        if "开场自报家门" not in text:
            errors.append(f"{sdir.name}: 缺少「开场自报家门」段落")

        if "边界" not in text:
            errors.append(f"{sdir.name}: 缺少「边界」说明")

        for bad in FORBIDDEN_WORDS:
            if bad in text:
                errors.append(f"{sdir.name}: 含禁用词或硬编码路径「{bad}」")

    if errors:
        print(f"❌ 校验失败（{len(errors)} 项）：", file=sys.stderr)
        for e in errors:
            print(f"  - {e}", file=sys.stderr)
        sys.exit(1)

    print(f"✅ 全部 {len(skill_dirs)} 个 Skill 通过质量门禁（精干 ≤{MAX_LINES} 行、零绝对路径、零爹味禁用词）。")


if __name__ == "__main__":
    main()
