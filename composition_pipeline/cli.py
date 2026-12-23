#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""composition-pipeline 入口命令。

子命令：
  check     检查权重/adapter 是否就位，缺失时打印官方下载说明（不自动下载大权重）
  ui        启动本地 v7 UI（默认 http://127.0.0.1:8080）
  pipeline  串联脚本 v7 -> Lens-0 -> 校验裁切（参数透传，见 pipeline --help）
  parse     无权重验证：解析一段构图建议文本，输出判定与规则裁切框
"""
import argparse
import json
import os
import sys

DEFAULT_BASE = os.environ.get(
    "COMPOSITION_BASE",
    os.path.expanduser("~/.cache/modelscope/models/Qwen--Qwen2.5-VL-3B-Instruct/snapshots/master"))
DEFAULT_ADAPTER = os.environ.get(
    "COMPOSITION_ADAPTER",
    os.path.expanduser("~/LLaMA-Factory/llamafactory_runs/composition_v7"))
DEFAULT_LENS = os.environ.get("COMPOSITION_LENS_MODEL", "")

DOWNLOAD_HELP = """\
权重不随软件包分发（基座约 7GB、Lens-0 约 8.7GB、adapter 另计），请从官方渠道自备：

1) 基座 Qwen2.5-VL-3B-Instruct
   ModelScope / Hugging Face 搜索 Qwen/Qwen2.5-VL-3B-Instruct 下载到本地目录，
   或用 modelscope snapshot_download('Qwen/Qwen2.5-VL-3B-Instruct')。
2) LoRA adapter（composition_v7）
   本包不分发 adapter。把自己的 adapter 放到本地目录，页面里填路径，
   或设环境变量 COMPOSITION_ADAPTER。没有 adapter 可先用 UI 演示模式验证页面。
3) Xiaomi Lens-0（仅串联 pipeline 需要，本地 UI 不需要）
   权重：ModelScope SeerRay-Lab/Xiaomi-Lens-0；代码：GitHub xiaomi-research/xiaomi-lens-0。
   bf16 约 8.6-9.2GB，12GB 以上显存才稳；8GB 需量化/卸载。

路径可用环境变量覆盖：COMPOSITION_BASE / COMPOSITION_ADAPTER / COMPOSITION_LENS_MODEL。
"""


def cmd_check(args):
    items = [("基座 Qwen2.5-VL-3B", args.base), ("adapter composition_v7", args.adapter)]
    if args.lens_model:
        items.append(("Lens-0 权重", args.lens_model))
    missing = []
    for name, path in items:
        ok = bool(path) and os.path.isdir(path)
        print(f"{'OK  ' if ok else '缺失'} {name}: {path or '(未设置)'}")
        if not ok:
            missing.append(name)
    if missing:
        print("\n以下未就位：" + "、".join(missing) + "\n")
        print(DOWNLOAD_HELP)
        return 1
    print("\n权重就位，可运行 composition-pipeline ui")
    return 0


def cmd_ui(args):
    from . import ui_app
    sys.argv = ["composition-ui", "--port", str(args.port)] + (["--no-browser"] if args.no_browser else [])
    ui_app.main()
    return 0


def cmd_pipeline(args):
    from . import pipeline_runner
    sys.argv = ["composition-pipeline pipeline"] + args.rest
    pipeline_runner.main()
    return 0


def cmd_parse(args):
    from .core import parse_suggestion, rule_crop_box
    parsed = parse_suggestion(args.text)
    box = rule_crop_box(None, parsed.get("crop_sides") or [],
                        parsed.get("verdict"), parsed.get("crop_amounts") or {})
    print(json.dumps({"parsed": parsed, "rule_crop_box_0_1000": box},
                     ensure_ascii=False, indent=2))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(
        prog="composition-pipeline",
        description="构图专家串联系统：v7 判断 fix/keep/trade，Lens-0 框位，代码校验裁切。权重自备，先跑 check。")
    sub = ap.add_subparsers(dest="cmd")

    p = sub.add_parser("check", help="检查权重/adapter 是否就位，缺失打印下载说明")
    p.add_argument("--base", default=DEFAULT_BASE)
    p.add_argument("--adapter", default=DEFAULT_ADAPTER)
    p.add_argument("--lens-model", default=DEFAULT_LENS)
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("ui", help="启动本地 v7 UI")
    p.add_argument("--port", type=int, default=8080)
    p.add_argument("--no-browser", action="store_true", help="不自动打开浏览器")
    p.set_defaults(func=cmd_ui)

    p = sub.add_parser("pipeline", help="串联脚本（参数透传，如 --image test.jpg）")
    p.add_argument("rest", nargs=argparse.REMAINDER)
    p.set_defaults(func=cmd_pipeline)

    p = sub.add_parser("parse", help="无权重解析一段构图建议文本")
    p.add_argument("text")
    p.set_defaults(func=cmd_parse)

    args = ap.parse_args(argv)
    if not getattr(args, "func", None):
        ap.print_help()
        return 0
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
