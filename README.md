# PDFVectorTrim

给 Adobe Illustrator 准备可编辑的 PDF 副本。支持 Windows x64，优先查找 Illustrator 31.0.1，也可调用其他 31.x 版本。无需安装扩展。

[下载 Windows 单文件版](https://github.com/popowk/PDFVectorTrim/releases/latest/download/PDFVectorTrim.exe) · [正式版本与校验值](https://github.com/popowk/PDFVectorTrim/releases) · [反馈问题](https://github.com/popowk/PDFVectorTrim/issues)

![应用首页和密集线段提示预览](docs/desktop.png)

[常见情况、处理边界与社区案例](docs/illustrator.md)

## 使用

1. 将 `PDFVectorTrim.exe` 放进可写的本地文件夹。可以双击后拖入 PDF、按 Ctrl+O，或直接把 PDF 拖到 EXE 图标上。
2. 程序在本机处理图稿，逐份校验并请求 Illustrator 打开副本。每批最多 24 份，每份最多 80 页、384 MB。
3. 副本默认保存在原稿旁的 `VectorTrim` 文件夹。已有同名文件会自动编号。无权限时尝试用户主目录。按左右键浏览批量结果，点「打开文件夹」找到当前文件。
4. 在 Illustrator 内用 V 移动对象、A 调整锚点、T 修改仍为文本的内容。建议另存为新的 AI 工作稿。再次拖入原 PDF 会生成新副本，不会同步到原稿。

首次处理或检查更新时，程序会在 `%LOCALAPPDATA%\PDFVectorTrim\runtime` 准备内置组件。移动应用只需复制一个 EXE。PDF 处理可离线运行。字体、色彩和多页导入提示由 Illustrator 决定。

## 看懂结果

| 结果 | 做了什么 | 使用边界 |
| --- | --- | --- |
| 轮廓合并 | 把顺序相邻、位置和控制点相同且符合限制的填充与描边成对合并，保留原贝塞尔曲线 | 适合特定绘图软件导出的散点等对象。重复轮廓只统计一次，半透明边缘可能略有色差 |
| 常规压缩 | 重新压缩页面指令，重开后核对画面、页面、文字和绘图指令 | 路径数量不变，文件变小不代表编辑更快 |
| 原样副本 | 遇到特殊页面、私有编辑数据、候选未通过检查或普通压缩无收益，保留逐字节副本 | 不预期加速 |
| 未生成副本 | 加密、签名、表单、附件、损坏、超限或渲染失败等情况停止处理 | 不用原稿代替失败的副本打开 |

结果页会提示对象密集、可能含多处裁剪、文字分段或未提取到文字。提示基于 PDFium 顶层对象及部分页面指令采样，可能漏报或误报。程序不会凭提示删除蒙版、隐藏图形或字体。顶层对象数与 Illustrator 的路径和锚点统计口径不同。没有文字数据时无法把图片或转曲字恢复成原字体。

每一次输出都会验证源文件未变。像素核对有分辨率限制，优化副本面向编辑，印刷与存档请保留源文件。程序不改变 Illustrator 内部线程调度，也不拦截保存操作。

## 更新

「检查更新」页有两个常驻入口，点击 [GitHub 项目](https://github.com/popowk/PDFVectorTrim) 或 [官方网站](https://tmd.pet/) 即可在默认浏览器中打开。也可以按 Tab 选择，再按回车打开。检查失败时链接仍然可用。

从多文件版首次升级需要手动下载新 EXE。后续在右上角选择「检查更新」，如有新版，点「更新并重启」。程序只在查询版本和下载更新时联网。点击外部链接会调用默认浏览器。两者都不传送图稿、文件名或路径。

更新器只接受本仓库 GitHub Releases 提供的更高正式版本，核对固定资产名、HTTPS 下载来源、大小、GitHub SHA-256、x64 程序资源和版本。替换前执行离线自检，等待当前窗口退出，同目录备份后替换并重启。如替换后的自检失败，会尝试恢复旧程序。保留的 `.bak` 可改回 `.exe` 手动恢复。目录不可写、网络失败、校验不一致或多个实例占用时，停止安装。请勿用管理员权限绕过限制。

程序尚未做 Authenticode 签名。哈希验证依赖 GitHub 仓库和 HTTPS 的可信性，保护不了发布账号或构建环境被接管的情况。

<details>
<summary>查看检查更新界面预览</summary>

![检查更新预览](docs/update.png)

</details>

## 开发

- C、Win32 和 GDI+ 负责窗口、拖放、离线组件与进度。Zig 用作 C 交叉编译器。
- Python 负责 PDF 解析、轮廓匹配、渲染校验、Illustrator 定位和更新。原稿渲染在独立进程中与转换并行。
- `runtime.lock.json` 记录 Python 嵌入版、pypdf 和 pypdfium2 的固定来源与哈希。发行文件保留这些组件的许可证。构建只收录明确列出的文件。

使用 Python 3.13 在干净环境中运行以下命令。

```sh
python -m pip install ziglang==0.14.1 pillow==12.2.0 pypdf==6.21.4 pypdfium2==5.13.0
python scripts/build.py
python -I -B -m unittest discover -s tests -p "test_*.py" -v
```

Windows 上可用 `PDFVectorTrim.exe --self-test` 验证内置运行组件，或用 `PDFVectorTrim.exe --no-open "drawing.pdf"` 测试生成副本。测试命令不启动 Illustrator。仓库中的 Windows 工作流运行原生窗口与替换测试，通过后按 VERSION 发布新版本，不覆盖已有版本。

[仓库自动合并和版本保留规则](docs/maintenance.md)

## 反馈

请提供 Windows 和 Illustrator 版本、导出 PDF 的软件、处理模式和卡顿环节。可附去敏后的最小示例，请勿上传含个人信息、公司机密或未公开研究结果的原稿。
