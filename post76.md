---
title: 离线缓存的写队列与三方对比同步
category: sdk
date: 2026-12-23
project: MyFood
---

MyFood 是一款记食品的 iOS 应用，要求全功能离线可用：断网建档、改详情、删记录都先落本地，恢复联网后自动同步。OfflineStore 把磁盘缓存、写队列、同步引擎收进 600 行，出生四天连修三处：首启挂死、CI 冒烟必崩、watchdog 击杀。

## 一、三处崩溃，都在写盘时机上

第一处是自死锁。首次启动无缓存，`mergeRecords` 走 `loadJSON` 读文件，而它自己已持有全局锁——NSLock 不可重入，第二次 `lock()` 永久等待。`b03eaa9` 改出 `loadJSONUnlocked`，并在文件里立约：「NSLock 不可重入：持锁内部一律走 *Unlocked 版本，公开方法仅做薄封装」（`OfflineStore.swift:91`）。

第二处是 `3b9ab86`。性能优化把磁盘写挪进后台串行队列（write-behind），但三方对比的 `compute()` 写完暂存文件立即读回来——后台队列还没落盘，读到旧文件，冲突判定落空后数组下标越界，CI 冒烟必崩。修法是把「写完即读」的文件退回同步写，文件头把例外写明（`OfflineStore.swift:102`）：

```csharp
// 缓存写盘走后台串行队列（write-behind），读取和待同步操作仍同步执行。
// 例外：pending.json 必须同步写（同步引擎自身依赖它）；
// 同步 stash/快照也必须同步写——写完立即被 compute() 同步读，
// write-behind 会读到旧文件，冲突判定基于陈旧数据。
private static let ioQueue = DispatchQueue(label: "myfood.offline.io", qos: .utility)

// 测试与 wipeAll 前调用：等挂起的写盘全部落完
static func flushIO() { ioQueue.sync {} }
```

第三处是 `57da283`。字段归一升级后 97 条记录首次大量自愈，逐条「全量读＋全量校验＋同步写」把主线程卡过 10 秒死线，watchdog 击杀进程，crash 日志里的 `0x8BADF00D` 就是 iOS 看门狗超时的专用码。修法是把 N 次读写合并成一次批量并入快照。三处都在回答同一个问题：这个文件的下一个读者是谁——写盘必须赶在它读之前完成。

## 二、队列的复杂度不在排队，在改写与撤销

写队列每条操作是一个 `PendingMutation`：create/patch/delete 三类，create 带服务端幂等键 `client_key`，重放失败下次仍用同一键，服务端去重后不会重复建档。本地新建的记录没有服务端 id，用负数 id 占位并置顶排序；对它做的 patch 排在 create 后面，目标也是这个负数 id。

真正的难点在 create 成功之后：本地记录要换成服务端 id，队列里所有指向负数 id 的 patch 必须跟着改写，否则目标悬空。`resolvePending`（`OfflineStore.swift:386`）：

```csharp
// create 成功后：把后续指向该本地记录的 patch 改写为服务端 id
static func resolvePending(clientKey: String, serverId: Int) {
    lock.lock(); defer { lock.unlock() }
    var list = pendingList()
    for i in list.indices where list[i].clientKey == clientKey && list[i].kind == "patch" {
        list[i].serverId = serverId
        list[i].clientKey = nil
    }
    savePendingUnlocked(list)
}
```

撤销也有讲究：离线删除一条还没同步的本地新建，不是往队列加一条 delete，而是 `cancelPendingCreate` 连带撤销同 client_key 的 create 和它的全部 patch（`d2eca1c`），再回收不再被引用的本地图。删一条服务端已有的记录，才是加 delete 队列项。

同步判定用 git 式三方对比（`8c583e6`），文件头注释就是模型（`SyncDiff.swift:3`）：

```csharp
// 三方对比模型（对齐 git）：
//   快照 synced.json = 上次同步完成时的远端状态（base）
//   本地 records 缓存 + 离线队列 = 工作区（ours）
//   暂存 remote.json = 静默拉取的远端现状（theirs，只存不应用，等同 git fetch）
// ↑pendingCount = 本地待推送；↓ = 远端新增/变化/删除；
// ⚠ = 同一条记录两边都改（整条二选一解决）。
```

冲突不自动合并，整条记录二选一让人点；自己刚推的内容并回快照（`4e1b6d4`），避免下一轮被误报成远端更新；图片 URL 剥掉会轮换的签名参数再比，只比稳定路径。

## 三、成熟方案：Redis、CouchDB 与 git 的先例

Redis AOF 的 `appendfsync everysec` 就是 write-behind 的原型：fsync 交给后台线程，主线程尽量在不阻塞 fsync 时写——「so you can only lose one second worth of writes」。Redis 拿一秒丢数据换性能，前提是它的数据只是日志，没有「写完立即读」的读者；MyFood 的暂存文件写完就被三方对比同步读，只能退回同步写。

CouchDB 的复制协议把同步做成可续传的：每次复制的起点记为 checkpoint，「in the case of Replication failure the replication can resume from last point of success」；两边并发改同一条文档不裁决胜负，而是留下多个冲突修订版本，「Documents may have multiple Leaf Revisions (aka Conflict Revisions) due to concurrent updates」。MyFood 的写队列重放就是 checkpoint 续传，⚠ 三态就是冲突版本并存——裁决交给看配置界面的人。

git 是这个三方模型的本尊：「Git does a simple three-way merge, using the two snapshots pointed to by the branch tips and the common ancestor of the two」——synced.json 就是那个共同祖先。冲突时 git 也不聪明：「you have to either choose one side or the other or merge the contents yourself」，整条二选一不丢数据。

## 心得

队列的复杂度不在排队，在每条操作的配套：改写（resolvePending）、撤销（cancelPendingCreate）、幂等键，少一样队列就是坑。同步写退得起，是因为队列和快照都是百级记录的小 JSON——同步写只对小文件便宜，大文件才轮到 write-behind。

## 参考

- [Redis persistence — redis.io](https://redis.io/docs/latest/operate/oss_and_stack/management/persistence/)
- [CouchDB Replication Protocol — docs.couchdb.org](https://docs.couchdb.org/en/stable/replication/protocol.html)
- [Pro Git: Basic Branching and Merging — git-scm.com](https://git-scm.com/book/en/v2/Git-Branching-Basic-Branching-and-Merging)
