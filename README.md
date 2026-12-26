# PDFVectorTrim

给 Adobe Illustrator 准备可编辑的 PDF 副本，也能将论文插图和独立图片导出为 SVG 或原生可编辑的 PPTX。支持 Windows x64，优先查找 Illustrator 31.0.1，也可调用其他 31.x 版本。无需安装扩展。

[下载 Windows x64 ZIP](https://github.com/popowk/PDFVectorTrim/releases/latest/download/PDFVectorTrim-Windows-x64.zip) · [正式版本与校验值](https://github.com/popowk/PDFVectorTrim/releases) · [反馈问题](https://github.com/popowk/PDFVectorTrim/issues)

![浅色和深色界面预览](docs/desktop.png)

[常见情况、处理边界与社区案例](docs/illustrator.md)

## 使用

1. 下载 `PDFVectorTrim-Windows-x64.zip`，右键选择「全部解压」，在可写的本地文件夹里双击 `PDFVectorTrim.exe`。窗口跟随 Windows 应用的浅色或深色模式，切换后不必重启。
2. 从窗口底部选择输出格式，拖入 PDF、PNG、JPEG 或 WebP，也可按 Ctrl+O 选择。每批最多 24 份，每份不超过 384 MB、80 页。直接把文件拖到 EXE 图标上时默认使用 Illustrator。
3. 图稿默认保存在原稿旁的 `VectorTrim` 文件夹。已有同名文件会自动编号。无权限时尝试用户主目录。按左右键查看批量结果，点击「打开文件夹」找到输出。按 Esc 返回首页。
4. 在 Illustrator 内用 V 移动对象、A 调整锚点、T 修改仍为文本的内容。建议另存为新的 AI 工作稿。再次拖入原文件会生成新副本，不会同步到原稿。

| 输出 | 原生 PDF | 独立 PNG、JPG、WebP |
| --- | --- | --- |
| Illustrator（默认） | 自动打开核对过的 PDF 副本 | 描摹后用 Illustrator 打开 SVG |
| SVG | 每页一个 SVG，保留支持的曲线、文字及内嵌位图 | 彩色路径，可调锚点 |
| PPTX | 一份文件一个演示文稿，每页一张幻灯片。曲线为自由形状，文本为文本框，图片可移动 | 每个轮廓为原生自由形状，字也会转成路径 |

SVG 和 PPTX 均可离线导出，无需安装 Illustrator 或 PowerPoint。选择格式后再导入，当前窗口会沿用选择，重新启动恢复默认。

### 论文中的 Figure

只需要插图时勾选「只提取论文插图」。工具先定位以 Figure、Fig. 或「图」和编号开头的图注，再按上方图形、标签和间距估计范围，跳过没有识别到的页面。SVG 会按插图编号另存，PPTX 一图一页，Illustrator 模式打开每张图的 SVG。仅适用于有可读图注的普通 PDF。图注断行、双栏、跨页、子图、复杂排版可能漏选或带入正文。务必核对提取结果，必要时取消勾选以保留整页。

### 可编辑性和精度

- PDF 中嵌入的位图按图像保留。SVG 中图片内容以数据 URI 内嵌，不依赖旁边的文件。文字按字体名排版，字体缺失和 PDF 特殊字距可能引起替换或错位。文本框可能因源文件拆分。无原始数据时不会生成 Excel 数据表或能自动重算的图表。
- SVG 和 PPTX 保留支持的路径及贝塞尔节点。复杂遮罩、渐变、混合、字形、虚线或透明度可能有差异。遇到无法安全表达的剪切会停止转换并提示其他输出方式。不要用导出文件取代存档原件。
- 独立图片使用 VTracer 彩色描摹，适合线稿、色块和示意图。噪点、细线、照片、半透明边缘和小字会近似化，不识别文字或恢复原始锚点。支持单帧图片，输入不超过 4000 万像素，描摹前限制到最长边 2400 像素及约 320 万像素。
- 为控制内存，单份导出限制 16 万个 PDF 对象、150 万段曲线指令及 3200 万内嵌图片像素。PPTX 保留独立图形，数万个对象仍可能影响编辑流畅度。

首次处理或检查更新时，程序会在 `%LOCALAPPDATA%\PDFVectorTrim\runtime` 准备内置组件。已建立的运行目录中如有缺失、意外新增或内容变化，程序会停止，不会自动补齐被隔离的单个文件。移动应用只需复制一个 EXE。PDF 处理可离线运行。字体、色彩和多页导入提示由 Illustrator 决定。

## 如何核对 PDF 副本

点击「对比原稿」后程序重新核对两份文件的指纹，随后在副本旁生成独立的本地 HTML。拖动分隔线对比，或用「差异高亮」显示变化的像素。页面选择器会标出可能含图注的页码。对比页包含原稿和副本的预览，请妥善保管。正常拖入时不生成 HTML。该对比仅用于默认模式输出的 PDF 副本。

## 看懂结果

| 结果 | 做了什么 | 使用边界 |
| --- | --- | --- |
| 轮廓合并 | 把顺序相邻、位置和控制点相同且符合限制的填充与描边成对合并，保留原贝塞尔曲线 | 适合特定绘图软件导出的散点等对象。重复轮廓只统计一次，半透明边缘可能略有色差 |
| 常规压缩 | 重新压缩页面指令，在简单页面中移除未引用的 XObject，并复用完全一致的图像资源，重开后核对画面、页面、文字和绘图指令 | 路径数量不变，文件变小不代表编辑更快 |
| 原样副本 | 遇到特殊页面、私有编辑数据、候选未通过检查或普通压缩无收益，保留逐字节副本 | 不预期加速 |
| 未生成副本 | 加密、签名、表单、附件、损坏、超限或渲染失败等情况停止处理 | 不用原稿代替失败的副本打开 |

结果页会提示对象密集、可能含多处裁剪、文字分段或未提取到文字。提示基于 PDFium 顶层对象及部分页面指令采样，可能漏报或误报。程序不会凭提示删除蒙版、隐藏图形或字体。顶层对象数与 Illustrator 的路径和锚点统计口径不同。没有文字数据时无法把图片或转曲字恢复成原字体。

处理 PDF 时会标注内容类型，超出对象检查预算时显示「抽样」。每一次输出都会验证源文件未变。像素核对有分辨率限制，优化副本面向编辑，印刷与存档请保留源文件。程序不改变 Illustrator 内部线程调度，也不拦截保存操作。

## 更新

「检查更新」页有两个常驻入口，点击 [GitHub 项目](https://github.com/popowk/PDFVectorTrim) 或 [官方网站](https://tmd.pet/) 即可在默认浏览器中打开。也可以按 Tab 选择，再按回车打开。检查失败时链接仍然可用。

**首次从 1.0.3 或更早版本升级** 请关闭旧程序，手动下载并解压 ZIP 一次。此前的更新器仅识别以 EXE 发布的版本。

**安全提醒** 收到过 360 对 1.0.4 的木马告警，尚未取得厂商复核结论。遇到安全软件隔离时请保留隔离记录，暂勿恢复运行、添加排除项或关闭防护。可通过 [360 官方复核入口](https://open.soft.360.cn/report.php) 提交检测信息。

**自 1.0.4 起** 在右上角选择「检查更新」，如有新版，点「更新并重启」。程序会自动下载、校验并解压，无需自己处理临时文件。点击外部链接会调用默认浏览器。安全检查只针对更新程序，不向安全接口提供用户图稿。

更新器只接受本仓库 GitHub Releases 提供的更高正式版本，核对 ZIP 文件名、HTTPS 下载来源、大小和 GitHub 提供的 SHA-256。仅允许压缩包根目录下的一个 PDFVectorTrim.exe。解压后另行核对程序类型、版本和落盘内容。从 1.0.5 发起更新时，还会先请求 Windows 反恶意软件扫描和附件策略检查，必要时由 Windows 询问。服务不可用、未获许可或文件被移除时不启动新版。替换前执行离线自检，等待当前窗口退出，同目录备份后替换并重启。如替换后的自检失败，会尝试恢复旧程序。如有安全告警，请勿运行备份。目录不可写、网络失败、校验不一致或多个实例占用时，停止安装。请勿用管理员权限绕过限制。

发布页的 SHA256SUMS.txt 列出 ZIP 和解压后 EXE 的校验值。程序尚未做 Authenticode 签名，打包为 ZIP 后 Windows 仍可能提示发布者未知。哈希验证依赖 GitHub 仓库和 HTTPS 的可信性，保护不了发布账号或构建环境被接管的情况。

## 参考项目

- [pdf-figure-vector](https://github.com/tanzhouhu/pdf-figure-vector) 的图稿探测、SVG 与 PPTX 双输出以及画面对照思路。
- [pdffigures2](https://github.com/allenai/pdffigures2) 和 [figure-extractor](https://github.com/Sunrich-HT/figure-extractor) 的图注定位思路。这里独立实现轻量规则，未使用这些项目的模型或代码。
- [VTracer](https://github.com/visioncortex/vtracer) 直接用于图片描摹，[许可](docs/VTracer-LICENSE.txt)。
- [qpdf](https://github.com/qpdf/qpdf) 的资源清理与 [pypdf 共享流问题](https://github.com/py-pdf/pypdf/issues/4111) 启发了有界资源检查和多页回归测试。

## 开发

- C、Win32 和 GDI+ 负责窗口、拖放、离线组件与进度。Zig 用作 C 交叉编译器。
- Python 负责 PDF 解析、轮廓匹配、渲染校验、Illustrator 定位和更新。原稿渲染在独立进程中与转换并行。
- `runtime.lock.json` 记录 Python 嵌入版、pypdf、pypdfium2、Pillow 和 VTracer 的固定来源与哈希。发行文件保留这些组件的许可证。构建只收录明确列出的文件。

- python-pptx 仅在构建阶段提供空白演示文稿包和测试读取器。图形和文本按 DrawingML 输出。

使用 Python 3.13 在干净环境中运行以下命令。

```sh
python -m pip install ziglang==0.14.1 pillow==12.2.0 pypdf==6.21.4 pypdfium2==5.13.0 vtracer==1.1.0 python-pptx==1.0.2
python scripts/build.py
python -I -B -m unittest discover -s tests -p "test_*.py" -v
```

构建的压缩包为 `dist/PDFVectorTrim-Windows-x64.zip`。Windows 上可用 `PDFVectorTrim.exe --self-test` 验证内置运行组件，或用 `PDFVectorTrim.exe --no-open "drawing.pdf"` 测试生成副本。在 --no-open 后添加 --svg 或 --pptx 可测试导出，再加 --figures 可测试图注定位。测试命令不启动 Illustrator。仓库中的 Windows 工作流运行原生窗口与替换测试，通过后按 VERSION 发布新版本，不覆盖已有版本。

[仓库自动合并和版本保留规则](docs/maintenance.md)

## 反馈

请提供 Windows 和 Illustrator 版本、导出 PDF 的软件、处理模式和卡顿环节。可附去敏后的最小示例，请勿上传含个人信息、公司机密或未公开研究结果的原稿。
