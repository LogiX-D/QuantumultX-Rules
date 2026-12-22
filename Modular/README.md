# Quantumult X 分类规则

按业务类型合并的 Quantumult X 原生规则。更新日期：2026-12-23。

| 文件 | 策略 | 规则数 |
|---|---|---:|
| [AI.list](https://raw.githubusercontent.com/LogiX-D/QuantumultX-Rules/main/Modular/AI.list) | 美国住宅 | 148 |
| [ChinaDirect.list](https://raw.githubusercontent.com/LogiX-D/QuantumultX-Rules/main/Modular/ChinaDirect.list) | direct | 3737 |
| [ConnectivityFix.list](https://raw.githubusercontent.com/LogiX-D/QuantumultX-Rules/main/Modular/ConnectivityFix.list) | 混合策略（direct / 全球加速） | 37 |
| [GoogleVoice.list](https://raw.githubusercontent.com/LogiX-D/QuantumultX-Rules/main/Modular/GoogleVoice.list) | 美国住宅 | 3 |
| [Network.list](https://raw.githubusercontent.com/LogiX-D/QuantumultX-Rules/main/Modular/Network.list) | 混合策略（不指定 force-policy） | 13 |
| [Payment.list](https://raw.githubusercontent.com/LogiX-D/QuantumultX-Rules/main/Modular/Payment.list) | 美国住宅 | 40 |
| [ResidentialTest.list](https://raw.githubusercontent.com/LogiX-D/QuantumultX-Rules/main/Modular/ResidentialTest.list) | 美国住宅 | 7 |

在 Quantumult X 的远程分流资源中使用 Raw 链接，规则已为原生格式，不需资源解析器。美国住宅策略须在主配置中定义，具体代理链由使用者本人配置。Network.list 和 ConnectivityFix.list 含不同策略，不要设置 force-policy。规则应与主配置的既有优先级配套使用。

## 连接修正订阅（重要）

ConnectivityFix.list 保留原有连接修正例外和优先级，但不再统一直连。Google 消息推送、更新/下载接口及其他原有 Google 修正域名使用全球加速；国内域名、Sub-Store、BoxJS 等仍使用 direct。不要把整个 Google 域名树导入此文件，也不影响独立的 AI / Google Voice 住宅策略。

已有主配置需要将 ConnectivityFix.list 的订阅条目中的 `force-policy=direct` 删除（在客户端使用规则内策略）。否则客户端会覆盖文件中的全球加速策略。保留 `inserted-resource=true`，并将本资源置于广告文件之前。

```ini
https://raw.githubusercontent.com/LogiX-D/QuantumultX-Rules/main/Modular/ConnectivityFix.list, tag=连接修正, update-interval=86400, opt-parser=false, inserted-resource=true, enabled=true
```

## 自动更新

每天北京时间 04:17（UTC 20:17）尝试从 13 个公开规则源同步，并支持在 Actions 手动运行 **Update Quantumult X rules**。工作流先校验 Python 规则生成器，再拉取、归一化、按策略优先级去重、检查关键域名的路由、拦截异常增减和私人网络配置，最后仅提交确实变化的规则与本 README。任何来源拉取或验证失败，本轮不发布规则；现有订阅继续使用上一版。

- 人工新增/删除规则请编辑 [scripts/rules.json](../scripts/rules.json) 的 manual 部分；新增源或允许范围需审查 sources 部分，生成的 .list 不应直接修改。
- 国内域名规则会完整同步经过过滤的 China、WeChat 域名数据；AI、支付、数字资产仅导入经过范围审核的专属域名，新增服务根域须先审核并加入允许范围；不对共享 Google/Azure 等平台整域强制住宅代理。
- 根目录 Payment.list 为同一支付数据的兼容镜像，旧策略名 Payment 不变。主配置订阅 Modular/Payment.list 即可，不要两份同时订阅。数字资产仍订阅根目录 [Crypto.list](../Crypto.list)，在主配置由 force-policy=台湾节点 覆盖。
- 国内直连保留 .cn 及国内应用的专属域名，移除过宽的 microsoft、windows.net、.ms 与微信全应用 UA/腾讯云 ASN；避免捕获非国内的 Azure、Copilot 等流量。WeChat 域名规则仍保留。先匹配住宅业务，再匹配国内直连及基础网络，部分宽泛国内规则与精确业务规则的覆盖关系由该优先级解决。
- 火山引擎：保留 vegslb.com 的动态域名后缀和官网，补充北京/上海/广州 API、国内 RTC/VOD 及已核实的国内客户 CDN 分支。共享的 volcengineapi.com、vecdnlb.com、vedcdnlb.com 等不整域直连；上游更新不会重新引入未经审核的宽泛匹配。
- 网络及住宅测试为人工维护的分类，自动任务每次重新校验；不会自动生成私人网关或修改客户端配置。测试网站走住宅线路不等于 DNS、IPv6、WebRTC 完全防泄露。
- 依赖来源和具体策略见 [SOURCES.txt](SOURCES.txt)；[GPL-2.0 许可证](LICENSE-GPL-2.0.txt)。
