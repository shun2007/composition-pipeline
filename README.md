# Composition Pipeline — 构图专家串联系统

[![Release](https://img.shields.io/github/v/release/shun2007/composition-pipeline)](https://github.com/shun2007/composition-pipeline/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-%3E%3D3.10-blue.svg)](pyproject.toml)

照片构图点评串联系统（Judge-IR）：微调视觉模型（Judge，构图专家）先判断该不该裁、裁哪边、裁多少，并把判断写成结构化的 **Edit IR**；代码解析/校验 Edit IR 后，Xiaomi Lens-0 再按其中的主体/保留区落到像素上框位，最后代码校验框并裁切出图。Judge 的长版文字仍保留给人看，真正传给下游执行的是 Edit IR，不再靠执行端从散文里猜。

**一句话：v7 Judge 出主意并写 Edit IR，解析器把关，Lens-0 是手，负责框位。**

![原图与裁切成品对比：风景 fix、特写花 keep](assets/demo.jpg)

*2026-12-22 串联验收两图：风景判定 fix（顶部裁 15%、底部裁 10%），特写花判定 keep 不裁。成品干净无框。*

![六例拼图：原图→裁切成品](assets/examples.jpg)

*六例（左原图、右成品）：风景/特写花为 v7+Lens-0 串联验收；人像/夜景/建筑/动物为模型判定记录（未跑串联，不标标注框），裁切按记录比例重裁生成。keep 类不裁，原样保留。*

![三件套：原图、annotated 主体框、成品](assets/triple.jpg)

*三件套示例（风景，串联验收）：原图 → annotated（绿=Lens-0 主体框，红=裁切区）→ 成品无框。判定与框坐标见图下文字。*

## News

- 2027-01-01：流程更新为 Judge-IR——Judge 判断落成 Edit IR（`edit-ir/1`），新增解析器 `composition_pipeline/edit_ir.py`（`parse_edit_ir` / `to_legacy`）；旧长版建议解析 `parse_suggestion` 原样保留作兜底，现有 UI/串联不破坏。不含数据集。
- 2027-01-01: Paper v2 - merged + technical report PDFs in https://github.com/shun2007/composition-pipeline/releases/tag/paper-v2; paper-v1 unchanged.
- 2026-12-25: Paper (final) - [PDF](https://github.com/shun2007/composition-pipeline/releases/download/paper-v1/composition-paper-final.pdf)
- 2026-12-25：公开 v7 adapter——GitHub Release [adapter-v7](https://github.com/shun2007/composition-pipeline/releases/tag/adapter-v7) 提供 8 个分卷（part00–part07），合并解压到 `output/composition_v7` 使用；训练数据不公开。
- 2026-12-23：发布 v0.1.0——pip 软件包、GitHub Release 安装包与容器镜像（GitHub Packages）；README 增加多例拼图、三件套与方法流程图；A/B/C 小对比评测表定版入 README（合理率助手判定、非盲评）。
- 2026-12-22：仓库公开；v7+Lens-0 串联验收完成（风景 fix、特写花 keep）；本地 UI 与串联 UI 入仓。

## 系统架构（Judge-IR / Edit IR）

![方法流程图](assets/method.png)

```
照片
 └─ 阶段1  Judge：Qwen2.5-VL-3B-Instruct + composition_v7 LoRA adapter（判断）
 │         → 长版建议（给人看）+ Edit IR（给机器执行，edit-ir/1）
 │           verdict fix / keep / trade + ops 裁切方向与比例
 │           + subject 主体 + keep/remove 保留/去除区域 + reason
 └─ 阶段2  Edit IR 解析/校验：composition_pipeline/edit_ir.py
 │         parse_edit_ir() 校验版本/verdict/边/比例（单边 ≤45%），
 │         非法即抛 EditIRError；to_legacy() 投影回旧解析 dict 形状
 │         （verdict/crop_sides/crop_amounts/subject_phrase），下游零改动
 └─ 阶段3  Xiaomi Lens-0（官方版，grounding 框位）
 │         → 按 Edit IR 的 subject/keep 框主体框（绿）+ 保留区域框（红，尝试）
 └─ 阶段4  代码校验（面积、边界、含主体中心）→ 按 Edit IR ops 裁切出图
           校验不合格 / Lens 未返回保留框 → 规则裁切兜底（rule_fallback，结果中明示）
           Judge 未给 Edit IR / 解析失败 → 旧长版建议解析 parse_suggestion 兜底
```

### Edit IR（`edit-ir/1`）

Judge 在长版建议末尾附一个 `edit-ir` 代码块（或直接输出 JSON）；解析器也接受裸 JSON、dict，以及简写 `"crop": {"top": 0.15}`。`amount` 为该边比例（0.15 = 15%，`"15%"` / `15` 自动归一）：

````markdown
```edit-ir
{
  "version": "edit-ir/1",
  "verdict": "fix",
  "subject": "the woman in red",
  "keep": ["woman in red", "sky"],
  "remove": ["traffic cone"],
  "ops": [
    {"op": "crop", "side": "top", "amount": 0.15},
    {"op": "crop", "side": "bottom", "amount": 0.10}
  ],
  "reason": "上下杂物，主体须完整保留"
}
```
````

```python
from composition_pipeline import parse_edit_ir, to_legacy, EditIRError

try:
    ir = parse_edit_ir(judge_text)   # 校验 + 归一化，非法抛 EditIRError
    legacy = to_legacy(ir)           # 与 core.parse_suggestion 同形状
    # {"verdict": "fix", "crop_sides": ["top", "bottom"],
    #  "crop_amounts": {"top": 0.15, "bottom": 0.1}, "subject_phrase": "the woman in red"}
except EditIRError:
    legacy = parse_suggestion(judge_text)  # 旧路径兜底，行为不变
```

约束：`keep` 不带裁切 ops；`fix`/`trade` 至少一条 crop op；同一边不重复；未知 verdict/op/边直接报错，不静默乱裁。解析器纯标准库、无 I/O。

输出三件，互不混淆：

- **裁切成品图**：干净无框，可直接使用/下载；
- **annotated 预览图**：带主体绿框/保留红框，只用于看框位；
- **result.json**：建议原文、Edit IR（解析后）与解析结果、主体/保留框坐标、最终裁切框与来源（lens / rule_fallback）。

两个模型串行加载、不同时占显存。

## 安装（pip 软件包）

```bash
# 从 GitHub Release 下载 wheel 装（发布后可用，版本号按最新 Release 改）
pip install https://github.com/shun2007/composition-pipeline/releases/download/v0.1.0/composition_pipeline-0.1.0-py3-none-any.whl
# 或从 GitHub 直接装
pip install git+https://github.com/shun2007/composition-pipeline.git
# 或克隆后本地装
git clone https://github.com/shun2007/composition-pipeline.git
cd composition-pipeline && pip install .
# 推理依赖（transformers/peft/accelerate/bitsandbytes）；torch 须按显卡从 PyTorch 官网装 CUDA 版
pip install ".[inference]"
```

容器版（GitHub Packages，出现在仓库「Packages」页）：

```bash
docker pull ghcr.io/shun2007/composition-pipeline:latest
docker run --rm -p 8080:8080 ghcr.io/shun2007/composition-pipeline:latest
# 浏览器打开 http://127.0.0.1:8080（镜像只含代码，权重/adapter/CUDA torch 不在内，见下）
```

> 说明：GitHub Packages 没有 PyPI 注册表，Python 包不能用 twine 发布到那里。
> 所以 wheel/sdist 发到 GitHub Release 供下载安装，容器镜像发到 GitHub Packages（ghcr.io）。

### 发布新版（维护者）

1. 改 `pyproject.toml` 的 `version`（如 `0.2.0`），提交推送；
2. 打同名标签并推送：`git tag v0.2.0 && git push origin v0.2.0`；
   或在仓库 Actions 页手动运行 `Publish package`，填标签 `v0.2.0`；
3. 工作流（`.github/workflows/publish.yml`）自动构建 wheel/sdist、冒烟测试、
   创建 Release 附上安装包，并把容器镜像推到 `ghcr.io/shun2007/composition-pipeline`。
   标签与 `pyproject.toml` 版本不一致时工作流会直接报错停下。

装完四个命令：

```bash
composition-pipeline check    # 首次运行先跑：检查权重/adapter 是否就位，缺失打印官方下载说明
composition-pipeline ui       # 本地 v7 UI，http://127.0.0.1:8080（等价 composition-ui）
composition-pipeline pipeline --image test.jpg   # 串联脚本，参数见 pipeline --help
composition-pipeline parse "建议从底部裁掉约五分之一"   # 无权重验证解析
```

**权重不随包分发**（基座约 7GB、Lens-0 约 8.7GB）：基座 `Qwen/Qwen2.5-VL-3B-Instruct` 与 Lens-0（ModelScope `SeerRay-Lab/Xiaomi-Lens-0`、代码 GitHub `xiaomi-research/xiaomi-lens-0`）从官方渠道自备；v7 LoRA adapter 已公开在 GitHub Release [adapter-v7](https://github.com/shun2007/composition-pipeline/releases/tag/adapter-v7)（约 214MB，不含训练数据），拆为 8 个分卷 `composition_v7_adapter.zip.part00`–`part07`；全部下载到同一目录后合并解压到 `output/composition_v7`：

```bash
cat composition_v7_adapter.zip.part* > composition_v7_adapter.zip && unzip composition_v7_adapter.zip -d output/composition_v7
```

解压后在页面填 adapter 路径 `output/composition_v7`，或设 `COMPOSITION_ADAPTER=output/composition_v7`（基座/Lens 路径同理 `COMPOSITION_BASE` / `COMPOSITION_LENS_MODEL`）。没有 adapter 可先用 UI 演示模式验证页面。只跑本地 UI 不需要 Lens-0。

## 目录

- `composition_pipeline/edit_ir.py` — Edit IR 解析器（Judge-IR 契约）：`parse_edit_ir` / `to_legacy` / `dump_edit_ir` / `EditIRError`，纯标准库。
- `composition_ui/` — 本地 v7 UI（Windows）：上传照片 → v7 建议 → 解析 → 规则画框/裁切。双击 `start.bat`，http://127.0.0.1:8080 。详见其 README。
- `composition_ui_pipeline/` — 串联 UI：上传照片 → v7 建议 + Lens 主体/保留框预览 → 成品下载。双击 `start.bat`，http://127.0.0.1:8081 。含演示模式与中继模式，详见其 README。
- `pipeline/pipeline.py` — 串联脚本（默认 composition_v7 → Lens-0 → 校验/兜底），双 venv 子进程隔离依赖，CLI 逐图运行。
- `docs/` — 流水线方案与 Lens-0 串联执行步骤。

## 验收记录（2026-12-22，ModelScope A10 24GB）

两张测试图逐图跑通（EXIT=0）：

| 图 | v7 判定 | Lens 主体框 | Lens 保留框 | 最终裁切 |
|---|---|---|---|---|
| 风景 | fix：顶部裁 15%、底部裁 10% | 准（中间偏下湖面） | 未返回 | 规则兜底裁切，不切主体 |
| 特写花 | keep | 满幅（花心与花瓣） | 未返回 | 不裁，原样保留 |

结论：串联链路成立——v7 判断方向/比例正确、Lens 主体框准、keep 不乱裁。已知短板：Lens 保留区域框是抽象目标，本次未返回，靠规则兜底完成裁切（结果正确且明示来源）；改进保留区查询/解析是下一步。

## A/B/C 小对比评测（20 图，2026-12-22 实测；合理率定版 2026-12-23）

三组同图、同 v7 建议，只差裁切方式：A 纯规则裁切（不用 Lens-0 框位修正）；B 当前串联流水线（v7 判断 → Lens-0 框主体/保留区 → 校验裁切）；C 串联 + 增强裁切脚本（keep 强制保留、主体贴边放宽、v7 不确定时 Lens 复核，只改裁切脚本，未重训）。

| 指标 | A 纯规则 | B 串联 | C 串联+增强 |
|---|---|---|---|
| 图片数 / verdict | 20 / keep 12 · fix 8 | 20 / keep 12 · fix 8 | 20 / keep 12 · fix 8 |
| 主体保留率（均值） | 100.00% | 99.89% | 99.95% |
| 最终裁切面积（均值，占原图） | 90.9% | 83.5% | 85.0% |
| 裁切来源 | rule_only 20 | rule_fallback 15 / lens_keep 5 | keep_forced 12 / lens_keep 4 / rule_edge 3 / lens_edge 1 |
| 运行耗时 | 约 3.29 s（离线由 B 结果推导，未重复推理） | 1525 s | 1380 s |
| 合理率（助手判定，非盲评） | **80%（16/20）** | **85%（17/20）** | **90%（18/20）** |

> 合理率性质：**助手判定，非盲评**。依据主体保留率、裁切面积（冗余去除程度）、贴边修正效果三项客观指标综合定版，非逐图人工盲评计数；引用时应写「助手判定合理率（非盲评，基于客观指标）」。20 张为探路对比，不作显著性结论。

判定依据：A 主体保留 100% 不裁坏，但面积 90.9% 裁得太保守、冗余没去干净；B 面积 83.5% 裁到位、Lens 保留区 5 张生效，主体保留 99.89%，个别贴边图裁得偏紧；C 贴边 2 张放宽修正（01 人像 73.9%→83.6%、14 主体贴边狗 52.6%→71.9%，其余 18 张与 B 相同、verdict 翻转 0），主体保留回升 99.95%，keep 强制保留避免误裁。

结论：串联优势不大但成立（80% → 85% → 90%，差距在裁切积极程度与边界修正，不在 verdict 判断）；卖点是贴边/边界修正个案；12 张 keep 三组均未乱裁。下一步扩数据到 3000（重点 macro/竖图/贴边）训 v8 后复跑对比。

## 本地运行条件

- **只跑 v7（本地 UI）**：8GB 显存可跑，默认 4bit 量化。前置：CUDA 版 torch、transformers>=4.49,<5、peft、accelerate、pillow，4bit 另需 bitsandbytes。
- **本地串联（v7 + Lens-0）**：Lens-0 官方 bf16 权重约 8.6–9.2GB，**12GB 以上显存才稳**；8GB 显存需量化（int8/int4）或 CPU 卸载一部分，理论可塞入但更慢、效果可能打折。把 Lens-0 下载到本地且显存支持时，本地 UI 即可一键串联。
- **云端串联**：24GB GPU（如 ModelScope A10）串行加载两模型，无显存压力。

### 中继限制（重要）

魔搭 DSW 不是公开 API 服务器，其端口代理需要阿里云登录态，本地 UI 发请求带不了登录 cookie，**本地 UI 不能直连魔搭 DSW 中继**。串联页面要么开在 DSW 里用已登录浏览器打开，要么部署到自有公网 GPU 服务器。详见 `composition_ui_pipeline/README.md`。

## 运行

本地 v7 UI：

1. 准备基座 Qwen2.5-VL-3B-Instruct（ModelScope/Hugging Face 官方渠道）；v7 LoRA adapter 从 GitHub Release [adapter-v7](https://github.com/shun2007/composition-pipeline/releases/tag/adapter-v7) 下载 8 个分卷，合并解压到 `output/composition_v7`（命令见上）。
2. `cd composition_ui && python app.py`（或 Windows 双击 `start.bat`）。
3. 页面填基座/adapter 路径（默认 `~/.cache/modelscope/...` 与解压后的 `output/composition_v7`），拖入照片点「开始点评」。无 adapter 可先用演示模式验证页面。

串联脚本（云端/大显存本地）：

```bash
python pipeline/pipeline.py --image test.jpg \
    --python-v6 /path/to/venv_v6/bin/python \
    --python-lens /path/to/venv_lens/bin/python
```

路径参数 `--base / --adapter / --lens-model / --lens-repo / --out-dir` 均可覆盖默认值（adapter 默认 composition_v7）。Lens-0 权重与代码从官方渠道获取（ModelScope `SeerRay-Lab/Xiaomi-Lens-0`、GitHub `xiaomi-research/xiaomi-lens-0`），按其许可使用；Lens 模型本身未作任何更改（仅推理注意力实现可按硬件选 sdpa/FlashAttention）。环境搭建见 `docs/Lens0串联执行步骤.md`。

## 仓库不包含（需自备）

基座/Lens-0 权重与任何密钥不随仓库分发，使用者需从官方渠道自备；v7 LoRA adapter 通过 GitHub Release [adapter-v7](https://github.com/shun2007/composition-pipeline/releases/tag/adapter-v7) 分卷下载、合并解压到 `output/composition_v7` 使用。训练/验证/held-out 数据集不公开、不随仓库分发（见 `.gitignore`）。held-out 数据不得用于流水线调参。`assets/` 示例图为已验收测试图的对比拼图，非训练/held-out 数据。

## 状态

- v7（1091 条训练数据，QLoRA r32，eval_loss 2.0748）本地 UI 已跑通；特写满幅图正确判定 keep 不裁。
- 2026-12-22 串联验收完成（见上表）：主体框准、规则兜底裁切正确；Lens 保留框未返回，为已知待改进项。
- 本地一键串联取决于显卡：12GB+ 直接跑，8GB 待量化/卸载方案验证。

## 引用

```bibtex
@software{shun2007_composition_pipeline_2026,
  author  = {shun2007},
  title   = {Composition Pipeline: Judge-Grounder Photo Composition Cropping},
  year    = {2026},
  version = {0.1.0},
  url     = {https://github.com/shun2007/composition-pipeline}
}
```

## 许可

本仓库代码采用 [MIT 许可](LICENSE)；基座模型、Lens-0 权重与代码各自遵循其官方许可。v7 LoRA adapter 通过 GitHub Release [adapter-v7](https://github.com/shun2007/composition-pipeline/releases/tag/adapter-v7) 公开下载；数据集不公开。
