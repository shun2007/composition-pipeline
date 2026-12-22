#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
构图点评本地 UI：上传照片 -> v7 微调模型给建议 -> 解析 -> 规则裁切框 -> 画框图 + 裁切图

在用户 Windows 电脑本地跑，不用 Lens、不用云端。零额外 Web 依赖（标准库 http.server），
只需要 LLaMA-Factory 环境里已有的 torch / transformers / peft / pillow（4bit 量化另需 bitsandbytes）。

启动：双击 start.bat，或  python app.py [--port 8080]
然后浏览器打开 http://127.0.0.1:8080

模型懒加载：第一次点「开始点评」才加载，之后常驻服务端显存；刷新页面、换照片都不重载
（页面设置存 localStorage，刷新后路径不变；GET /api/status 可查已加载状态）。
只有改了基座/adapter/量化方式，下一次点评才重载。
8GB 显存（RTX 5060）默认 4bit 量化加载基座；显存够可切 bf16。
adapter 本地还没有时，先勾「演示模式」验证页面，adapter 到位后填路径取消勾选即可。
"""
import argparse
import base64
import gc
import io
import json
import os
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from core import parse_suggestion, rule_crop_box, box_to_pixels  # noqa: E402

SEED = 20261202
DEFAULT_BASE = os.path.expanduser("~/.cache/modelscope/models/Qwen--Qwen2.5-VL-3B-Instruct/snapshots/master")
DEFAULT_ADAPTER = os.path.expanduser("~/LLaMA-Factory/llamafactory_runs/composition_v7")
PROMPT = (
    "请点评这张照片的构图。先说清主体是什么、主体和周围画面的关系，"
    "再明确判断这张属于需要修改、保持不动还是取舍型。"
    "如果需要修改，具体说清裁掉哪一侧（左、右、上、下）、保留什么、"
    "主体应该落在画面的什么位置。不要编造画面里没有的东西。"
)
DEMO_SUGGESTION = (
    "主体是画面中间的人，位于正中偏上，周围留白偏多。问题是底部地面占了下方三分之一，"
    "把主体压得靠上。建议从底部裁掉约五分之一的地面，让主体更靠近中心；"
    "同时保留人物完整姿态和上方天空，去除区是前景地面。"
)

_model_lock = threading.Lock()   # 串行加载/推理，防显存叠加
_state_lock = threading.Lock()   # 只护状态字段，查状态不被加载阻塞
_model_state = {"key": None, "model": None, "processor": None,
                "loading": False, "load_count": 0, "loaded_at": None,
                "last_load_seconds": None, "last_error": None}


def _norm_path(p):
    """路径归一化：末尾斜杠/相对写法/Windows 大小写不同都算同一模型，不误触发重载。"""
    p = (p or "").strip().strip('"')
    if not p:
        return ""
    if "\\" in p or (len(p) > 1 and p[1] == ":"):  # Windows 路径：统一斜杠/大小写
        return p.replace("\\", "/").rstrip("/").casefold()
    return os.path.normpath(p)


def model_status():
    """给页面看的模型状态：刷新页面先查这个，已加载就不用再等。"""
    with _state_lock:
        key = _model_state["key"]
        return {
            "loaded": _model_state["model"] is not None,
            "loading": _model_state["loading"],
            "load_count": _model_state["load_count"],
            "loaded_at": _model_state["loaded_at"],
            "last_load_seconds": _model_state["last_load_seconds"],
            "last_error": _model_state["last_error"],
            "base": key[0] if key else None,
            "adapter": key[1] if key else None,
            "quant": key[2] if key else None,
        }


def load_model(base, adapter, quant):
    """懒加载 + 服务端常驻缓存：(base, adapter, quant) 没变就复用（刷新/换图都不重载），
    变了才先释放旧模型重载。返回 (model, processor, reused, load_seconds)。
    调用方须持有 _model_lock。"""
    base, adapter = (base or "").strip(), (adapter or "").strip()
    key = (_norm_path(base), _norm_path(adapter), quant)
    if _model_state["key"] == key and _model_state["model"] is not None:
        return _model_state["model"], _model_state["processor"], True, 0.0
    if not os.path.isdir(base):
        raise FileNotFoundError(f"基座模型目录不存在：{base}")
    if adapter and not os.path.isdir(adapter):
        raise FileNotFoundError(
            f"adapter 目录不存在：{adapter}（v7 还没取回本地时先勾演示模式，"
            f"或把路径改成已有的 composition_v3/v4/v5/v6）")

    import torch
    from peft import PeftModel
    from transformers import AutoProcessor, Qwen2_5_VLForConditionalGeneration

    t0 = time.time()
    with _state_lock:
        _model_state.update(loading=True, last_error=None)
    try:
        if _model_state["model"] is not None:  # 换模型先释放显存
            old = _model_state["model"]
            _model_state.update(key=None, model=None, processor=None)
            del old
            gc.collect()
            if torch.cuda.is_available():
                torch.cuda.empty_cache()

        kwargs = {"attn_implementation": "sdpa", "device_map": "cuda"}
        if quant == "4bit":
            from transformers import BitsAndBytesConfig
            kwargs["quantization_config"] = BitsAndBytesConfig(
                load_in_4bit=True, bnb_4bit_quant_type="nf4",
                bnb_4bit_compute_dtype=torch.bfloat16)
        else:
            kwargs["torch_dtype"] = torch.bfloat16
        processor = AutoProcessor.from_pretrained(base)
        model = Qwen2_5_VLForConditionalGeneration.from_pretrained(base, **kwargs)
        if adapter:
            model = PeftModel.from_pretrained(model, adapter)
        model.eval()
    except Exception as e:
        with _state_lock:
            _model_state.update(loading=False, last_error=f"{type(e).__name__}: {e}")
        raise
    load_seconds = round(time.time() - t0, 1)
    with _state_lock:
        _model_state.update(key=key, model=model, processor=processor, loading=False,
                            load_count=_model_state["load_count"] + 1,
                            loaded_at=time.strftime("%H:%M:%S"),
                            last_load_seconds=load_seconds)
    print(f"模型已加载常驻（第 {_model_state['load_count']} 次，{load_seconds}s）："
          f"adapter={adapter or '(纯基座)'} quant={quant}", flush=True)
    return model, processor, False, load_seconds


def run_model(image, base, adapter, quant, prompt):
    model, processor, reused, load_seconds = load_model(base, adapter, quant)
    import torch
    # 送模型前压长边到 1280，省显存；画框/裁切仍用原图
    feed = image
    if max(image.size) > 1280:
        s = 1280 / max(image.size)
        feed = image.resize((int(image.width * s), int(image.height * s)))
    messages = [{"role": "user", "content": [
        {"type": "image", "image": feed},
        {"type": "text", "text": prompt},
    ]}]
    text = processor.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    inputs = processor(text=[text], images=[feed], return_tensors="pt").to("cuda")
    torch.manual_seed(SEED)
    with torch.no_grad():
        out = model.generate(**inputs, max_new_tokens=512, do_sample=False)
    suggestion = processor.tokenizer.decode(
        out[0][inputs["input_ids"].shape[1]:], skip_special_tokens=True).strip()
    vram = round(torch.cuda.max_memory_allocated() / 1e9, 2) if torch.cuda.is_available() else 0
    return suggestion, vram, reused, load_seconds


def annotate_and_crop(image, box1000):
    from PIL import ImageDraw
    w, h = image.size
    px = box_to_pixels(box1000, w, h)
    annotated = image.copy()
    draw = ImageDraw.Draw(annotated)
    lw = max(3, w // 300)
    # 半透明遮罩标出裁掉区域（红框外压暗），红框内是保留区
    overlay = annotated.copy()
    od = ImageDraw.Draw(overlay)
    od.rectangle([0, 0, w, h], fill=(0, 0, 0))
    annotated = _blend_outside(annotated, overlay, px)
    draw = ImageDraw.Draw(annotated)
    draw.rectangle(px, outline=(255, 60, 60), width=lw)
    crop = image.crop(tuple(px))
    return annotated, crop, px


def _blend_outside(base_img, dark_img, px):
    from PIL import Image
    blended = Image.blend(base_img, dark_img, 0.45)
    blended.paste(base_img.crop(tuple(px)), (px[0], px[1]))
    return blended


def img_to_b64(img):
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=92)
    return base64.b64encode(buf.getvalue()).decode()


def analyze(payload):
    from PIL import Image
    t0 = time.time()
    raw = base64.b64decode(payload["image_b64"].split(",")[-1])
    image = Image.open(io.BytesIO(raw)).convert("RGB")
    base = (payload.get("base") or DEFAULT_BASE).strip()
    adapter = (payload.get("adapter") or "").strip()
    quant = payload.get("quant") or "4bit"
    prompt = (payload.get("prompt") or PROMPT).strip()
    demo = bool(payload.get("demo"))

    if demo:
        suggestion, vram, reused, load_seconds = DEMO_SUGGESTION, 0, False, 0.0
    else:
        with _model_lock:  # 模型串行跑，避免显存叠加；已常驻则直接复用不重载
            suggestion, vram, reused, load_seconds = run_model(image, base, adapter, quant, prompt)

    parsed = parse_suggestion(suggestion)
    box = rule_crop_box(None, parsed["crop_sides"], parsed["verdict"],
                        parsed.get("crop_amounts"))
    annotated, crop, px = annotate_and_crop(image, box)
    return {
        "suggestion": suggestion,
        "parsed": parsed,
        "crop_box_1000": box,
        "crop_box_pixels": px,
        "image_size": list(image.size),
        "annotated_b64": img_to_b64(annotated),
        "crop_b64": img_to_b64(crop),
        "seconds": round(time.time() - t0, 1),
        "vram_peak_gb": vram,
        "demo": demo,
        "adapter": adapter or "(无 adapter，纯基座)",
        "model_reused": reused,          # True=用的常驻模型，这次没重载
        "load_seconds": load_seconds,    # 本次加载耗时（复用时 0）
        "model_status": model_status(),
    }


def preload(payload):
    """只加载模型不点评：页面打开/改完路径可先预加载，之后换图直接跑。"""
    base = (payload.get("base") or DEFAULT_BASE).strip()
    adapter = (payload.get("adapter") or "").strip()
    quant = payload.get("quant") or "4bit"
    with _model_lock:
        _, _, reused, load_seconds = load_model(base, adapter, quant)
    return {"ok": True, "model_reused": reused, "load_seconds": load_seconds,
            "model_status": model_status()}


HTML = r"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>构图点评 · v7 本地版</title>
<style>
 body{font-family:"Microsoft YaHei",system-ui,sans-serif;margin:0;background:#14161a;color:#e8eaed}
 .wrap{max-width:1100px;margin:0 auto;padding:20px}
 h1{font-size:22px;margin:4px 0 2px} .sub{color:#9aa0a6;font-size:13px;margin-bottom:16px}
 .card{background:#1e2126;border:1px solid #2e3238;border-radius:12px;padding:16px;margin-bottom:14px}
 #drop{border:2px dashed #3c4048;border-radius:12px;padding:34px;text-align:center;color:#9aa0a6;cursor:pointer}
 #drop.over{border-color:#8ab4f8;color:#8ab4f8}
 #preview{max-width:100%;max-height:380px;border-radius:8px;display:none;margin:0 auto;cursor:pointer}
 #modelbar{display:flex;align-items:center;gap:10px;flex-wrap:wrap;font-size:13px;color:#9aa0a6}
 .dot{width:10px;height:10px;border-radius:50%;background:#5f6368;display:inline-block}
 .dot.on{background:#34a853}.dot.loading{background:#f9ab00}
 button.ghost{background:#2e3238;color:#e8eaed;font-weight:500;padding:11px 18px}
 .btns{display:flex;gap:10px;flex-wrap:wrap;align-items:center}
 label{font-size:13px;color:#9aa0a6;display:block;margin:10px 0 4px}
 input[type=text],select,textarea{width:100%;box-sizing:border-box;background:#14161a;color:#e8eaed;
   border:1px solid #3c4048;border-radius:8px;padding:8px;font-size:13px}
 .row{display:flex;gap:12px;flex-wrap:wrap}.row>div{flex:1;min-width:220px}
 button{background:#8ab4f8;color:#10233f;border:0;border-radius:8px;padding:11px 26px;
   font-size:15px;font-weight:600;cursor:pointer;margin-top:14px}
 button:disabled{opacity:.45;cursor:wait}
 .badge{display:inline-block;padding:2px 12px;border-radius:20px;font-size:13px;font-weight:600}
 .fix{background:#5f2b1d;color:#ffb59d}.keep{background:#1d4630;color:#9fe8bb}.trade{background:#57451a;color:#ffe08a}
 #suggestion{white-space:pre-wrap;line-height:1.75;font-size:15px}
 .imgs{display:flex;gap:14px;flex-wrap:wrap}.imgs figure{flex:1;min-width:300px;margin:0}
 .imgs img{width:100%;border-radius:8px}.imgs figcaption{color:#9aa0a6;font-size:13px;margin-top:6px;text-align:center}
 #status{color:#9aa0a6;font-size:13px;margin-top:10px;min-height:18px}
 .err{color:#ff9d9d;white-space:pre-wrap}
 a.dl{color:#8ab4f8;font-size:13px}
</style></head><body><div class="wrap">
<h1>构图点评 · v7 本地版</h1>
<div class="sub">微调模型给建议 → 解析裁切方向 → 规则画框裁切。全程本地跑，不用云端、不用 Lens。</div>

<div class="card">
 <div id="modelbar"><span class="dot" id="mdot"></span><span id="mtext">正在查模型状态…</span>
  <button class="ghost" id="preload" style="margin:0;padding:6px 14px;font-size:13px">预加载模型</button></div>
</div>

<div class="card">
 <div id="drop">把照片拖到这里，或点击选择（也可以直接 Ctrl+V 粘贴）<input type="file" id="file" accept="image/*" hidden></div>
 <img id="preview" title="点击换一张">
 <div class="row">
  <div><label>adapter 路径（默认 v7，可改成 v3/v4/v5/v6 对比，留空=纯基座）</label>
   <input type="text" id="adapter" value="__ADAPTER__"></div>
  <div><label>加载方式（8GB 显存选 4bit）</label>
   <select id="quant"><option value="4bit">4bit 量化（省显存，推荐）</option>
   <option value="bf16">bf16（显存约 7-8GB）</option></select></div>
 </div>
 <label>基座模型路径</label><input type="text" id="base" value="__BASE__">
 <label><input type="checkbox" id="demo" style="width:auto"> 演示模式（不加载模型，用示例建议验证页面；adapter 没到位时先用这个）</label>
 <div class="btns">
  <button id="go" disabled>开始点评</button>
  <button id="change" class="ghost" style="display:none">换一张照片</button>
 </div>
 <div id="status">先选一张照片。</div>
</div>

<div class="card" id="result" style="display:none">
 <div id="meta"></div>
 <p id="suggestion"></p>
 <div class="imgs">
  <figure><img id="annotated"><figcaption>红框内保留，框外压暗 = 建议裁掉</figcaption></figure>
  <figure><img id="crop"><figcaption>裁切成品 · <a class="dl" id="dl" download="crop.jpg">下载</a></figcaption></figure>
 </div>
 <div class="btns"><button id="change2" class="ghost">换一张继续点评</button></div>
</div>
</div>
<script>
let imgB64=null, modelLoaded=false;
const $=id=>document.getElementById(id), drop=$('drop'), file=$('file');
// 设置存 localStorage：刷新页面路径不变，服务端常驻模型直接复用，不重载
const SETTINGS=['adapter','base','quant','demo'];
try{ const saved=JSON.parse(localStorage.getItem('composition_ui')||'{}');
 // v7 升级迁移（只做一次）：浏览器里存的若是旧默认 v6 路径，换成页面默认的 v7；
 // 自定义路径不动；迁移后手动切回 v6 会被尊重，不再强改。
 if(!localStorage.getItem('composition_ui_v7_migrated')){
   if(/llamafactory_runs[\\/]composition_v6[\\/]?$/i.test(saved.adapter||'')) delete saved.adapter;
   localStorage.setItem('composition_ui_v7_migrated','1');
 }
 SETTINGS.forEach(k=>{ if(saved[k]===undefined)return;
   if(k==='demo')$('demo').checked=!!saved[k]; else $(k).value=saved[k]; });
}catch(e){}
function saveSettings(){ try{ const o={}; SETTINGS.forEach(k=>o[k]=k==='demo'?$('demo').checked:$(k).value);
 localStorage.setItem('composition_ui',JSON.stringify(o)); }catch(e){} }
SETTINGS.forEach(k=>$(k).addEventListener('change',saveSettings));

async function refreshModelStatus(){
 try{ const s=await (await fetch('/api/status')).json(); showModelStatus(s); return s; }
 catch(e){ $('mtext').textContent='查不到模型状态（服务没开？）'; }
}
function showModelStatus(s){
 modelLoaded=!!s.loaded;
 $('mdot').className='dot'+(s.loading?' loading':s.loaded?' on':'');
 $('mtext').textContent=s.loading?'模型加载中…（只加载这一次）'
  :s.loaded?`模型已加载常驻（${s.loaded_at||''} 加载，用时 ${s.last_load_seconds}s，共加载 ${s.load_count} 次）· 刷新页面/换照片都不用重载`
  :'模型还没加载，第一次点评约 1 分钟，之后常驻';
 if(!imgB64) $('status').textContent=s.loaded
   ?'模型已常驻，选一张照片直接点评。':'先选一张照片，第一次点评要加载模型约 1 分钟。';
}
refreshModelStatus();

function openPicker(){ file.value=''; file.click(); }  // 清空 value，选同一张也能触发
drop.onclick=openPicker;
$('preview').onclick=openPicker;
$('change').onclick=openPicker;
$('change2').onclick=()=>{ openPicker(); window.scrollTo({top:0,behavior:'smooth'}); };
// 拖拽到页面任意处、Ctrl+V 粘贴都能换图，不用刷新
document.ondragover=e=>{e.preventDefault();drop.classList.add('over')};
document.ondragleave=e=>{if(!e.relatedTarget)drop.classList.remove('over')};
document.ondrop=e=>{e.preventDefault();drop.classList.remove('over');pick(e.dataTransfer.files[0])};
document.onpaste=e=>{ const f=[...(e.clipboardData||{}).files||[]][0]; if(f)pick(f); };
file.onchange=()=>pick(file.files[0]);
function pick(f){ if(!f)return; const r=new FileReader();
 r.onload=()=>{imgB64=r.result; $('preview').src=imgB64; $('preview').style.display='block';
   drop.style.display='none'; $('change').style.display=''; $('go').disabled=false;
   $('result').style.display='none';
   $('status').textContent='已选：'+f.name+(modelLoaded?'（模型已常驻，点评不用等加载）':'')};
 r.readAsDataURL(f); }
$('preload').onclick=async()=>{
 saveSettings(); $('preload').disabled=true;
 $('mdot').className='dot loading'; $('mtext').textContent='模型加载中…（只加载这一次）';
 try{ const resp=await fetch('/api/preload',{method:'POST',headers:{'Content-Type':'application/json'},
   body:JSON.stringify({base:$('base').value,adapter:$('adapter').value,quant:$('quant').value})});
  const d=await resp.json(); if(!resp.ok)throw new Error(d.error||resp.status);
  showModelStatus(d.model_status);
  $('status').textContent=d.model_reused?'模型本来就常驻着，没重载。':'预加载完成，选照片直接点评。';
 }catch(e){ $('status').innerHTML='<span class="err">预加载出错：'+e.message+'</span>'; refreshModelStatus(); }
 $('preload').disabled=false;
};
const SIDE={left:'左',right:'右',top:'上',bottom:'下'};
const VERDICT={fix:['需要修改','fix'],keep:['保持不动','keep'],trade:['取舍型','trade']};
$('go').onclick=async()=>{
 saveSettings();
 $('go').disabled=true; $('change').disabled=true; $('result').style.display='none';
 $('status').textContent=$('demo').checked?'演示模式生成中…'
   :modelLoaded?'模型点评中（常驻模型，不用重载）…':'模型加载+点评中，第一次约 1 分钟，请稍等…';
 const poll=setInterval(refreshModelStatus,3000);
 try{
  const resp=await fetch('/api/analyze',{method:'POST',headers:{'Content-Type':'application/json'},
   body:JSON.stringify({image_b64:imgB64,base:$('base').value,adapter:$('adapter').value,
     quant:$('quant').value,demo:$('demo').checked})});
  const d=await resp.json();
  if(!resp.ok) throw new Error(d.error||resp.status);
  const [vt,vc]=VERDICT[d.parsed.verdict]||[d.parsed.verdict,'fix'];
  const sides=d.parsed.crop_sides.map(s=>SIDE[s]+(d.parsed.crop_amounts[s]?' '+Math.round(d.parsed.crop_amounts[s]*100)+'%':'')).join('、')||'无';
  $('meta').innerHTML=`<span class="badge ${vc}">${vt}</span> 裁切方向：${sides}`+
   (d.parsed.subject_phrase?` · 主体：${d.parsed.subject_phrase}`:'')+
   ` · 用时 ${d.seconds}s`+(d.vram_peak_gb?` · 显存峰值 ${d.vram_peak_gb}GB`:'')+
   (d.demo?' · 演示模式':d.model_reused?' · 常驻模型（未重载）':` · 本次加载 ${d.load_seconds}s`);
  $('suggestion').textContent=d.suggestion;
  $('annotated').src='data:image/jpeg;base64,'+d.annotated_b64;
  $('crop').src='data:image/jpeg;base64,'+d.crop_b64;
  $('dl').href='data:image/jpeg;base64,'+d.crop_b64;
  $('result').style.display='block';
  if(d.model_status)showModelStatus(d.model_status);
  $('status').textContent='完成。点「换一张照片」继续，模型常驻不用重载，也不用刷新页面。';
 }catch(e){ $('status').innerHTML='<span class="err">出错：'+e.message+'</span>'; refreshModelStatus(); }
 clearInterval(poll);
 $('go').disabled=false; $('change').disabled=false;
};
</script></body></html>"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        data = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")  # 刷新拿到新页面，模型在服务端不受影响
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            html = HTML.replace("__BASE__", DEFAULT_BASE).replace("__ADAPTER__", DEFAULT_ADAPTER)
            self._send(200, html, "text/html; charset=utf-8")
        elif self.path == "/api/status":
            self._send(200, json.dumps(model_status(), ensure_ascii=False))
        else:
            self._send(404, json.dumps({"error": "not found"}))

    def do_POST(self):
        if self.path not in ("/api/analyze", "/api/preload"):
            return self._send(404, json.dumps({"error": "not found"}))
        try:
            length = int(self.headers.get("Content-Length", 0))
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
            if self.path == "/api/preload":
                result = preload(payload)
            else:
                if not payload.get("image_b64"):
                    raise ValueError("没收到图片")
                result = analyze(payload)
            self._send(200, json.dumps(result, ensure_ascii=False))
        except Exception as e:  # 把错误原样回页面，方便定位路径/显存问题
            self._send(500, json.dumps({"error": f"{type(e).__name__}: {e}"}, ensure_ascii=False))


def main():
    ap = argparse.ArgumentParser(description="构图点评本地 UI")
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--no-browser", action="store_true", help="不自动打开浏览器")
    args = ap.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    url = f"http://127.0.0.1:{args.port}"
    print(f"构图点评 UI 已启动：{url}（Ctrl+C 退出）")
    if not args.no_browser:
        threading.Timer(0.8, webbrowser.open, args=(url,)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("已退出。")


if __name__ == "__main__":
    main()
