---
title: 假排行榜实现
category: gameplay
date: 2026-12-22
project: 兽人
---

《兽人》HordeRush-RE 的战团结算弹窗显示 FINAL RANK "-" 和 Wave 1 (0%)。12-15 用 49 个按 runKey 生成的机器人，把离线名次做成可复现数据。

## 一、没有服务时，榜单只剩一个横杠

第一版把服务边界守得很干净：`notes/reimplementation.md` 写的是「LEADERBOARD REQUIRES EXTERNAL SERVICE」，`notes/external-service-boundaries.md` 也明确没有验证回包就不把本地排名当成权威名次。榜单入口只显示错误态，结算弹窗只读存档里的 `LocalRank`。这个选择在当时站得住。原版的名次和宝石、勋章、塔代币都由活动服务发，本地瞎编一个名次只会骗人。

bug 出现在没有渠道适配器的时候。`EventResultPopupView.PresentSummary` 里 `place > 0 ? "#place" : "-"`，本地记录的名次是 0，屏幕上就是 `-`。战团分数为 0 时分数位也写死 `-`；按波次显示走 `Wave {whole+1} ({percent}%)`，0 分于是变成「Wave 1 (0%)」。`HordeEventBattleSceneSmoke.cs` 当时断言的也是空态文案「Check your connection」。结算面板只剩横杠名次，领取按钮也不在。

## 二、用 runKey 生成一支固定对手队伍

12-15 的 `604c817a`「人机排行」新增 `SimulatedLeaderboard.cs`：7 个前缀乘 7 个后缀得到 49 个对手，名字、起始分、终点分和活跃比例都由 runKey 决定。种子是对 runKey 逐字符做 `seed * 31 + digit`，再交给项目自带的 xorshift32 `HordeRandom`。17 与 49 互质，`(offset + index * 17) % 49` 跑一圈不会重名。第一版只在没有已确认名次、且服务没回包或回包里没有玩家时补这张榜；smoke 断言随之从空态文案改成至少两行 NPC 名字。

```csharp
uint seed = 1;
foreach (char digit in runKey)
    seed = unchecked(seed * 31 + digit);
var random = new HordeRandom(seed | 1);
int count = Prefixes.Length * Suffixes.Length;
int offset = random.NextIndex(count);
for (int index = 0; index < count; index++)
{
    int nameIndex = (offset + index * 17) % count;
    string name = Prefixes[nameIndex / Suffixes.Length] + Suffixes[nameIndex % Suffixes.Length];
    double start = .1 + random.NextFloat() * 2;
    double finish = 4 + 42 * random.NextFloat();
    double activeFraction = .35 + .65 * random.NextFloat();
    double progress = Math.Sqrt(Math.Min(1, elapsed / activeFraction));
}
```

`random.NextFloat()` 的调用顺序固定，同一 runKey 换台设备也是同一批对手；片段末尾再按 points 模式取整写入 `opponents[index]`。分数也不是一次算完就固定：`LongTermDefaults.HordeEventWindow` 是 72 小时，`growthMinutes = (72 - 2) * 60 = 4200`，当前分钟数除以 4200 得到 `elapsed`，`Math.Sqrt` 让前期涨得快、后期收住，到第 70 小时封顶。名次就是分数高于自己的人数：

```csharp
internal int RankFor(double score) => 1 + opponents.Count(row => row.Score > score);

internal static int FinalRank(EventWindow window, string runKey, double score, bool points)
{
    if (!window.TryEndForKey(runKey, out DateTime end)) return 0;
    return ForWindow(null, window, runKey, end.AddTicks(-1), string.Empty, points).RankFor(score);
}
```

同日稍后的 `2f921405` 把这条榜从「服务为空时的兜底」提成唯一的本地名次来源：HUD、结算弹窗、排行榜页面都读 `GetLocalLeaderboard()`；服务端回包继续负责奖励预览和存档元数据，不再抢名次。窗口结束后的结算用 `FinalRank()` 取 `end.AddTicks(-1)` 的榜单，保证离线结算和玩家最后一刻看到的榜一致。`SceneNavigation.HordeResults.cs` 同时把无服务分支改成 `localOnly`：摘要直接展示、`nextResultFetch` 设为无穷大、关闭时写 `LocalSummarySeen`，不再挂在等回包的状态上。围城那边同样接了 `LocalResultPreview` 和 `ClaimLocalResult`。

## 三、成熟做法也是先钉住种子

Godot 的随机数文档写得直接：相同种子每次运行得到相同序列；`RandomNumberGenerator.seed` 用来初始化状态。它还提醒相近种子可能给出相近序列，外部种子最好先哈希——这正是我们先把 runKey 压成 uint 的原因。.NET 的 `Random(Int32)` 文档也拿固定种子举例：同一个种子重建对象，会生成同一串数。

我们的取舍是把这个机制用在展示层：49 个机器人不是真人，假名次也不代表权威排名。接了渠道服务时，正式结算和奖励仍走回包，但界面名次已经统一由本地榜给出；没服务时，本地至少能给出一条稳定的对照线。本地领奖会按这条假榜给档位。测试里 9572 转生分落在第 1 名，拿到 1600 宝石、550 勋章和 400 塔代币；波次 0.5 分落在第 50 名，三档奖励是 400、200、100。这些数字只在离线模式出现，不能当成服务端结算结果。`LongTermChecks` 重跑全绿，49 个名字不重、0 分排第 50、满分排第 1；70 小时后榜单冻结，72 小时后返回 null。

## 心得

`604c817a` 的提交信息只有「人机排行」四个字，但它解决的是界面上那条刺眼的 `-`。榜单这块没把服务端搬到本地，随机源、时间推进和名次算法都收在 `SimulatedLeaderboard.cs` 里。adapter 边界还留着：假名次只用于界面和离线档位，正式结算仍要等渠道回包。

## 参考

- [随机数生成（Godot 4.x 文档）](https://docs.godotengine.org/zh-cn/4.x/tutorials/math/random_number_generation.html)
- [RandomNumberGenerator（Godot 4.4 文档）](https://docs.godotengine.org/zh-cn/4.4/classes/class_randomnumbergenerator.html)
- [Random 构造函数（Microsoft Learn）](https://learn.microsoft.com/zh-cn/dotnet/API/system.random.-ctor)
