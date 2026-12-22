---
title: Google Play 内购桥实现
category: 代码解析
date: 2026-12-22
project: 猫骑士
---

《猫骑士》12-03 一条提交 `22f32bb6` 接通 Google Play 内购：450 行 Java 桥加 340 行 C#，复用 11-16 就写好的发货与补单控制器。打开收银台不难，难的是支付结果"不知道"时——既不能发货，也不能算失败。

## 一、规则写完了，收银台还没有

11-16 `3e0765fd` 先把购买规则落地：六类商品、发货与权益同次账号原子保存、订单去重、重登补单，配一个服务端锚定加单调不回退的可信时钟。当时支付 SDK 没定、经济参数没定，所有 provider 都是注入的假实现，shop.json 的 11 条目录全部 inactive。purchase、purchase-sdk、purchase-provider 等 9 个规则用例跑得干干净净，但每一单都是 fixture，Editor 也不模拟成功——真机上点购买，什么都不会发生。

12-03 定下 Google Play Billing 8.0.0。Unity 没有现成通道，沿用地球防卫队验过的接线模式（Earth 仓库 `GoogleBillingBridge.java`，检出版本 `9c445ca1`）：Unity 侧 `AndroidJavaProxy` 监听回调、GUID 关联请求，Java 侧持 BillingClient 打开原生收银台。要回答的问题只有一个：收银台关了、回调没来、进程被杀，这三种情况的结果都是"不知道"。

## 二、发货落盘先于确认

终版把"不知道"拆成三道闸。第一道在原生侧，Java 桥 `checked()` 是每张收据的进门检查，签名、包名、SKU、数量、混淆账号标识任一不符直接返回 null：

```
if (publicKey == null || p.getProducts().size() != 1 || p.getQuantity() != 1 ||
    !catalog.containsKey(p.getProducts().get(0)) || p.getPurchaseToken().isEmpty()) return null;
Signature verifier = Signature.getInstance("SHA1withRSA");
verifier.initVerify(publicKey);
verifier.update(p.getOriginalJson().getBytes(StandardCharsets.UTF_8));
if (!verifier.verify(Base64.decode(p.getSignature(), Base64.DEFAULT))) return null;
AccountIdentifiers identity = p.getAccountIdentifiers();
if (identity == null || !owns(identity.getObfuscatedAccountId())) return null;
String state = p.getPurchaseState() == Purchase.PurchaseState.PURCHASED ? "purchased" :
    p.getPurchaseState() == Purchase.PurchaseState.PENDING ? "pending" : "unknown";
if (state.equals("unknown")) return null;
```

第二道是顺序。`GooglePlayPurchaseProvider.Confirm` 把"先落盘再确认"钉死成异常：

```csharp
public async void Confirm(PendingOrder order, Action<bool, string> completed)
{
    try
    {
        CheckOrder(order);
        if (orderStatus(order.TransactionId) is not ("delivered" or "confirmed"))
            throw new InvalidOperationException("Save Google Play rewards before confirmation");
        var result = await Send("verifyGrant", new JObject { ["purchaseToken"] = order.Receipt, ["granted"] = true });
        RequireSuccess(result);
    }
    catch (Exception ex) { if (!disposed) completed(false, Error(ex)); return; }
    if (!disposed) completed(true, "");
}
```

权益没进存档就调 consume/acknowledge，直接抛 `InvalidOperationException`。顺序反过来真的会出事：先确认后发货，确认成功而存档失败，消耗型商品在 Play 侧已经回不来，权益就丢了。发货过的订单也不存明文收据，`receiptId` 是 purchaseToken 的 SHA-256，按摘要去重。

第三道处理"不知道"本身。桥的 `storeFailure` 把 Play 返回码分成三类：`USER_CANCELED` 是明确取消；`SERVICE_DISCONNECTED`、`NETWORK_ERROR`、`ITEM_ALREADY_OWNED` 这些说不清结果的统一标 `uncertain`——不许报失败，只保留购买尝试。收银台请求 170 秒超时（其余操作 25 秒），超时让原生侧放下请求，但尝试记进 SharedPreferences 的 attempt 日志：每次购买先查一遍 Play 所有权，5 分钟冷却内的重复下单按 uncertain 挡回，不再弹收银台，因为 `ITEM_ALREADY_OWNED` 说明上一单可能已经成功。Play 回调、回前台和 30 秒一轮的 Tick 都会触发 `RecoverOrders`，本地确认日志缺失的订单从原生日志补完成。

限时卡还牵出时间问题。购买时刻有 Play 签名订单作证，"今天"却只能靠 HTTPS 响应的 Date 头：`SynchronizeClock` 要求 `Age` 头为空或 0，非零说明响应是缓存副本，Date 可能是昨天的，限时权益会被错误回溯；请求禁跟随重定向、带一次性查询参数防缓存，时钟只进不退，同步失败就按门禁暂停限时操作。

验收是拿真包跑的。Editor 构建入口生成 19 个 AssetBundle 和 Gradle 工程，Windows Ninja 先因 GameActivity 头文件路径过长卡死，Gradle 缓存切到 `E:/ckg-catknight` 重新生成后 2 分钟出包；首个 APK 冷启动缺 AudioListener，引擎类型被裁剪，改为从 AssetBundle 清单反推资源依赖补齐。雷电 API 28 装入 117,172,301 字节的冒烟包，`aapt dump badging` 核过 Billing 权限与 minSdk 26/targetSdk 36，`input tap` 逐个开合六个付费入口——模拟器没有 Play Store，正式收银台留给 Play License Testing 实单验收。

## 三、官方文档给的是同一张流程图

Google《Integrate the Google Play Billing Library》把顺序写成三步：验证购买 → 授予权益 → 通知 Google，并提醒消耗请求可能失败，要么查服务端防重复发货，要么等消耗成功再发货——而后者"必须非常小心地不弄丢已发起消耗的订单"。我们选的是前者，靠发货前的原子落盘加摘要去重兜住。三天的确认窗口（过期自动退款）从 `PENDING` 转 `PURCHASED` 起算，pending 的单子在桥里只停在待确认，不会误发。Unity IAP 的封装走同一条路：`GooglePlayStoreModule` 包住同一个 Billing 库，`IGooglePlayStoreExtensions.SetObfuscatedAccountId()` 与桥里的 `setObfuscatedAccountId` 是同一机制，恢复订单同源 `queryPurchasesAsync`。选 Billing 8.0.0 也不激进——2026-08-31 起新应用与更新强制 Billing 8+。没做的是官方更推荐的服务端校验（Play Developer API + RTDN）：本地 RSA 只挡伪造收据，退款对账与跨设备唯一发货留给后续的云端账号账本，这是明账不是疏漏。

## 心得

内购每家都要接，但"结果未知"的状态机每次都被低估。11-16 把 provider 接口和发货事务先写完，12-03 接桥只剩传输层——真正的决定是那条顺序：权益落盘之前，对 Play 的任何确认都不发生。顺序反过来的每个变体，都会在存档失败的瞬间变成真金白银的窟窿。

## 参考

- [Integrate the Google Play Billing Library（Android Developers）](https://developer.android.com/google/play/billing/integrate)：验证→授予→通知 Google 的顺序与消耗失败的两种处理
- [One-time product lifecycle（Android Developers）](https://developer.android.com/google/play/billing/lifecycle/one-time)：Billing 8 强制时间表、PENDING 转 PURCHASED 起算的三天确认窗口
- [Use Google Play billing extensions（Unity IAP 文档）](https://docs.unity.com/iap/use-google-play-billing-extensions)：SetObfuscatedAccountId 的混淆账号机制
- [在 Unity 项目中使用 Google Play 结算库（Android Developers）](https://developer.android.google.cn/google/play/billing/unity)：Unity IAP 对 Billing 库的封装与恢复订单
