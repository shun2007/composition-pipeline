#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""构图串联本地 UI：上传 -> v7建议+Lens主体/保留框 -> 裁切。
模式：演示（模拟框）/ 魔搭中继（POST relay_url，预留接口）。
中继请求 JSON: {image_b64}
中继响应 JSON: {suggestion, subject_box_1000:[x1,y1,x2,y2]|null,
 keep_box_1000:[...]|null, parsed:{verdict,crop_sides,crop_amounts,subject_phrase}}
启动 start.bat 或 python app.py --port 8081
"""
import argparse, base64, io, json, os, sys, threading, time, urllib.request, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from core import parse_suggestion, rule_crop_box, box_to_pixels
DEMO="主体是画面中间的人。建议从底部裁掉约20%，保留人物完整姿态。"
def b64(img):
 buf=io.BytesIO(); img.save(buf,format="JPEG",quality=92); return base64.b64encode(buf.getvalue()).decode()
def annotate(image, subject, keep):
 from PIL import Image, ImageDraw
 w,h=image.size; kp=box_to_pixels(keep,w,h)
 blended=Image.blend(image, Image.new("RGB",(w,h),(0,0,0)),0.45)
 blended.paste(image.crop(tuple(kp)),(kp[0],kp[1])); d=ImageDraw.Draw(blended); lw=max(3,w//300)
 d.rectangle(kp,outline=(255,60,60),width=lw)
 if subject: d.rectangle(box_to_pixels(subject,w,h),outline=(60,220,90),width=lw)
 return blended, image.crop(tuple(kp))
def analyze(p):
 from PIL import Image
 t0=time.time(); raw=base64.b64decode(p["image_b64"].split(",")[-1]); image=Image.open(io.BytesIO(raw)).convert("RGB")
 mode=p.get("mode") or "demo"; relay=(p.get("relay_url") or os.environ.get("PIPELINE_RELAY_URL","")).strip()
 if mode=="relay":
  if not relay: raise ValueError("填魔搭中继地址，或先用演示模式")
  req=urllib.request.Request(relay,data=json.dumps({"image_b64":p["image_b64"]}).encode(),headers={"Content-Type":"application/json"})
  with urllib.request.urlopen(req,timeout=600) as r: d=json.loads(r.read().decode())
  suggestion=d["suggestion"]; subject=d.get("subject_box_1000"); keep=d.get("keep_box_1000"); parsed=d.get("parsed") or parse_suggestion(suggestion); source="魔搭中继 v7+Lens"
 else:
  suggestion=DEMO; parsed=parse_suggestion(suggestion); subject=[350,150,650,850]; keep=None; source="演示模拟框（非真Lens）"
 if not keep: keep=rule_crop_box(subject,parsed["crop_sides"],parsed["verdict"],parsed.get("crop_amounts"))
 ann,crop=annotate(image,subject,keep)
 return {"suggestion":suggestion,"parsed":parsed,"subject_box_1000":subject,"keep_box_1000":keep,"annotated_b64":b64(ann),"crop_b64":b64(crop),"seconds":round(time.time()-t0,1),"source":source}
HTML=r"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8"><title>构图串联 · v7+Lens</title>
<style>body{font-family:"Microsoft YaHei",sans-serif;background:#14161a;color:#e8eaed;margin:0}.wrap{max-width:1100px;margin:auto;padding:20px}.card{background:#1e2126;border:1px solid #2e3238;border-radius:12px;padding:16px;margin-bottom:14px}#drop{border:2px dashed #3c4048;border-radius:12px;padding:34px;text-align:center;cursor:pointer;color:#9aa0a6}#preview{max-width:100%;max-height:380px;display:none;margin:auto}input,select{width:100%;box-sizing:border-box;background:#14161a;color:#e8eaed;border:1px solid #3c4048;border-radius:8px;padding:8px}button{background:#8ab4f8;border:0;border-radius:8px;padding:11px 26px;font-weight:600;cursor:pointer;margin-top:12px}.imgs{display:flex;gap:14px;flex-wrap:wrap}.imgs figure{flex:1;min-width:300px;margin:0}.imgs img{width:100%;border-radius:8px}figcaption{color:#9aa0a6;text-align:center;font-size:13px}#sug{white-space:pre-wrap;line-height:1.7}</style></head><body><div class="wrap">
<h1>构图串联 · v7 + Lens</h1><p style="color:#9aa0a6">绿框主体，红框保留，框外裁掉。演示先验页面，魔搭中继通了填地址切真串联。</p>
<div class="card"><div id="drop">拖照片到这里或点击选择<input type=file id=file accept=image/* hidden></div><img id=preview>
<label>模式</label><select id=mode><option value=demo>演示模式（模拟Lens框）</option><option value=relay>魔搭中继（真 v7+Lens）</option></select>
<label>魔搭中继地址（预留，GPU服务起好后填）</label><input id=relay placeholder="http://.../analyze">
<button id=go disabled>开始串联点评</button><div id=status>先选照片。</div></div>
<div class="card" id=result style="display:none"><div id=meta></div><p id=sug></p><div class=imgs>
<figure><img id=ann><figcaption>绿=主体 红=保留</figcaption></figure>
<figure><img id=crop><figcaption>裁切成品 · <a id=dl download=crop.jpg style=color:#8ab4f8>下载</a></figcaption></figure></div></div></div>
<script>let img=null;const $=id=>document.getElementById(id);
$('drop').onclick=()=>$('file').click();document.ondragover=e=>e.preventDefault();
document.ondrop=e=>{e.preventDefault();pick(e.dataTransfer.files[0])};$('file').onchange=()=>pick($('file').files[0]);
function pick(f){if(!f)return;const r=new FileReader();r.onload=()=>{img=r.result;$('preview').src=img;$('preview').style.display='block';$('drop').style.display='none';$('go').disabled=false;$('status').textContent='已选 '+f.name};r.readAsDataURL(f)}
$('go').onclick=async()=>{$('go').disabled=true;$('status').textContent='串联中…';
try{const resp=await fetch('/api/analyze',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({image_b64:img,mode:$('mode').value,relay_url:$('relay').value})});
const d=await resp.json();if(!resp.ok)throw new Error(d.error);
$('meta').textContent=d.source+' · '+d.parsed.verdict+' · '+d.seconds+'s';$('sug').textContent=d.suggestion;
$('ann').src='data:image/jpeg;base64,'+d.annotated_b64;$('crop').src='data:image/jpeg;base64,'+d.crop_b64;$('dl').href=$('crop').src;
$('result').style.display='block';$('status').textContent='完成。';}catch(e){$('status').textContent='出错：'+e.message}$('go').disabled=false};
</script></body></html>"""
class H(BaseHTTPRequestHandler):
 def log_message(self,*a): pass
 def send_(self,code,body,ct="application/json; charset=utf-8"):
  data=body.encode();self.send_response(code);self.send_header("Content-Type",ct);self.send_header("Content-Length",str(len(data)));self.end_headers();self.wfile.write(data)
 def do_GET(self): self.send_(200,HTML,"text/html; charset=utf-8") if self.path in("/","/index.html") else self.send_(404,'{"error":"not found"}')
 def do_POST(self):
  try:
   p=json.loads(self.rfile.read(int(self.headers.get("Content-Length",0))).decode())
   self.send_(200,json.dumps(analyze(p),ensure_ascii=False))
  except Exception as e: self.send_(500,json.dumps({"error":f"{type(e).__name__}: {e}"},ensure_ascii=False))
if __name__=="__main__":
 ap=argparse.ArgumentParser();ap.add_argument("--port",type=int,default=8081);a=ap.parse_args()
 print(f"串联UI http://127.0.0.1:{a.port}");threading.Timer(.8,webbrowser.open,args=(f"http://127.0.0.1:{a.port}",)).start()
 ThreadingHTTPServer(("127.0.0.1",a.port),H).serve_forever()
