---
title: 广告收益回调验证：micros 语义、零值盲区与 DebugView 看不见的 value
category: sdk
date: 2026-12-23
project: 地球防卫队
---

地球防卫队的 GA4 里躺着一条解释不了的收益：广告展示的自动事件带着 `value=6562.425`、`currency=USD`，两条事件同一金额，没人说得清它从哪来。12-17 的调查落成一份 145 行文档（`57757f00`）——根因没有定论，但调查把「收益回调怎么验证」钉成了边界：零值测试只能证明采集与传输是通的，永远不能证明数值是对的。

## 一、问题现象：异常值无法回溯

原始现场只有两条记录（`docs/firebase-ad-revenue-investigation-20261217.md:29`）：上午约 11:21 前后的真实广告展示，shell 输出里两条 `origin=am` 自动事件，事件 ID 分别以 2673、2674 结尾，`value=6562.425`、`currency=USD`。更麻烦的是这两条还是从会话工具历史里捞回来的，后取的 logcat 已轮转覆盖；原始 paid callback 的微秒值和 precision 没在回调点落账，文档 `:31` 的结论是 "No original paid-callback value or precision was captured, so this cannot be diagnosed retrospectively as a unit bug."——事后连「是不是单元 bug」都答不了。

环境也要连着验。本地装的 versionCode 12 上午跑通了全链路，下午装上 Play 内测通道的 versionCode 11 才发现：12 是本地签名不是 Play 签名，installer 为 null，Play 记了证书不匹配（`:14`）。对 12 的观察只对那个 APK 有效，不是生产通道的证据。

## 二、解决方案：两条零值路径钉出验证边界

根因查不动，就把「能验证什么」钉死。两条零值路径，同一个结论：

- **官方 demo 激励单元**：一次展示回调、一次 paid callback，原始 0 micros、USD、precision 0（UNKNOWN），自动事件 `value=0.0`（`:34`）。
- **自有单元加测试设备**：同样 0 micros、precision 0、自动事件 `value=0.0`。这次还钉出一个数量对账陷阱：两条自动展示事件只有一次 paid callback，`:41` 写着 "Thus two automatic impression events do not prove two paid callbacks."——自动事件的条数和回调的条数不是一回事。

两条路径都到达 GA4 DebugView，但后端可见性什么都不证明：DebugView 明确显示 `firebase_event_origin=am`，参数列表却不暴露 value/currency；HTTP 204 只证明传输层收到。文档 `:44` 把话写死："Backend event visibility is not a verification of revenue amount correctness. HTTP 204 alone is not that verification either."

调查真正的观测手段是一座临时桥：给 AdMobBridge 加的观察器，"records request ID, response ID, ad unit, source, original micros, normalized currency amount and precision"，并且 "It never calls Firebase or grants game rewards."（`:67`）——只观察不改行为，验证完按用户要求全部拆除，`:60` 自我声明 "The following diagnostic instructions are historical, not current code."

护栏条款比观测手段更重要。文档 `:7` 写的是 "Do not add a second Firebase revenue producer or rescale automatic event values."——发现异常的第一反应不是「再写一个手动 logEvent 对冲」或「给自动值乘个系数」，那是造第二个收益来源，对账从此永远对不上。真正的下一步钉在 `:130`："Capture a nonzero paid callback during a normal, naturally occurring real ad impression, together with the automatic Firebase event and the same response ID."——一条真实广告的自然展示，回调微秒值与自动事件 value 同屏、配对同一条 response ID。结果只有两种走向：两者匹配且都异常，拿 response ID 和 precision 查 AdMob 响应配置；回调正常但自动事件不同，带两个 SDK 版本的配对日志查自动采集路径。纪律在 `:132`："Do not replay ads or click ads to manufacture revenue for testing."

## 三、成熟参考方案

这套边界不是自造的。AdMob 印象级收益文档定义了回调值语义："The AdValue class represents the monetary value earned for an ad, providing the value in micro units, currency code, and precision type."——微秒值、货币码、精度类型是 AdValue 的三要素；它的最佳实践恰好指着本次缺失的环节："Best practices for implementation include setting the paid event listener immediately and sending the ad revenue information to your analytics server right after the callback is triggered to avoid data discrepancies."——回调触发后立刻把收益信息送到自己的分析服务。6562.425 查不回去，缺的正是这一步。

GA4 自动事件文档给了事件的出身与参数边界：ad_impression 行写着 "Publisher events coming from AdMob via the Google Mobile Ads SDK or Ad Manager via the Ad Manager integration"，并且 "This event is not exported to BigQuery."；参数一栏还挂着 Note："No ad_impression value or currency is passed with the default integration."。有意思的是这条 Note 与实测相反：SDK 23.0.0 的自动事件明确带着 `value=0.0` 和 `currency=USD`。参数行为跟着 SDK 版本走，文档反推不了线上行为——验证矩阵里「回调正常但自动事件不同」那格，才要求带两个版本号的配对日志。

链路本身由 Firebase 接入文档交代："To measure ad revenue, you must log ad_impression events whenever your user sees an advertisement in your app. These events contain details such as the ad platform, source, currency, and value."；AdMob 平台则是 "link your AdMob app to Firebase and Analytics to enable automatic measurement of ad revenue"，SDK 自动打点 ad_impression。

回头看这次调查：它没有给出 6562.425 的原因，却留下了比原因更有用的东西——「零值证通道、非零证数值、后端可见性什么都不证」的验证边界，和一条护栏：不造第二个收益生产者。下一次真实广告自然展示时，回调与自动事件配对上账，才是这次调查的终点。

参考：AdMob [impression-level ad revenue](https://developers.google.com/admob/android/impression-level-ad-revenue)、Google Analytics [自动收集的事件](https://support.google.com/analytics/answer/9234069)、Firebase [Measure ad revenue](https://firebase.google.com/docs/analytics/measure-ad-revenue)。
