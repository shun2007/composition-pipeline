# MANIFEST — composition-pipeline GitHub 打包清单

更新：2026-12-23（pip 软件包：pyproject.toml + composition_pipeline/ 包，入口 composition-pipeline / composition-ui，权重不打包；此前门面升级 assets/demo.jpg、MIT LICENSE）。仓库已公开：https://github.com/shun2007/composition-pipeline

| 文件 | 字节 | SHA256 |
|---|---:|---|
| .gitignore | 354 | `2502dc2b4b84ff8fe0ff9f312afb67454e2b6275c758c1de87a453ac8d8fcd0c` |
| LICENSE | 1065 | `7727157b605f66e85ad995b4c56bdba3e4c8bd870908a26254ddac500aacd62c` |
| README.md | 7090 | `b6203355e31809f3577ae00b2b801d884d0a6f2019adad36bb64eb95a7781043` |
| assets/demo.jpg | 177255 | `df0d52d0685f9da340b18425ea6854edd6983ed634526c6ff5875e90dcb0fb72` |
| composition_pipeline/__init__.py | 404 | `eb352c40e0baf2d1f344764a4648b6d37204ba771b335869169c8de049734e86` |
| composition_pipeline/cli.py | 4491 | `4728824361a8f94fda2f13458ad7e733e6e2e0b20117c8f2c606471bdec8bdc3` |
| composition_pipeline/core.py | 8173 | `04855bcb0f276cc60bfd15fa7d41ae919950d648167af249fcc5abb360c7d3f2` |
| composition_pipeline/pipeline_runner.py | 22812 | `d887d9f03e3d8408089856ed393b5a43b8dc6b16be4959c7a372ba2cdbcc6f21` |
| composition_pipeline/ui_app.py | 23577 | `c7c8887c28ffa5f2b0da5547c49c9d10a9f6a0dfce6f9cb98c81f319ea88120c` |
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
| pyproject.toml | 1087 | `3440131bd947682d4445606faf2727c2be46249620e3ee7073fadec5d742241b` |

## 排除项（未打包）
- 模型权重 / adapter（v3–v7 zip 及分片）
- 数据集 JSON / held-out（assets/demo.jpg 为已验收测试图对比，非训练/held-out 数据）
- 密钥/个人路径（已脱敏为 ~/ 与 %USERPROFILE%）
- __pycache__ / 旧 zip / dist / build / *.egg-info（wheel 本地验证产物不进仓库）
