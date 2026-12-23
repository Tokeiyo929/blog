---
title: 木箱奖励与引导标记共用存档：同一事务、同一个蛋与 6 秒兜底
category: sdk
date: 2026-12-23
project: 猫骑士
---

12 月 16 日下午，猫骑士的引导审查立案：拒绝保存的旧档把玩家锁死在木箱引导里。五十四分钟内三笔修复落地——奖励与标记同事务写盘、宠物引导按实际孵槽的蛋恢复、动画中断仍展示奖励。三笔修的是同一个错位：引导状态没有对齐玩法事实。

## 一、问题现象：引导把正确性押在了别人身上

先立案的是审查文档（`3ffb92ea`，16:34），木箱引导的病灶写得干脆：「`ShopActions.OpenChest` 将次数与奖励一起持久化，`ShopGuideFlow.Observe` 随后另存 StepShop。第二次保存失败且未重试就退出，同一天重登时构造函数把已开箱次数作为新基线，等待再次增长。」奖励早进了存档，引导标记留在门外。重启后引导读到的次数已经增长过，永远等不到自己期待的那次增长。

受控探针复现了这个死档（独立 .NET 进程受控第 51 关，调用生产开箱与原子存档，拒绝引导保存，另一进程回读）：重启后 1/3、未标记，普通开箱变 `NeedsVideo`，引导停在开箱步骤且无重试。编辑器 UI 检查再给两个形态：「1/3，视频可点、退出被挡；若无法完成激励视频，当前没有免费出口」「3/3，视频禁用、退出不可达，战斗输入阻塞」。玩家当天锁死，跨天次数清零才解锁：不是永久坏档，但坏档持续一整天。

宠物引导是另一类错位：身份按类型，不按实例。`Egg` 原先解析成「背包里第一个 Id==1002 的蛋」，同种蛋一多就串绑，领取后阶段判定会挂到剩下的同种备胎上；孵槽被占时引导照抢，普通孵化 UI 被接管；`PetTrainingGuideBridge` 在卡片不可交互时没有出口。审查文档在「尚未验收」里预警：「`PetTrainingGuideBridge` 的 StartHatch 无空槽、Fight 卡片缺失时有等待风险。」

第三处错位在表现层：开蛋与开箱共用的动画组件 `OpeningMotion` 等待条件是 `while (!finished)`，`finished` 只由 Spine 播放完成的回调翻转，而 Stop/disable 恰好会移除这个回调——回执早已落账，奖励面板却可能永远不亮。

## 二、解决方案：同一事务、同一个蛋、有底线的等待

`3a6564de`（16:49）按审查「建议」实施：「开箱与引导标记在同一事务完成……不以广告成功作为恢复条件」。引导标记的提交搬进开箱事务：MainPage 把 `SaveWoodDraw` 注入 ShopPage（`MainPage.cs:498`），ShopPage 的存盘入口变成 `woodCheckpoint ?? runtime.TrySave`（`ShopPage.cs:33`），正常路径奖励与标记一次写盘，测试路径注入拒绝。拒绝后的回退顺序写在注释里：

```csharp
// ShopActions has staged both rewards and the daily count. A rejected save
// must unwind the guide marker before the shop unwinds its changes.
public bool SaveWoodDraw()
{
    if (disposed || Phase == ShopGuidePhase.Complete) return checkpoint();
    if (committing || models.Shop.Chests.WoodDrawCount <= 0) return false;
    committing = true;
    try { return models.Guide.CommitStep(GuideFlag.StepShop, Save); }
    finally { committing = false; }
}
```

引导标记先回退，商店再回退奖励。旧档兼容只补标记，`Observe` 的注释是原话：「Older saves can contain the reward without StepShop. Never force an ad or another draw.」（`ShopGuideFlow.cs:44`）：有次数无标记按已达成处理。当日限定也有原因，修复记录写明「跨日次数清零后无法由次数追溯历史」：次数能证明开过箱，只限今天。拒绝存档的会话内重试走原有的 `NeedsRetry` 与 RetryTalk 对话，不受影响。

`f072dae0`（16:54）把「第一个同种蛋」换成「实际孵槽里那颗」。`HatchingTarget` 从孵槽列表按 `Id==1002` 找蛋，`Egg` 绑定这个实例（`PetTrainingGuideFlow.cs:25-26`）；`CanStart` 满槽延后，注释原句「Leave the ordinary hatch UI usable until the player frees a slot.」（`:30`），腾空之前引导不动手，普通孵化照用；`Hatched` 判 `!models.Eggs.Eggs.Contains(Egg)`（`:78`），绑定的那颗真离场才发奖励；缺卡出口落在 `PetTrainingGuideBridge.cs:108`：释放锁住的滚动，`Focus(main.bagButton)` 把背包按钮交给玩家。编辑器检查注入禁用卡，验证退出按钮命中、滚动释放、恢复后真实拖动，修复记录归结为「同种蛋按实际槽位和实例推进」。

`9e66491b`（17:28）给等待画了底线：

```csharp
// The receipt is already committed. Stop/disable removes the Spine
// callback, so presentation must never hold the reward UI forever.
float deadline = Time.unscaledTime + 6;
while (!finished && effect != null && effect.IsPlaying && Time.unscaledTime < deadline) yield return null;
if (!finished)
{
    if (effect != null) effect.Stop();
    revealed();
    yield break;
}
```

出口只有两条：回调到达；组件停播或 6 秒到期，两者汇进同一个兜底分支，把已提交回执直接亮出来，不重做业务。UI 检查停止真实轨道后断言面板可关、回调只来一次、存档字节不变；修复记录同时承认边界：「未注入持续播放但无回调的超时分支」。

## 三、成熟参考方案

SQLite 对原子性的定义正好是第一笔的规格：「All changes within a single transaction in SQLite either occur completely or not at all, even if the act of writing the change out to the disk is interrupted by a program crash.」奖励与标记合写一次存盘，就是拒绝「奖励在、标记不在」这个中间态：存档里不存在半个事务。

缺标记旧档的恢复走的是对账思路。Kubernetes 控制器文档：「In Kubernetes, controllers are control loops that watch the state of your cluster, then make or request changes where needed. Each controller tries to move the current cluster state closer to the desired state.」控制器不重放历史动作，只把声明对齐到观测事实。「有次数无标记」正是这个形状：事实是已开箱，动作是把标记补上，而不是再开一箱、再看一支广告。

「第一个 Id==1002」输给实例绑定，React keys 文档解释了按值匹配的风险：「Keys tell React which array item each component corresponds to, so that it can match them up later.」「Keys must be unique among siblings.」同种蛋多颗时按类型匹配等于重复键，状态会挂到错误的实例上。「Index as a key often leads to subtle and confusing bugs.」

参考：SQLite [Atomic Commit and Crash Recovery](https://www.sqlite.org/transactional.html)、Kubernetes [Controllers](https://kubernetes.io/docs/concepts/architecture/controller/)、React [Rendering Lists](https://react.dev/learn/rendering-lists)。
