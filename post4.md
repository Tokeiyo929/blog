---
title: 存档先对账再落盘：账对不上就抛异常，冲突不选边
category: "[代码解析]"
date: 2026-11-18
project: 猫骑士（Unity 小游戏）
---

猫骑士不用 PlayerPrefs 存档：15 个模块打进一个事务落盘，保存前先对账，账对不上直接抛异常；云同步冲突只置 Conflict，不自动选边。11 月中旬一次时间戳类型不符把它试了出来。

## 一、时间戳变成字符串，云端存档载了三天不回来

云存档 11-13 上线（`7cd03a0b`）：微信/抖音的存档走 HTTPS 上传下载，服务端回 `loadGameFile`，时间戳字段用 `Number()` 验，这个检查只认 JSON 的 Integer/Float 类型。本地信封里时间戳确实是数字，全链路都是自己人写的，当时没觉得这有什么。三天后 `57ca105f` 修掉一个真 bug：服务端把持久化的 Long 序列化成十进制字符串，类型检查不认，每一次云载入都抛 `Cloud load rejected or incomplete`，云端存档一张都载不回来。修复是 `TryRemoteTimestamp` 双形态解析：

```csharp
private static bool TryRemoteTimestamp(JToken value, out double timestamp)
{
    // The server serializes persisted Long timestamps as decimal strings.
    if (value?.Type == JTokenType.String)
        return double.TryParse((string)value, NumberStyles.None, CultureInfo.InvariantCulture, out timestamp) &&
            timestamp > 0 && !double.IsInfinity(timestamp);
    timestamp = ChannelAccountStorage.Number(value) ? (double)value : 0;
    return timestamp > 0;
}
```

字符串走 invariant 解析，数字走原路。修复之外，服务端契约当天落成 `Evidence/wechat-cloud-contract-20261116.json`，`ci/tests/test-wechat-runtime-adaptation.cjs` 补了 70 行用例。跨进程边界的数据，类型不可信，值形态得写进契约。

## 二、保存是事务，冲突只置状态

`AccountPersistence.cs` 的 `TrySave()` 把落盘做成事务：

```csharp
long capturedRevision = revision;
var snapshot = models.Session.CreateStorageSnapshot(version());
// Detect an external replacement before overwriting another account/cloud decision.
if (!JToken.DeepEquals(committed, storage.Load())) throw new InvalidOperationException("Account storage changed since restore; retain both states for recovery");
storage.Save(snapshot);
committed = (JObject)snapshot.DeepClone();
// Serializers own the latest values; earlier side notifications must not overwrite them.
if (revision == capturedRevision) pending.Clear();
```

真正守门的是 DeepEquals 那一行：恢复之后如果存储被别的进程、别的账号或一次云同步决定改过，保存直接抛异常，异常消息就是处置方案——两份状态都留着，人来裁决。前面有 `saving` 重入守卫挡并发；`revision` 比对保证保存期间来的新变更不清 pending，留给下一轮。这套守卫 11-11 就定下了（`5c617a5b`），11-24 给调试清档加路径时原样复制（`e8e952c6`），那句「存档已被外部修改，请重启后重试」和英文异常是同一个态度。

云同步的冲突判定在 `ChannelAccountSession.cs` 是三处显式检查，一处命中就置 Conflict 返回：

```csharp
if (local != null && Storage.RemoteTimestamp != 0) { Status = "Conflict"; return; }
// ...
else if (remote.Timestamp != Storage.RemoteTimestamp || !Storage.MatchesBase(remote.Records)) { Status = "Conflict"; return; }
```

命中即返回、不试着合并，是因为脏检测只看信封里的 `syncedHash`：`Hash(records)` 对不上即为脏。冲突不自动合并、不挑一边覆盖，状态交给上层 UI。「不猜」还写进了更底层：15 个模块 id 写死成长数组（`AccountStorageCodec.cs:45`），21 个旁路键写死成集合，对不上的键抛 `Conflicting unowned storage key: …; retain it for recovery`。坏档宁可停住，不静默重建。回归不靠手测：dotnet、Unity 编辑器各 30,801 条 account 断言，重启恢复另计 3,754 条，1396 个代码哈希逐一对账（`Migration/Evidence/account-storage-verification.json`）；渠道同步另有一层向量对照，`Tools/account-session-vectors.cjs` 在 vm 里加载 Laya 源工程的 TS 实现，新旧两端同样输入逐例比对，迁移不等于重写。

## 三、SQLite 和 Git 给的是同一个答案

SQLite 文档把原子提交写成第一句："Atomic commit means that either all database changes within a single transaction occur or none of them occur."，回滚日志 "contains all information needed to restore the database back to its original state"。桌面端的 `AtomicJsonSave` 是同一动作的小号版本：先写临时文件、flush，再 `File.Replace` 换主档，旧档留成 `.bak`。冲突不自动合并，Git 是最有名的先例："Git hasn't automatically created a new merge commit. It has paused the process while you resolve the conflict."。区别只在裁决人：数据库交给重启，Git 交给工程师；玩家存档，裁决人是玩家面前的人。所以异常消息里直接写下一步怎么办。

## 心得

存档出问题，最贵的动作是猜：猜哪份新、猜能不能覆盖。类型检查那次猜错了边界，三天拒掉全部云端存档；事务这边干脆不猜，对不上账就停，两份都留着。停住是便宜的，一行 `DeepEquals`；覆盖错了才贵，玩家丢的就是存档本身。

## 参考

- [Atomic Commit In SQLite — SQLite 官方文档](https://www.sqlite.org/atomiccommit.html)："either all database changes within a single transaction occur or none of them occur"
- [Git Branching: Basic Branching and Merging — Pro Git](https://git-scm.com/book/en/v2/Git-Branching-Basic-Branching-and-Merging)："It has paused the process while you resolve the conflict"
