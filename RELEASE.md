## PDFVectorTrim 1.0.10 · Windows x64

**验证版本**　此版本用于源代码核验和 Windows 测试，未提供 Windows 下载文件。

本版在打开副本前检查 Illustrator 的身份，并加强了发布文件核验。原始图稿保持不变。

- 自动查找或手动选择 Illustrator 31.x 时，核对本机程序路径、版本和 Adobe 发布者签名。每次启动前重新核验，启动过程中阻止对该程序文件的写入和删除。
- 如果 Windows 无法在本地确认 Illustrator 的签名或发布者，程序会停止自动打开。已导出的副本会保留，点击「打开文件夹」即可找到。
- 发布时核对 ZIP 和校验文件的来源、大小及 SHA-256。清理旧版前再次核对发布记录，发现附件缺失、额外附件或内容变化时停止清理。

**安全提示**　上述签名检查用于识别 Illustrator。PDFVectorTrim 1.0.10 本身未进行 Windows 代码签名。此前版本曾收到 360 的 Trojan.Win64.SilverFox.ZAX 告警，原因仍未确认。若遇到告警，请保留隔离，不要运行文件或添加排除项。[360 官方反馈](https://open.soft.360.cn/report.php)
