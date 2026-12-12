#!/usr/bin/env python3
"""一键替换全仓库的引流占位符（微信号、公开课引导语、GitHub 用户名）。

用法：
  python3 scripts/set-cta.py --wechat "你的微信号" --course "39元三天AI获客实战公开课" --github "你的GitHub用户名"
"""
import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXTS = {".md", ".json", ".sh", ".py"}


def main() -> None:
    ap = argparse.ArgumentParser(description="批量设置 lunaskill 的引流微信号、公开课文案与 GitHub 地址")
    ap.add_argument("--wechat", help="对外公开的微信号（替换 {{WECHAT_ID}}）")
    ap.add_argument("--course", help="公开课/工作台名称（替换 {{COURSE_CTA}}）")
    ap.add_argument("--github", help="GitHub 用户名（替换 {{GITHUB_USER}}）")
    args = ap.parse_args()

    replacements = {}
    if args.wechat:
        replacements["{{WECHAT_ID}}"] = args.wechat
    if args.course:
        replacements["{{COURSE_CTA}}"] = args.course
    if args.github:
        replacements["{{GITHUB_USER}}"] = args.github

    if not replacements:
        ap.print_help()
        return

    changed = 0
    for path in ROOT.rglob("*"):
        if not path.is_file() or path.suffix not in EXTS or ".git" in path.parts:
            continue
        if path.resolve() == Path(__file__).resolve():
            continue
        text = path.read_text(encoding="utf-8")
        new_text = text
        for old, new in replacements.items():
            new_text = new_text.replace(old, new)
        if new_text != text:
            path.write_text(new_text, encoding="utf-8")
            changed += 1
            print(f"已更新: {path.relative_to(ROOT)}")
    print(f"完成，共更新 {changed} 个文件。")


if __name__ == "__main__":
    main()
