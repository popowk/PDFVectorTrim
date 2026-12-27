## PDFVectorTrim 1.0.10 · Windows x64

Windows x64 单文件版，下载后无需解压。处理图稿时会生成独立副本，原文件保持不变。

- 自动查找或手动选择 Illustrator 31.x 时，核对本机程序路径、版本和 Adobe 发布者签名。每次启动前重新核验，启动过程中阻止对该程序文件的写入和删除。
- 如果 Windows 无法在本地确认 Illustrator 的签名或发布者，程序会停止自动打开。已导出的副本会保留，点击「打开文件夹」即可找到。
- 正式版只提供一个应用附件 `PDFVectorTrim.exe`。发布前用 Microsoft Defender 检查程序和内置组件。发布后再次下载并核对文件，验证通过才清理旧版。

**安全提示**　上述签名检查用于识别 Illustrator。PDFVectorTrim 1.0.10 本身未进行 Windows 代码签名。此前版本曾收到 360 的 Trojan.Win64.SilverFox.ZAX 告警，原因仍未确认。若遇到告警，请保留隔离，不要运行文件或添加排除项。[360 官方反馈](https://open.soft.360.cn/report.php)
