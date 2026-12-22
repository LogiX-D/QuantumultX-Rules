# Quantumult X 分类规则

按业务类型合并的 Quantumult X 原生规则。更新日期：2026-12-23。

| 文件 | 策略 | 规则数 |
|---|---|---:|
| [AI.list](https://raw.githubusercontent.com/LogiX-D/QuantumultX-Rules/main/Modular/AI.list) | 美国住宅 | 74 |
| [ChinaDirect.list](https://raw.githubusercontent.com/LogiX-D/QuantumultX-Rules/main/Modular/ChinaDirect.list) | direct | 3752 |
| [ConnectivityFix.list](https://raw.githubusercontent.com/LogiX-D/QuantumultX-Rules/main/Modular/ConnectivityFix.list) | direct | 37 |
| [GoogleVoice.list](https://raw.githubusercontent.com/LogiX-D/QuantumultX-Rules/main/Modular/GoogleVoice.list) | 美国住宅 | 2 |
| [Network.list](https://raw.githubusercontent.com/LogiX-D/QuantumultX-Rules/main/Modular/Network.list) | 混合策略（不指定 force-policy） | 10 |
| [Payment.list](https://raw.githubusercontent.com/LogiX-D/QuantumultX-Rules/main/Modular/Payment.list) | 美国住宅 | 274 |
| [ResidentialTest.list](https://raw.githubusercontent.com/LogiX-D/QuantumultX-Rules/main/Modular/ResidentialTest.list) | 美国住宅 | 5 |

在 Quantumult X 的远程分流资源中使用 Raw 链接，规则已为原生格式，不需资源解析器。美国住宅策略须在主配置中定义，具体代理链由使用者本人配置。Network.list 含不同策略，不要设置 force-policy。规则应与主配置的既有优先级配套使用。

规则均为整合快照，客户端可定时下载本仓库更新，但不会自动同步上游源。详见 [SOURCES.txt](SOURCES.txt) 和 [GPL-2.0 许可证](LICENSE-GPL-2.0.txt)。
