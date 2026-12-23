"""Composition Pipeline — 构图专家串联系统。

v7 微调模型判断 fix/keep/trade，Xiaomi Lens-0 框位，代码校验裁切。
权重不随包分发，首次运行用 `composition-pipeline check` 查看自备说明。
"""
from .core import parse_suggestion, rule_crop_box, box_to_pixels

__version__ = "0.1.0"
__all__ = ["parse_suggestion", "rule_crop_box", "box_to_pixels", "__version__"]
