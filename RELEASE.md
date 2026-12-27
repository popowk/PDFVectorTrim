## PDFVectorTrim 1.0.7 · Windows x64

[下载 Windows x64 ZIP](https://github.com/popowk/PDFVectorTrim/releases/download/v1.0.7/PDFVectorTrim-Windows-x64.zip)

本版改进了自动更新时的文件保护。PDF 处理、导出和界面保持不变。

- 系统拒绝替换文件时，更新立即停止，不再反复尝试。
- 更新器在安装、自检和回滚时都核对文件身份和内容，避免覆盖或删除同名的其他文件。
- 如果新版被隔离，更新器不会重建它。启动失败时，只有确认当前文件和备份都未被替换，才会回滚。失败后不自动启动程序。

这些改动从 1.0.7 发起后续更新时生效。旧版曾收到 360 的 Trojan.Win64.SilverFox.ZAX 告警，目前尚无厂商复核结论。程序未进行 Windows 代码签名。如遇安全告警，请保留隔离，不要添加排除项，可通过 [360 官方页面](https://open.soft.360.cn/report.php) 提交复核。
