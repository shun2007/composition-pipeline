# Lens-0 串联执行步骤（魔搭 A10）

日期：2026-12-19。脚本：同目录 `pipeline.py`。顺序：先 CPU 准备，最后切 GPU 跑，跑完立即关 GPU。
红线：不用 12 条 held-out 调流水线参数；测试图用训练集之外的普通照片。

## 已核实事实（2026-12-19）

- 官方仓库：github.com/xiaomi-research/xiaomi-lens-0（Apache-2.0），推理入口 `infer.py`，
  Python API：`load_model_and_processor / build_inputs / generate_completion /
  parse_answer_bboxes / run_forward / split_answer_content`。
- 权重：HF `xiaomi-research/Xiaomi-Lens-0`；**魔搭 ID `SeerRay-Lab/Xiaomi-Lens-0`**
  （modelscope.cn/models/SeerRay-Lab/Xiaomi-Lens-0，官方 README 徽章直链）。
- 规模：4B（Qwen3.5-4B 基座 + mask decoder，约 4.62B 参数），bf16 权重约 **9.2GB**。
- 依赖：Python ≥3.10、CUDA + bf16 + **FlashAttention-2**，`requirements.txt`
  含 torch、**transformers 5.4**、flash-attn；装完再 `pip install -e .`。
  stock transformers 加载不了，必须用官方包的 `XiaomiLensQwen3_5ForConditionalGeneration`。
- 输入输出：图片 + 英文定位指令；输出文本里每个实例
  `<bbox>[x1, y1, x2, y2]</bbox><mask><|mask|></mask>`，坐标 0–1000 归一化；
  `<think>` 里的 mask 不算最终答案。官方推荐贪心解码。
- v6：adapter `/mnt/workspace/output/composition_v6`（r32），
  基座 `/mnt/workspace/models/Qwen2.5-VL-3B-Instruct`，eval_loss 2.0785。

## 预计显存（A10 24GB，串行加载）

- v6 阶段：基座 bf16 约 6–7GB + adapter 0.2GB + 激活，峰值约 8GB。
- Lens 阶段：权重 9.2GB + KV/激活/mask decoder，长边压到 1280 时峰值约 11–14GB。
- 两阶段子进程隔离、进程退出释放显存，峰值取两者最大值，24GB 够用。
  不要把两模型同时加载（合计逼近上限且 transformers 版本冲突）。

## CPU 阶段准备（不开 GPU 额度）

1. 上传 `pipeline.py` 到 `/mnt/workspace/`，测试图放 `/mnt/workspace/pipeline_test/`（3–5 张）。
2. 下 Lens 权重（约 9.2GB，CPU 阶段下好，GPU 阶段不浪费额度等下载）：
   ```bash
   pip install modelscope -i https://mirrors.cloud.aliyuncs.com/pypi/simple/
   python -c "from modelscope import snapshot_download; snapshot_download('SeerRay-Lab/Xiaomi-Lens-0', local_dir='/mnt/workspace/models/Xiaomi-Lens-0')"
   du -sh /mnt/workspace/models/Xiaomi-Lens-0   # 应约 9.2GB，核对 config.json 存在
   ```
3. 拿官方代码（GitHub 在魔搭上可能慢，先试浅克隆；太慢就改本地下 zip 上传）：
   ```bash
   cd /mnt/workspace && git clone --depth 1 https://github.com/xiaomi-research/xiaomi-lens-0.git
   grep -n "flash_attention\|attn_implementation" xiaomi-lens-0/infer.py xiaomi-lens-0/src/xiaomi_lens/*.py | head
   ```
   上面 grep 是确认官方代码是否写死 FlashAttention-2（决定 flash-attn 装不上时的退路）。
4. 建两个 venv（依赖隔离，pip 包不跨实例持久化，/mnt/workspace 里的 venv 随工作区保留）：
   ```bash
   python -m venv /mnt/workspace/venv_lens
   /mnt/workspace/venv_lens/bin/pip install -r /mnt/workspace/xiaomi-lens-0/requirements.txt -i https://mirrors.cloud.aliyuncs.com/pypi/simple/
   /mnt/workspace/venv_lens/bin/pip install -e /mnt/workspace/xiaomi-lens-0 --no-deps
   python -m venv /mnt/workspace/venv_v6
   /mnt/workspace/venv_v6/bin/pip install "transformers>=4.49,<5" peft accelerate pillow -i https://mirrors.cloud.aliyuncs.com/pypi/simple/
   ```
   torch 用实例自带版本时加 `--system-site-packages` 建 venv，避免重下几个 GB；
   先 `python -c "import torch; print(torch.__version__, torch.version.cuda)"` 核对。
5. CPU 上先验脚本逻辑（不跑模型）：`python -m py_compile /mnt/workspace/pipeline.py`。

## GPU 阶段（用户过滑块后）

```bash
nvidia-smi   # 确认 A10 24GB
cd /mnt/workspace
python pipeline.py --image pipeline_test/test1.jpg \
  --python-v6 /mnt/workspace/venv_v6/bin/python \
  --python-lens /mnt/workspace/venv_lens/bin/python
```

- 先跑 1 张冒烟：看 v6 建议是否正常、Lens 主体框是否框对、JSON 里显存峰值。
- 冒烟通过再批量跑其余测试图；结果在 `/mnt/workspace/pipeline_out/`
  （`*_annotated.jpg` 画框图、`*_crop.jpg` 裁切图、`*_result.json`）。
- 跑完打包结果下载，**立即关 GPU**，报告剩余额度。

## 风险点

1. **flash-attn 安装**：requirements 含 flash-attn，魔搭镜像未必有匹配 torch/CUDA 的 wheel，
   源码编译可能耗时 20 分钟以上甚至失败。退路：先 grep 官方代码是否写死 FA2；
   社区实测 SDPA 与 FA2 框结果一致（mask IoU ≥0.997），若代码可改 attn 实现，
   改 SDPA 跑通优先，别在装包上烧 GPU 额度——装包尽量在 CPU 阶段完成。
2. **transformers 5.4 冲突**：Lens 必须 5.4，v6 的 Qwen2.5-VL/peft 在 5.x 未验证，
   所以双 venv + 子进程隔离，不要试图一个环境装全部。
3. **Lens 框抽象保留区域未经验证**：它擅长框真实物体。pipeline 默认先框主体（可靠），
   保留区域框只作尝试，校验（面积 0.25–0.98、含主体中心）不过就回退规则裁切，
   JSON 里 `final_crop_source` 写明来源，演示时别把规则兜底说成 Lens 框的。
4. **v6 建议解析**：裁切方向靠正则抽，抽不到方向时只框主体、不裁切（verdict=fix 但
   crop_sides 为空时规则框=全图）。冒烟时重点看解析对不对，必要时改 V6_PROMPT，
   但不要拿 held-out 调。
5. **大图显存**：Lens 输入长边已压 1280；mask decoder 在无 FA2 时注意力矩阵随像素涨，
   不要调大 `--lens-max-side`。
6. **权重下载完整性**：9.2GB 下载中断会留残文件，跑前核对 `du -sh` 和 config.json；
   pipeline 里 `ensure_lens_weights` 只查 config.json，残缺权重会在加载时报错，
   报错先删目录重下，不要反复重试烧额度。
7. **GitHub 克隆慢**：魔搭上 clone GitHub 历史上很慢，CPU 阶段先做，失败改上传 zip。
