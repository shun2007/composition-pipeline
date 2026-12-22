# MANIFEST — composition-pipeline GitHub 打包清单

生成：2026-12-22（串联版更新：新增 composition_ui_pipeline 串联 UI，README 补架构/验收/显存/中继限制）。未上传 GitHub，待确认仓库名/可见性/许可。

| 文件 | 字节 | SHA256 |
|---|---:|---|
| .gitignore | 309 | `9c3f86e96504e54f745eabf1324d7f74c2ab61523cef7f3fbeb5c2e935f823ac` |
| README.md | 5465 | `e7af1ad75e288be79c8400d872f68a99550143547f16d159370983516b5adb34` |
| composition_ui/README.md | 2806 | `e4fa0361e54c4ddc458e36c9132f2110bb1a6b46ee79665bde7d66067fcfb67b` |
| composition_ui/app.py | 23577 | `c7c8887c28ffa5f2b0da5547c49c9d10a9f6a0dfce6f9cb98c81f319ea88120c` |
| composition_ui/core.py | 8173 | `04855bcb0f276cc60bfd15fa7d41ae919950d648167af249fcc5abb360c7d3f2` |
| composition_ui/requirements.txt | 316 | `aef81f4fbf5bad8f85a1a0e076839a4a420111f3eb945c483ec4744036e72aa9` |
| composition_ui/start.bat | 805 | `bf44957ed5550209cfe942334ab7f00882d8171789e9dc2a14aa6098a50e9103` |
| composition_ui/test_parse.py | 4166 | `fd23534fe5ba41312ecae17714ea9239024d35feb0e1f9e858fa36ccb6473111` |
| composition_ui_pipeline/README.md | 1366 | `394f897e12f29fa882923cac6b62a3e6635ec5481d1e728d65b10c2fe3f7eb4f` |
| composition_ui_pipeline/app.py | 7019 | `ce23c5fd9e40ef045b23e659128dcb56c407a39bd956d6de50ca8b71d90cd839` |
| composition_ui_pipeline/core.py | 8173 | `04855bcb0f276cc60bfd15fa7d41ae919950d648167af249fcc5abb360c7d3f2` |
| composition_ui_pipeline/start.bat | 111 | `49484bfb14f515758b887221c154e047da0ba28605bba4c22e9a96e8b4c2e478` |
| docs/Lens0串联执行步骤.md | 6117 | `6c40e873855bc3711a57523d6539f36281c50489440d8aaebb8a44c64225caef` |
| docs/构图流水线方案.md | 4415 | `f836adb0efd03ed920f5aa8f0545cf8807f7babcfd9f7c3ea0c12edb0a769883` |
| pipeline/pipeline.py | 22812 | `d887d9f03e3d8408089856ed393b5a43b8dc6b16be4959c7a372ba2cdbcc6f21` |

## 排除项（未打包）
- 模型权重 / adapter（v3–v7 zip 及分片）
- 数据集 JSON / 图片 / held-out
- 测试照片
- 密钥/个人路径（已脱敏为 ~/ 与 %USERPROFILE%）
- __pycache__ / 旧 zip
