#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""解析规则测试：冒烟三张真实建议 + 常见词序。跑：python test_parse.py"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from core import parse_suggestion, rule_crop_box  # noqa: E402

# 2026-12-20 魔搭冒烟三张 v6 真实输出（原文）
SMOKE = [
    ("001", "主体是两只橘猫：一只在前景地板上坐着，另一只从柜子后面探出头来，两只都朝向对方；"
            "背景是一排黑色的邮筒，门上有数字和小锁，形成重复的格子。猫与柜子的距离接近，"
            "视线直接对准对方，所以不需要改。问题是前景的地板占了下方三分之一，颜色杂、纹理粗，"
            "把两只猫分开；而柜子的格子太密、太规则，压得猫有点局促。建议从底部裁掉约五分之一的地板，"
            "让两只猫更靠近中心；同时保留猫的完整姿态和柜子的横向重复，去除区是前景的地板。"
            "裁切边界应避开主体轮廓，保留区内不要再切掉关键边缘，以免形成新的残缺。",
     "fix", ["bottom"], {"bottom": 0.2}),
    ("004", "主体是中间那个跳着的人：他位于画面正中偏上，身体在空中被拉成一条斜线，双臂张开，"
            "脚离地，是唯一一个有明确动作的人物；左侧和右侧的稻草堆形成对称的框架，把人框住，"
            "也把视线往中间引。问题是人物太小、太靠边：他只占画面很小一块，几乎要被切掉；"
            "而两侧的稻草堆又很密、很重，压得人有点闷。建议从左右各裁约10%、顶部裁约5%，"
            "保留完整的人物、中间那几捆稻草和上方天空，去除两侧过宽的稻草堆。"
            "这样人物会更突出，也能看清他在做什么。",
     "fix", ["left", "right", "top"], {"left": 0.1, "right": 0.1, "top": 0.05}),
    ("005", "这张不需要改。主体是一只燕子的剪影，位于画面中部偏右，黑色轮廓与白色背景形成鲜明对比；"
            "它在画面内侧，翅膀张开，方向朝向左侧，是唯一有明确形状的物体。周围是不规则的白色纹理，"
            "可能是某种组织或织物，边缘有深色斑点，与背景融为一体。上方和右侧有大片暗部，把视线引向主体。"
            "若从左右裁紧，纹理会更密，反而削弱了它的存在感；若从顶部裁掉，暗部会切到燕子的头部，"
            "失去飞行姿态。现在的比例正好，所以保持原样即可。",
     "keep", [], {}),
]

EXTRA = [
    ("建议把下方裁去，主体更突出。", "fix", ["bottom"]),
    ("这张不用改动，保持原样即可。", "keep", []),
    ("不要裁掉左侧，右侧杂物去掉就行。", "fix", ["right"]),
    ("若从左边裁掉会切到人，所以这张不需要改。", "keep", []),
    ("这是取舍型，取决于你想保留天空还是地面。", "trade", []),
    ("底部多余的地板裁掉，画面就干净了。", "fix", ["bottom"]),
]


def main():
    failed = 0
    for name, text, verdict, sides, amounts in SMOKE:
        got = parse_suggestion(text)
        ok = (got["verdict"] == verdict and got["crop_sides"] == sides
              and got["crop_amounts"] == amounts)
        print(f"[{'PASS' if ok else 'FAIL'}] 冒烟{name}: {got}")
        failed += not ok
    for text, verdict, sides in EXTRA:
        got = parse_suggestion(text)
        ok = got["verdict"] == verdict and got["crop_sides"] == sides
        print(f"[{'PASS' if ok else 'FAIL'}] {text} -> {got['verdict']} {got['crop_sides']}")
        failed += not ok
    box = rule_crop_box(None, ["left", "right", "top"], "fix",
                        {"left": 0.1, "right": 0.1, "top": 0.05})
    ok = box == [100.0, 50.0, 900.0, 1000.0]
    print(f"[{'PASS' if ok else 'FAIL'}] rule_crop_box 004: {box}")
    failed += not ok
    print("全部通过" if not failed else f"{failed} 项失败")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
