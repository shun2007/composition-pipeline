# 构图串联 UI（composition_ui_pipeline）

串联系统的前端页面：上传/拖拽照片 → 显示 v7 构图建议 → 绿框 Lens 主体、红框保留区（框外压暗）→ 裁切成品可下载。成品图无框，带框的只是预览。

## 运行

- Windows 双击 `start.bat`（用 `%USERPROFILE%\LLaMA-Factory\.venv` 的 Python），或 `python app.py --port 8081`
- 浏览器打开 http://127.0.0.1:8081 （与本地 v7 UI 的 8080 不冲突）

## 两种模式

- **演示模式**：模拟 Lens 框，先验证页面交互，不需要 GPU/模型。
- **魔搭中继模式**：填中继地址后 POST `{image_b64}`，响应需 `{suggestion, subject_box_1000, keep_box_1000, parsed}`；无保留框时前端规则兜底。

## 注意：中继登录态限制

魔搭 DSW 不是公开 API 服务器，其端口代理地址需要阿里云登录态。本地页面发请求带不了浏览器登录 cookie，会被拦到登录页，所以**本地 UI 不能直连魔搭 DSW 中继**。可行做法：

1. 串联页面直接开在魔搭 DSW 里，浏览器（已登录）打开测；或
2. 在有公网地址、带鉴权的自有 GPU 服务器上部署 `pipeline/pipeline.py` 的服务层，再把地址填进中继模式；或
3. 本地显卡够大时把 Lens-0 下载到本地，与 v7 在同一台机器串联（见仓库 README 的显存条件）。
