# MANIFEST — composition-pipeline GitHub 打包清单

更新：2026-12-23（README 增加 A/B/C 小对比评测指标表，合理率助手判定非盲评；此前多例拼图/三件套/方法图/News/引用/徽章、GitHub Packages/Release、pip 软件包、MIT）。仓库已公开：https://github.com/shun2007/composition-pipeline

| 文件 | 字节 | SHA256 |
|---|---:|---|
| .dockerignore | 150 | `e397383cc3d84859381931e5a4dd58bf9c1ecd55fc13bace65a905c2baa60bf6` |
| .github/workflows/publish.yml | 4196 | `1cf8f450fcc95f31fa9a259ae89004c48a4ad2cfe0bbc59c718526bfeca37b34` |
| .gitignore | 354 | `2502dc2b4b84ff8fe0ff9f312afb67454e2b6275c758c1de87a453ac8d8fcd0c` |
| Dockerfile | 793 | `e379bed2f6f90492dc2faf6632f8f2427c8cce3a0c71e1ca3516acb66786c343` |
| LICENSE | 1065 | `7727157b605f66e85ad995b4c56bdba3e4c8bd870908a26254ddac500aacd62c` |
| README.md | 12108 | `b9ab1645fb67893f8bfb034dec513c9cc37fda28bea4171cda237915c71a652c` |
| assets/demo.jpg | 177255 | `df0d52d0685f9da340b18425ea6854edd6983ed634526c6ff5875e90dcb0fb72` |
| assets/examples.jpg | 234661 | `9d95ad57d05db5aa93c99790ea60180a24c3eb91adf37a9f9111e22d0a716906` |
| assets/method.png | 103576 | `183d2deb21da1d3ce2c2a8e0ce87835f36a604838159ae92f84dca252fe7af45` |
| assets/triple.jpg | 180125 | `055f9ca47bbc074e5b2b812d92843c1e2c304ce04dede6fcde20e8833de2e662` |
| composition_pipeline/__init__.py | 404 | `eb352c40e0baf2d1f344764a4648b6d37204ba771b335869169c8de049734e86` |
| composition_pipeline/cli.py | 4609 | `0dd4adc02d171c33b5a28375af065ca194a450eab10b6b6bb7da346e969abc6e` |
| composition_pipeline/core.py | 8173 | `04855bcb0f276cc60bfd15fa7d41ae919950d648167af249fcc5abb360c7d3f2` |
| composition_pipeline/pipeline_runner.py | 22812 | `d887d9f03e3d8408089856ed393b5a43b8dc6b16be4959c7a372ba2cdbcc6f21` |
| composition_pipeline/ui_app.py | 23673 | `b67f3521f70c3239466786a656de94ab046358ff59841f84460130d9c178e399` |
| composition_ui/README.md | 2806 | `e4fa0361e54c4ddc458e36c9132f2110bb1a6b46ee79665bde7d66067fcfb67b` |
| composition_ui/app.py | 23673 | `b67f3521f70c3239466786a656de94ab046358ff59841f84460130d9c178e399` |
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
| pyproject.toml | 1087 | `3440131bd947682d4445606faf2727c2be46249620e3ee7073fadec5d742241b` |

## 排除项（未打包）
- 模型权重 / adapter（v3–v7 zip 及分片）
- 数据集 JSON / held-out（assets/ 示例图为已验收测试图对比拼图，非训练/held-out 数据；未跑串联的例子只标模型判定）
- 密钥/个人路径（已脱敏为 ~/ 与 %USERPROFILE%）
- __pycache__ / 旧 zip / dist / build / *.egg-info
- 本清单自身（MANIFEST.md）不计入上表哈希
