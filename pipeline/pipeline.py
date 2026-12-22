#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
构图流水线：微调模型 v7 提建议 -> Xiaomi Lens-0 框选 -> 代码校验/规则兜底裁切

在魔搭 A10（24GB）上运行。两个模型串行加载、绝不同时占显存：
  阶段1 v7   : Qwen2.5-VL-3B 基座 + composition_v7 adapter，给长版构图建议
  阶段2 lens : Xiaomi-Lens-0 官方版，按建议框主体（可靠）+ 尝试框保留区域
  阶段3 代码 : 校验 Lens 保留框（面积/含主体中心/边界），不合格回退规则裁切

依赖隔离：Lens-0 需要 transformers 5.4，与 LLaMA-Factory 环境可能冲突，
所以默认用子进程分阶段跑，可给两个阶段指定不同的 python 解释器：
  python pipeline.py --image test.jpg \
      --python-v6 /mnt/workspace/venv_v6/bin/python \
      --python-lens /mnt/workspace/venv_lens/bin/python
不指定则用当前解释器跑两个阶段（同一环境能装下时）。

输出（--out-dir，默认 /mnt/workspace/pipeline_out）：
  <stem>_annotated.jpg  原图画框（绿=主体，红=建议保留/裁切区域）
  <stem>_crop.jpg       按红框裁出的成品图
  <stem>_result.json    建议全文、Lens 查询、框坐标、校验结论、耗时、显存峰值

注意：不要用 12 条 held-out 调这条流水线的任何参数。
"""
import argparse
import gc
import json
import os
import re
import subprocess
import sys
import time

SEED = 20261202
DEFAULT_BASE = "/mnt/workspace/models/Qwen2.5-VL-3B-Instruct"
DEFAULT_ADAPTER = "/mnt/workspace/output/composition_v7"
DEFAULT_LENS_MODEL = "/mnt/workspace/models/Xiaomi-Lens-0"
DEFAULT_LENS_REPO = "/mnt/workspace/xiaomi-lens-0"
LENS_MODELSCOPE_ID = "SeerRay-Lab/Xiaomi-Lens-0"

V6_PROMPT = (
    "请点评这张照片的构图。先说清主体是什么、主体和周围画面的关系，"
    "再明确判断这张属于需要修改、保持不动还是取舍型。"
    "如果需要修改，具体说清裁掉哪一侧（左、右、上、下）、保留什么、"
    "主体应该落在画面的什么位置。不要编造画面里没有的东西。"
)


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
    """从 v6 长版建议里抽 verdict / 裁切方向 / 裁切量 / 主体短语（规则，不靠模型自由发挥）。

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


def build_lens_queries(suggestion, parsed):
    """建议 -> Lens-0 可定位描述。主体框可靠；保留区域框是抽象目标，只作尝试。"""
    subj = parsed["subject_phrase"]
    subject_desc = (f"the main subject of the photo: {subj}" if subj
                    else "the main subject of the photo")
    queries = {
        "subject": (f'Locate all instances in the image that match the description '
                    f'"{subject_desc}". Report bbox coordinates and masks.'),
    }
    sides = parsed["crop_sides"]
    if parsed["verdict"] == "fix" and sides:
        side_en = {"left": "left", "right": "right", "top": "top", "bottom": "bottom"}
        cut = " and ".join(side_en[s] for s in sides)
        queries["keep_region"] = (
            f"A photography composition critique says (in Chinese): {suggestion}\n"
            f"Based on this critique, the {cut} side of the photo should be cropped away. "
            f"Locate the rectangular region of the photo that should be KEPT after cropping, "
            f"including the main subject. Report bbox coordinates and masks."
        )
    return queries


# ---------------------------------------------------------------- 裁切几何
def clamp_box(box):
    x1, y1, x2, y2 = [max(0.0, min(1000.0, float(v))) for v in box]
    if x2 <= x1:
        x2 = min(1000.0, x1 + 1)
    if y2 <= y1:
        y2 = min(1000.0, y1 + 1)
    return [x1, y1, x2, y2]


def validate_keep_box(box, subject_box):
    """校验 Lens 给的保留框：面积占比、含主体中心、不贴满全图。返回 (ok, 原因)。"""
    if not box:
        return False, "Lens 未返回保留框"
    x1, y1, x2, y2 = clamp_box(box)
    area_ratio = (x2 - x1) * (y2 - y1) / 1_000_000.0
    if area_ratio < 0.25:
        return False, f"保留框太小（面积占比 {area_ratio:.2f} < 0.25）"
    if area_ratio > 0.98:
        return False, f"保留框几乎等于全图（面积占比 {area_ratio:.2f}），等于没裁"
    if subject_box:
        cx = (subject_box[0] + subject_box[2]) / 2
        cy = (subject_box[1] + subject_box[3]) / 2
        if not (x1 <= cx <= x2 and y1 <= cy <= y2):
            return False, "保留框不含主体中心，会把主体裁掉"
    return True, f"通过（面积占比 {area_ratio:.2f}）"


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


# ---------------------------------------------------------------- 阶段1 v6
def stage_v6(args):
    import torch
    from PIL import Image
    from peft import PeftModel
    from transformers import AutoProcessor, Qwen2_5_VLForConditionalGeneration

    t0 = time.time()
    torch.cuda.reset_peak_memory_stats()
    image = Image.open(args.image).convert("RGB")
    processor = AutoProcessor.from_pretrained(args.base)
    model = Qwen2_5_VLForConditionalGeneration.from_pretrained(
        args.base, torch_dtype=torch.bfloat16,
        attn_implementation="sdpa", device_map="cuda")
    model = PeftModel.from_pretrained(model, args.adapter)
    model.eval()

    messages = [{"role": "user", "content": [
        {"type": "image", "image": image},
        {"type": "text", "text": args.prompt},
    ]}]
    text = processor.apply_chat_template(
        messages, tokenize=False, add_generation_prompt=True)
    inputs = processor(text=[text], images=[image], return_tensors="pt").to("cuda")
    torch.manual_seed(SEED)
    with torch.no_grad():
        out = model.generate(**inputs, max_new_tokens=512, do_sample=False)
    suggestion = processor.tokenizer.decode(
        out[0][inputs["input_ids"].shape[1]:], skip_special_tokens=True).strip()

    result = {
        "suggestion": suggestion,
        "parsed": parse_suggestion(suggestion),
        "seconds": round(time.time() - t0, 1),
        "vram_peak_gb": round(torch.cuda.max_memory_allocated() / 1e9, 2),
    }
    del model, processor, inputs, out
    gc.collect()
    torch.cuda.empty_cache()
    return result


# ---------------------------------------------------------------- 阶段2 Lens
def ensure_lens_weights(args):
    """权重不在本地时从魔搭下载 SeerRay-Lab/Xiaomi-Lens-0（约 9.2GB）。"""
    if os.path.isfile(os.path.join(args.lens_model, "config.json")):
        return args.lens_model
    print(f"本地无 Lens-0 权重，从魔搭下载 {LENS_MODELSCOPE_ID} -> {args.lens_model}")
    from modelscope import snapshot_download
    snapshot_download(LENS_MODELSCOPE_ID, local_dir=args.lens_model)
    return args.lens_model


def stage_lens(args, queries):
    import torch
    from PIL import Image

    if args.lens_repo not in sys.path:
        sys.path.insert(0, args.lens_repo)
    # 官方 Python API（README 文档化）：infer.py 里的这几个函数
    from infer import (build_inputs, generate_completion,
                       load_model_and_processor, parse_answer_bboxes)

    t0 = time.time()
    torch.cuda.reset_peak_memory_stats()
    checkpoint = ensure_lens_weights(args)
    device = torch.device("cuda")
    model, processor, mask_token_id = load_model_and_processor(checkpoint, device)

    image = Image.open(args.image).convert("RGB")
    # 限制送入尺寸：框是 0-1000 归一化坐标，缩放不影响映射回原图；
    # 大图会让 mask decoder 注意力显存暴涨，长边压到 1280 足够定位。
    if max(image.size) > args.lens_max_side:
        scale = args.lens_max_side / max(image.size)
        image = image.resize((int(image.width * scale), int(image.height * scale)))

    out = {}
    for name, query in queries.items():
        inputs, _ = build_inputs(processor, image, query, device)
        completion_ids, completion, num_masks = generate_completion(
            model, processor, inputs, max_new_tokens=1024,
            mask_token_id=mask_token_id)
        boxes = [clamp_box(b) for b in parse_answer_bboxes(completion)]
        out[name] = {"query": query, "completion": completion,
                     "boxes_1000": boxes, "num_masks": int(num_masks)}
        del inputs, completion_ids
        torch.cuda.empty_cache()

    result = {"lens": out, "seconds": round(time.time() - t0, 1),
              "vram_peak_gb": round(torch.cuda.max_memory_allocated() / 1e9, 2)}
    del model, processor
    gc.collect()
    torch.cuda.empty_cache()
    return result


# ---------------------------------------------------------------- 阶段3 输出
def stage_output(args, v6_result, lens_result):
    from PIL import Image, ImageDraw

    image = Image.open(args.image).convert("RGB")
    w, h = image.size
    parsed = v6_result["parsed"]
    lens = lens_result["lens"]

    subject_boxes = lens.get("subject", {}).get("boxes_1000", [])
    subject_box = subject_boxes[0] if subject_boxes else None
    keep_boxes = lens.get("keep_region", {}).get("boxes_1000", [])
    lens_keep = keep_boxes[0] if keep_boxes else None

    ok, reason = validate_keep_box(lens_keep, subject_box)
    if ok:
        final_box, source = clamp_box(lens_keep), "lens_keep_region"
    else:
        final_box = rule_crop_box(subject_box, parsed["crop_sides"], parsed["verdict"],
                                  parsed.get("crop_amounts"))
        source = "rule_fallback"

    os.makedirs(args.out_dir, exist_ok=True)
    stem = os.path.splitext(os.path.basename(args.image))[0]

    annotated = image.copy()
    draw = ImageDraw.Draw(annotated)
    lw = max(3, w // 300)
    if subject_box:
        draw.rectangle(box_to_pixels(subject_box, w, h), outline=(0, 200, 0), width=lw)
    draw.rectangle(box_to_pixels(final_box, w, h), outline=(255, 0, 0), width=lw)
    annotated_path = os.path.join(args.out_dir, f"{stem}_annotated.jpg")
    annotated.save(annotated_path, quality=92)

    crop_path = os.path.join(args.out_dir, f"{stem}_crop.jpg")
    image.crop(tuple(box_to_pixels(final_box, w, h))).save(crop_path, quality=92)

    report = {
        "image": args.image, "image_size": [w, h],
        "suggestion": v6_result["suggestion"], "parsed": parsed,
        "subject_box_1000": subject_box,
        "subject_box_pixels": box_to_pixels(subject_box, w, h) if subject_box else None,
        "lens_keep_box_1000": lens_keep,
        "lens_keep_validation": {"ok": ok, "reason": reason},
        "final_crop_box_1000": final_box,
        "final_crop_box_pixels": box_to_pixels(final_box, w, h),
        "final_crop_source": source,
        "annotated_image": annotated_path, "crop_image": crop_path,
        "v6_seconds": v6_result["seconds"], "v6_vram_peak_gb": v6_result["vram_peak_gb"],
        "lens_seconds": lens_result["seconds"],
        "lens_vram_peak_gb": lens_result["vram_peak_gb"],
        "lens_raw": {k: {"completion": v["completion"], "boxes_1000": v["boxes_1000"]}
                     for k, v in lens.items()},
    }
    json_path = os.path.join(args.out_dir, f"{stem}_result.json")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    return report, json_path


# ---------------------------------------------------------------- 编排
def run_stage_subprocess(python, stage, args, extra):
    """子进程跑一个阶段，结果经临时 JSON 传回；进程退出即释放全部显存。"""
    tmp = os.path.join(args.out_dir, f".stage_{stage}.json")
    os.makedirs(args.out_dir, exist_ok=True)
    cmd = [python, os.path.abspath(__file__), "--stage", stage,
           "--image", args.image, "--out-dir", args.out_dir,
           "--base", args.base, "--adapter", args.adapter,
           "--lens-model", args.lens_model, "--lens-repo", args.lens_repo,
           "--lens-max-side", str(args.lens_max_side),
           "--prompt", args.prompt, "--stage-out", tmp] + extra
    print(f"[{stage}] {' '.join(cmd[:3])} ...", flush=True)
    subprocess.run(cmd, check=True)
    with open(tmp, encoding="utf-8") as f:
        return json.load(f)


def main():
    p = argparse.ArgumentParser(description="v6 建议 + Lens-0 框选流水线")
    p.add_argument("--image", required=True)
    p.add_argument("--out-dir", default="/mnt/workspace/pipeline_out")
    p.add_argument("--base", default=DEFAULT_BASE)
    p.add_argument("--adapter", default=DEFAULT_ADAPTER)
    p.add_argument("--lens-model", default=DEFAULT_LENS_MODEL)
    p.add_argument("--lens-repo", default=DEFAULT_LENS_REPO)
    p.add_argument("--lens-max-side", type=int, default=1280)
    p.add_argument("--prompt", default=V6_PROMPT)
    p.add_argument("--python-v6", default=sys.executable)
    p.add_argument("--python-lens", default=sys.executable)
    p.add_argument("--suggestion-file", default=None,
                   help="跳过 v6，直接用文件里的建议文本（调试 Lens 段用）")
    p.add_argument("--stage", choices=["all", "v6", "lens"], default="all",
                   help=argparse.SUPPRESS)
    p.add_argument("--queries-file", default=None, help=argparse.SUPPRESS)
    p.add_argument("--stage-out", default=None, help=argparse.SUPPRESS)
    args = p.parse_args()

    if args.stage == "v6":
        result = stage_v6(args)
        with open(args.stage_out, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False)
        return 0
    if args.stage == "lens":
        with open(args.queries_file, encoding="utf-8") as f:
            queries = json.load(f)
        result = stage_lens(args, queries)
        with open(args.stage_out, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False)
        return 0

    if not os.path.isfile(args.image):
        print(f"错误: 图片不存在 {args.image}")
        return 2
    for label, path in [("基座", args.base), ("v7 adapter", args.adapter),
                        ("Lens 代码仓库", args.lens_repo)]:
        if not os.path.exists(path):
            print(f"错误: {label} 不存在: {path}（见执行步骤文档先准备）")
            return 2

    if args.suggestion_file:
        with open(args.suggestion_file, encoding="utf-8") as f:
            suggestion = f.read().strip()
        v6_result = {"suggestion": suggestion, "parsed": parse_suggestion(suggestion),
                     "seconds": 0, "vram_peak_gb": 0}
    else:
        v6_result = run_stage_subprocess(args.python_v6, "v6", args, [])
    print("\n===== v6 建议 =====\n" + v6_result["suggestion"])
    print("解析:", json.dumps(v6_result["parsed"], ensure_ascii=False))

    queries = build_lens_queries(v6_result["suggestion"], v6_result["parsed"])
    os.makedirs(args.out_dir, exist_ok=True)
    queries_file = os.path.join(args.out_dir, ".queries.json")
    with open(queries_file, "w", encoding="utf-8") as f:
        json.dump(queries, f, ensure_ascii=False)
    lens_result = run_stage_subprocess(
        args.python_lens, "lens", args, ["--queries-file", queries_file])

    report, json_path = stage_output(args, v6_result, lens_result)
    print("\n===== 结果 =====")
    print(f"主体框(0-1000): {report['subject_box_1000']}")
    print(f"Lens 保留框: {report['lens_keep_box_1000']} "
          f"校验: {report['lens_keep_validation']['reason']}")
    print(f"最终裁切框: {report['final_crop_box_1000']} 来源: {report['final_crop_source']}")
    print(f"画框图: {report['annotated_image']}\n裁切图: {report['crop_image']}\n"
          f"JSON: {json_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
