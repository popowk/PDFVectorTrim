# 复杂 PDF 在 Illustrator 中的常见问题

以下是 Adobe 社区中其他用户描述的工作场景，供排查和复测。它们来自不同文件与软件版本，不能直接当作本项目的缺陷或速度测试。

| 场景 | 常见现象 | PDFVectorTrim 会做什么 | 仍需检查 |
| --- | --- | --- | --- |
| [科研热图和散点](https://community.adobe.com/questions-652/rasterization-of-modestly-large-heatmaps-impossibly-slow-in-illustrator-2020-775577) | 文件看着简单，内部有大量独立图形 | 检查是否能把完全对应的填充和描边合成同一条轮廓 | 只有结果显示「轮廓合并」才减少了这类重复对象。请核对图例、颜色和半透明边缘 |
| [CAD 和 Revit 图纸](https://community.adobe.com/questions-652/who-can-tell-me-why-pdf-files-exported-from-cad-revit-are-slow-811931) | 导入就开始卡顿，文件大小不足以说明复杂度 | 提示顶层对象或线段密集，保留线条和控制点 | 可以从制图软件单独导出需要编辑的图层或视图，保留完整原稿 |
| [裁剪区域和被遮挡的对象](https://community.adobe.com/questions-652/selecting-only-visible-objects-in-a-clipping-mask-807030) | 隐藏部分被一同选中，移动得到意外结果 | 提示可能含多处裁剪，保留原本遮挡关系 | 在 Illustrator 的图层面板内确认选择的是路径、组还是蒙版 |
| [透明度拼合后对象碎片化](https://community.adobe.com/questions-652/pdf-file-opens-in-pieces-blocks-unable-to-edit-individual-elements-762626) | 整块内容被切成很多部分，选不到原先的元素 | 提醒未提取到文字或文字指令密集，不把图像识别成原文字 | 优先索取保留编辑结构的源文件，图片或转曲路径不能直接用文字工具编辑 |
| [缺少字体](https://helpx.adobe.com/illustrator/desktop/design-with-text/fonts-and-scripts/preview-add-or-replace-missing-fonts.html) | 打开后字宽、字形发生变化 | 核对提取到的文本，保持原文字指令 | 无法验证电脑上是否有正确的字体，需在 Illustrator 中确认 |

## 如何判断改善

用同一台电脑、相同导入选项分别计时。把 PDF 转换耗时、Illustrator 打开耗时、移动对象的响应和保存时间分开记录。不要把压缩百分比当成速度提升百分比。检查原稿和副本的页数、尺寸、文字、图例、透明效果和编辑对象，另存新文件后再重新打开。

## 诊断范围

统计顶层对象时不递归展开所有嵌套表单。程序最多抽查每份文档前 12 MiB 的普通页面指令。遇到内嵌位图则跳过该段。采样提示的阈值为 5,000 个顶层对象、10,000 条线段相关指令、16 处裁剪或 1,000 处文字绘制指令。它们只控制提示，不会触发图形删除、转曲、降采样或自动展平。
