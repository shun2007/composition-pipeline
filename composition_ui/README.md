# 构图点评本地 UI（v7 + 规则裁切）

上传照片 → v7 微调模型给长版建议 → 解析出裁切方向和裁切量 → 规则画框 → 裁切成品图。
全程在自己电脑跑，不用 Lens、不用魔搭额度。

## 怎么用

1. 把整个 `composition_ui` 文件夹拷到电脑上（放哪都行，比如 `%USERPROFILE%\LLaMA-Factory\composition_ui`）。
2. 双击 `start.bat`（自动用 LLaMA-Factory 的 `.venv`，浏览器自动打开 http://127.0.0.1:8080）。
3. 拖照片进去（或点击选择、Ctrl+V 粘贴），点「开始点评」。第一次要加载模型约 1 分钟。
4. 看结果：判定（需要修改/保持不动/取舍型）、裁切方向、建议全文、画框图（红框内保留、框外压暗）、裁切图（可下载）。
5. 换照片点「换一张照片」（预览图/结果下方都有），或直接把新图拖进页面，不用刷新。
   模型常驻在服务端：刷新页面、换照片都不重载，页面顶部状态条会显示「模型已加载常驻」；
   设置（adapter/基座/量化）存在浏览器里，刷新不丢。也可以先点「预加载模型」。
   只有改了 adapter/基座/量化方式，下一次点评才会重载。关掉终端窗口模型才卸载。

## adapter 路径

默认指向 `~/LLaMA-Factory/llamafactory_runs/composition_v7`（权重不随仓库分发，需自行放置）。没有 adapter 时可勾「演示模式」验证页面，或在页面改成已有 adapter 路径；留空为纯基座。

## 页面上能调的

- **adapter 路径**：默认 v7，可换 v3/v4/v5/v6 对比效果；留空 = 纯基座（没微调）。换路径后下一次点评自动重载模型。
- **加载方式**：8GB 显存选 4bit（推荐，峰值约 3-4GB）；bf16 约 7-8GB，贴近上限。
- **基座路径**：默认 `%USERPROFILE%\.cache\modelscope\models\Qwen--Qwen2.5-VL-3B-Instruct\snapshots\master`。

## 文件说明

- `app.py` — 服务 + 页面（标准库 http.server，零额外 Web 依赖）
- `core.py` — 建议解析 + 规则裁切框（与 `../pipeline.py` 同一份逻辑）
- `start.bat` — 双击启动（纯 ASCII，用 `%USERPROFILE%` 定位 LLaMA-Factory 的 `.venv`；找不到会报错停下，不会回退系统 Python）
- `requirements.txt` — 依赖清单（LLaMA-Factory 环境里基本都有）
- `test_parse.py` — 解析规则测试（含冒烟三张真实建议），`python test_parse.py`

## 注意

- 裁切框是规则算的：按建议方向收边，有明确裁切量（10%、五分之一）用那个量，没有就每侧 22%。
  本地没有 Lens 主体框，所以不会避让主体位置，框偏了以建议文字为准。
- 判定为「保持不动」时不裁切，裁切图 = 原图。
- 端口被占就改：`python app.py --port 8090`。
