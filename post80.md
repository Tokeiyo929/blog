---
title: Google Play 挂起购买恢复：SKU 锁、丢失的 consume 回调与 15 秒复购窗
date: 2026-12-23
category: sdk
project: 地球防卫队
---

Google Play 支持挂起交易：官方文档举的例子是用户选一家实体店、之后去店里付现金，或由家人在另一台设备上批准订单——付款可能隔上几天才完成，三天内没付款，订单会被自动退款。官方要求「Only grant entitlement when the purchase transitions from PENDING to PURCHASED」——只有从挂起转成已购才能发货。于是我们的存档里多了一个 pendingPurchases 字段：把挂起订单记下来，同商品在挂起期间不允许再次购买。这一步没错。错的是我们只设计了前进方向：pending → purchased → 交付，从没想过这条路可能永远走不完。

## 一、只设计了前进方向的挂起台账

订单被取消、被退款、或者买家根本没去便利店付钱——挂起状态不会前进。更隐蔽的是消耗型商品：consume 请求可能在 Play 服务端已经成功，完成回调却没送达、也没来得及保存，下次查询时这个 token 已经不在所有权列表里。旧代码对这两种情况没有任何出口。

pendingPurchases 按购买 token 合并，进得来、出不去，还在 Android 云存档里同步——用户重装或换设备，死记录跟着存档回来。同商品被这一行判定拦住：

```ts
pendingPurchases?.some(r=>r.productId===product.id)
```

旧版购买流程里它出现了五处，商品永远停在「等待支付中」。修这个提交是 048a0196，前面种下字段的是 11 月 11 日的付费点补充（6f6afce5），11 月 12 日进云存档的合并让死记录跨设备跟随。

## 二、缺席不构成取消证明

修复的第一原则写在设计文档里：「A missing purchase is not proof of a refund or cancellation and never authorizes rewards.」——查询结果里缺一个 token，不构成退款或取消的证明。官方文档恰好佐证这一点：取消订单时你会收到 ONE_TIME_PRODUCT_CANCELED 通知，也就是说取消是一个显式事件，缺席只是缺席。所以修复不是「查不到就删记录」，而是把缺席降级成一个需要多重证据才能退休挂起记录的受控通道，全程不发放任何奖励。

## 三、四层受控退休通道

**Java 桥层管信号从哪来。**只有当「所有权查询成功返回、没有活跃结账、且原始 token 确实不在结果里」三个前提同时成立，桥才给两类信号：未终结的挂起订单回 inactive，已购的消耗型商品回 noLongerOwned。桥里的注释明确写着这只是历史证据，绝不是授权发货或标记终结。

**TypeScript 层管证据够不够重。**retirePendingPurchase 要求 receiptId 是 43 字符的 base64url 摘要——正则 `/^[A-Za-z0-9_-]{43}$/`，32 字节 SHA-256 去掉填充刚好 43 个字符——商品、token、摘要、账号身份全部对上，且这条挂起没有对应的已交付记录，才允许从存档移除。移除的同时把摘要写进 inactivePaymentReceipts 台账，两处改动放进同一个保存事务，保存失败整体回滚：要么两条都生效，要么两条都不生效。

**云存档合并层管旧设备往回带脏数据。**台账做并集，已购证据优先于挂起副本和退休标记——旧设备上的死记录合并进来时，只要别处有已购证据，死记录就被压掉，不会把刚退休的标记又复活。

**复购窗层管等多久能再试。**同商品失败重试的等待从 5 分钟收到 15 秒——diff 里就是 `300000` 改 `15000` 一行。但缩短间隔不等于宣告上一次订单失败：挂起的订单在 Play 还列出它的时候照样拦着，15 秒只是让真实失败的付款请求不用再等满 5 分钟。

## 心得

挂起交易把「扣款」和「发货」拆成了两个时刻，中间隔着几天，客户端任何一次查询都可能落在这段空档里。空档里查不到东西，最省事的处理是删记录放行——这正是最容易做错的一步：缺席是证据，但只能是降级证据，要配多重校验和同事务回滚才敢用。有服务器时把判定交给后端（RevenueCat、openiap 都是这么做的）；没有服务器时，客户端能做的只是让「缺席」变得足够贵，而不是替它编一个结局。

## 参考

- Google Play Billing 官方文档：Handle pending transactions 章节，含 PENDING 到 PURCHASED 才发货、三天 acknowledge 窗口从状态转换后才开始计时。[developer.android.com/google/play/billing/integrate](https://developer.android.com/google/play/billing/integrate)
- RevenueCat purchases-android 的 PostPendingTransactionsHelper：PENDING token 收集上报、交给服务器记账的实现。[github.com/RevenueCat/purchases-android](https://github.com/RevenueCat/purchases-android)
- react-native-iap（openiap 协议实现）：Iapkit 购买状态机的九个状态枚举与客户端映射。[github.com/hyochan/react-native-iap](https://github.com/hyochan/react-native-iap)
