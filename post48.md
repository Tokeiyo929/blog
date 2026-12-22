---
title: Google Play 兑换码接入
category: "[代码解析]"
date: 2026-12-22
project: 兽人
---

《兽人》（Horde Gates）的运营兑换码在 12-15 一晚接通：五个提交从模拟发奖跑到 34 张一次性码全量验收（`f50ff67d`），存档落下 34 张回执、购买次数保持 0。落盘做成两阶段提交，因为兑换码发的权益不在 Play 账单账本里，常规对账会把它清掉。

## 一、Play 的促销码装不下运营的奖励串

Google Play 官方促销码能免费发应用内商品，但限制写在文档里：非订阅类促销活动一个应用每季度最多 500 个一次性码，且每个码只能绑定 Play 后台真实存在的 SKU。运营的奖励串是自由组合——`410011:1,100002:100` 是英雄礼包加宝石，`410027:1` 是两小时围城产量，后者根本不是 SKU，还要等玩家进围城初始化产出后才能到账。官方通道装不下，改走自建服务：无界后台按奖励串生成绑定玩家的一次性码，客户端从「设置 → 兑换码」提交，奖励目录整理在 `ci/horderush/gift-code-rewards.md`。

自建之后，坑从渠道侧换到了落盘侧。响应不可判时，超时、异常、格式对不上，既不能当失败清记录，也不能当成功发奖。对账撤销更隐蔽：免广告、通行证这类权益由 CommerceEntitlementSystem 定期与 Play 账单账本核对，兑换码发的权益不在账本里，一次空账本同步就能清掉。重复提交则要挡在同一张码兑两次的场景，奖励不能发两份。

## 二、pending 先落盘，三态响应兜底

初版 `7baff7bb` 只认两个通用奖励 id：100001 关卡现金、100002 宝石。当时这么写是想先把贵的部分打通，AES-CBC 加 HMAC 的请求信封、设备 GUID 注册、加密响应的验签与时间窗校验，奖励解析先窄一点。36 分钟后 `74e3afa4` 被迫扩目录：运营奖励串里全是商品 id，`410001:1` 的免广告在初版直接判 UnsupportedRewards，一张商品码都发不出去。终版建了 34 项商品映射，商品奖励经礼包、战团、围城三个系统发放，活动窗口关闭时记成待发（`gift:{receipt}:{product}`），窗口开了再结算一次。

落盘是两阶段的。请求发出前先把 `PendingGiftCode` 写进存档；响应按三态处理：Success 落奖，Rejected 清 pending，其余一律 Uncertain，pending 原地不动，重启后从这条记录重试。判断入口就这几行：

```csharp
internal static GiftCodeResult Prepare(LongTermSave save, string receipt)
{
    if (!string.IsNullOrEmpty(save.PendingGiftCode))
        return string.IsNullOrEmpty(save.PendingGiftRewards) ? GiftCodeResult.Uncertain : GiftCodeResult.Ready;
    return save.RedeemedGiftCodes.Contains(receipt, StringComparer.Ordinal) ? GiftCodeResult.Duplicate : GiftCodeResult.Ready;
}
```

pending 在但没有奖励载荷就是 Uncertain，卡住，不发也不清。跨设备的悬案由云存档 merge 兜底：`RedeemedGiftCodes` 取并集，pending 的码出现在对方回执里就清掉（`CloudSaveSyncSystem.cs`）。重复提交挡在 receipt 上：SHA256(服务地址+应用+码) 进已兑数组，再兑同一张显示「此兑换码已领取」，余额不动。

发奖本身是 copy-then-apply：先在 `save.Copy()` 的副本上 checked 加钱、逐项发商品，任何一步失败整批不生效。`LongTermChecks` 的断言是「后面一项溢出，整批回滚，pending 保留」——发到一半的奖励比不发更糟。

对账撤销在同一个提交修复：`RecordGiftEntitlement` 把兑换码权益单独记进 `GiftEntitlements`，账本恢复时先查这份名单，测试原句钉死行为："An empty billing ledger cannot revoke gifted benefits or mark a queued pack paid."顺带修了 `CountPaidSiegePurchases`：围城加速的兑换回执以前被云存档 merge 全算成付费购买，兑一张码购买次数就多一。

## 三、Play Billing 自己也是这么防丢的

账单库的 pending purchases 机制与我们的两阶段同构：`getPurchaseState()` 只有 PURCHASED 才授权益，日本便利店现金付款这类交易停在 PENDING 状态，官方要求此时只提示用户等待；应用没运行时完成的转换，靠 `onResume()` 里的 `queryPurchasesAsync()` 补账；acknowledge 也只许在 PURCHASED 时做。我们没走账单库，pending 记录就是自己维护的状态机，重启重试对应官方的补账动作。

幂等也是同构的：官方要求后端验证每个 purchase token 尚未被使用再发奖（消费请求会失败重发），我们用 receipt 数组做同一件事。官方还建议用 `obfuscatedAccountId` 把购买绑定到用户，我们的兑换请求带设备 GUID 和注册后的 player_id，同一个意思。至于为什么不直接用官方促销码——34 项验收一轮就用掉 34 个季度名额，活动频率下 500/季度装不下，自建是算过账的取舍。

## 心得

兑换码发出去就是钱：兑错、重发、被账本同步清掉，每笔都是真实损失，所以大多数响应要按 Uncertain 的常态来处理。pending 先落盘、响应三态、账本外权益单独记账，三条不变量都锁在 `tests/LongTermChecks/Program.cs` 里，34 项验收在 `f50ff67d` 留了底。

## 参考

- [促销代码（Android Developers）](https://developer.android.com/google/play/billing/promo)：一次性码与自定义码、500/季度上限、应用内兑换入口
- [创建促销活动（Play 管理中心帮助）](https://support.google.com/googleplay/android-developer/answer/6321495)：促销码类型与季度限额
- [集成 Google Play 结算库（Android Developers）](https://developer.android.com/google/play/billing/integrate)：pending purchases、queryPurchasesAsync 对账、purchase token 幂等
- 项目内：`ci/horderush/gift-code-rewards.md` 奖励串目录与 34 项验收记录
