#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""构图建议解析 + 规则裁切框（与 ../pipeline.py 同一份逻辑，UI 独立拷贝方便整文件夹拷到 Windows）。

parse_suggestion(text) -> {verdict, crop_sides, crop_amounts, subject_phrase}
rule_crop_box(subject_box, crop_sides, verdict, crop_amounts) -> [x1,y1,x2,y2]（0-1000）
本地 UI 没有 Lens 主体框，subject_box 传 None 即可。
"""
import re

# ---------------------------------------------------------------- 建议解析
# 方向词 -> crop_sides 名称。注意顺序：左右/上下/两侧这类双侧词要先于单侧词匹配。
_SIDE_WORDS = [
    ("both_lr", r"左右|两侧|两边"),
    ("both_tb", r"上下"),
    ("right", r"右侧|右边|右面|右半|右部|右边缘|右下角|右上角"),
    ("left", r"左侧|左边|左面|左半|左部|左边缘|左下角|左上角"),
    ("top", r"顶部|顶边|上方|上部|上面|上边缘|上边"),
    ("bottom", r"底部|底边|下方|下部|下面|下边缘|下边"),
]
_SIDE_ALT = "|".join(f"(?:{pat})" for _, pat in _SIDE_WORDS)
_CROP_VERB = r"(?:裁掉|裁去|裁切|裁紧|裁|切掉|切去|去掉|删掉|削掉|收掉|去除|移除)"
# 裁切量：10% / 约10% / 五分之一 / 三分之一 / 一半
_AMOUNT = r"(?:约|大约|大概)?\s*(\d+(?:\.\d+)?\s*%|[一二三四五六七八九十]+分之[一二三四五六七八九十]+|一半|半)"
_CN_NUM = {"一":1,"二":2,"三":3,"四":4,"五":5,"六":6,"七":7,"八":8,"九":9,"十":10}


def _amount_value(raw):
    """'10%'->0.10，'五分之一'->0.20，'一半'->0.5；解析不了返回 None。"""
    if not raw:
        return None
    raw = raw.strip()
    if raw.endswith("%"):
        try:
            return min(0.45, max(0.02, float(raw[:-1]) / 100.0))
        except ValueError:
            return None
    if raw in ("一半", "半"):
        return 0.5
    m = re.fullmatch(r"([一二三四五六七八九十]+)分之([一二三四五六七八九十]+)", raw)
    if m and _CN_NUM.get(m.group(1)):
        return min(0.45, max(0.02, _CN_NUM[m.group(2)] / _CN_NUM[m.group(1)]))
    return None


def _side_names(word):
    for name, pat in _SIDE_WORDS:
        if re.fullmatch(pat, word):
            if name == "both_lr":
                return ["left", "right"]
            if name == "both_tb":
                return ["top", "bottom"]
            return [name]
    return []


def _strip_non_crop_clauses(text):
    """去掉假设句和否定句，避免把"若从顶部裁掉…""不要裁掉左侧"误判成真裁切。"""
    # 假设分句：若/如果/假如 … 裁/切 …（到逗号或分号为止）
    text = re.sub(r"(?:若|如果|假如|要是)[^。；，]{0,30}?(?:裁|切)[^。；，]{0,12}(?:，|；|。|$)", "。", text)
    # 否定：不要/别/不能/不该 + 裁切动词 + 方向（或方向 + 动词）
    text = re.sub(r"(?:不要|别|不能|不该|不宜)[^。；，]{0,10}?" + _CROP_VERB +
                  r"[^。；，]{0,12}(?:" + _SIDE_ALT + r")", "", text)
    text = re.sub(r"(?:不要|别|不能|不该|不宜)[^。；，]{0,6}(?:" + _SIDE_ALT + r")"
                  r"[^。；，]{0,6}" + _CROP_VERB, "", text)
    return text


def _extract_crops(text):
    """返回 (crop_sides, crop_amounts)。覆盖三种词序：
    1) 从底部裁掉约五分之一 / 左右各裁约10% / 顶部裁约5%（方向在前）
    2) 裁掉底部 / 裁去右侧约10%（动词在前）
    3) 底部裁掉 / 下方裁去（方向紧贴动词，含在 1 里）
    """
    sides, amounts = [], {}

    def add(word, amount_raw=None):
        for name in _side_names(word):
            if name not in sides:
                sides.append(name)
            val = _amount_value(amount_raw)
            if val is not None:
                amounts[name] = val

    # 词序1：(从)?方向(各)?动词(量)?，量可紧跟动词后，如"顶部裁约5%""左右各裁约10%"
    for m in re.finditer(r"(?:从)?(" + _SIDE_ALT + r")(?:各|分别)?\s*" + _CROP_VERB +
                         r"\s*" + _AMOUNT + r"?", text):
        add(m.group(1), m.group(2))
    # 词序2：动词…方向(量)?，如"裁掉底部约五分之一""去掉右侧"
    for m in re.finditer(_CROP_VERB + r"[^。；，]{0,12}?(" + _SIDE_ALT + r")"
                         r"(?:的[^。；，]{0,8})?\s*" + _AMOUNT + r"?", text):
        add(m.group(1), m.group(2))
    # 词序3：方向…动词（中间隔名词），如"底部多余的地板裁掉""右侧杂物去掉"
    for m in re.finditer(r"(" + _SIDE_ALT + r")[^。；，]{1,14}?" + _CROP_VERB, text):
        # 排除"上方和右侧有大片暗部"这类纯描述：中间不能有"有/是/形成"等判断词
        seg = m.group(0)
        if re.search(r"(?:有|是|形成|显得|看起来)", seg):
            continue
        add(m.group(1))
    return sides, amounts


_KEEP_RE = (r"(不需要再动|不用再动|不需要改动|不用改动|不需要改|不用改|不必改|无需改动|无需修改|"
            r"保持不动|不要动|不用动|保持原样|原样即可|这张成立|已经成立|构图成立|不用裁|不需要裁)")
_TRADE_RE = r"(取舍|看你想|取决于|两种都|不能一句话|各有取舍)"


def parse_suggestion(text):
    """从微调模型长版建议里抽 verdict / 裁切方向 / 裁切量 / 主体短语（规则，不靠模型自由发挥）。

    判定顺序：有明确"建议…裁"时以 fix 为准（正文里顺带一句"不需要改"不推翻裁切建议）；
    否则强 keep 词（这张不需要改/保持原样…）判 keep；再否则有裁切方向判 fix。
    假设句（若从顶部裁掉…）和否定句（不要裁掉左侧）不计入裁切方向。
    """
    clean = _strip_non_crop_clauses(text)
    crop_sides, crop_amounts = _extract_crops(clean)

    if crop_sides and re.search(r"建议[^。]{0,40}(?:裁|切|去掉|去除)", clean):
        verdict = "fix"
    elif re.search(_KEEP_RE, clean):
        verdict = "keep"
        crop_sides, crop_amounts = [], {}
    elif crop_sides:
        verdict = "fix"
    elif re.search(_TRADE_RE, clean):
        verdict = "trade"
    else:
        verdict = "fix"

    subject = None
    for pat in (r"主体是([^，。；：:]{2,20})", r"主体为([^，。；：:]{2,20})",
                r"画面中心是([^，。；：:]{2,20})", r"主角是([^，。；：:]{2,20})"):
        m = re.search(pat, text)
        if m:
            subject = m.group(1).strip()
            break
    return {"verdict": verdict, "crop_sides": crop_sides,
            "crop_amounts": crop_amounts, "subject_phrase": subject}



# ---------------------------------------------------------------- 裁切几何
def clamp_box(box):
    x1, y1, x2, y2 = [max(0.0, min(1000.0, float(v))) for v in box]
    if x2 <= x1:
        x2 = min(1000.0, x1 + 1)
    if y2 <= y1:
        y2 = min(1000.0, y1 + 1)
    return [x1, y1, x2, y2]


def rule_crop_box(subject_box, crop_sides, verdict, crop_amounts=None):
    """规则兜底：按建议裁掉的方向收边（有明确裁切量用裁切量，否则每侧 22%），
    同时保证主体完整留在框内并留边距。"""
    if verdict == "keep" or not crop_sides:
        return [0.0, 0.0, 1000.0, 1000.0]
    amounts = crop_amounts or {}
    box = [0.0, 0.0, 1000.0, 1000.0]
    if "right" in crop_sides:
        box[2] = 1000.0 * (1 - amounts.get("right", 0.22))
    if "left" in crop_sides:
        box[0] = 1000.0 * amounts.get("left", 0.22)
    if "top" in crop_sides:
        box[1] = 1000.0 * amounts.get("top", 0.22)
    if "bottom" in crop_sides:
        box[3] = 1000.0 * (1 - amounts.get("bottom", 0.22))
    if subject_box:
        margin = 40.0  # 主体四周至少留 4% 边距
        box[0] = min(box[0], max(0.0, subject_box[0] - margin))
        box[1] = min(box[1], max(0.0, subject_box[1] - margin))
        box[2] = max(box[2], min(1000.0, subject_box[2] + margin))
        box[3] = max(box[3], min(1000.0, subject_box[3] + margin))
    return clamp_box(box)


def box_to_pixels(box, w, h):
    return [int(box[0] / 1000 * w), int(box[1] / 1000 * h),
            int(box[2] / 1000 * w), int(box[3] / 1000 * h)]


