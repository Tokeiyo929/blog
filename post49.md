---
title: 独立云档服务端实现
category: "[代码解析]"
date: 2026-12-22
project: 兽人
---

《兽人》（Horde Gates）的 Google 账号云档分两晚接通：12-15 客户端接入（`1b0858fa`），12-18 独立服务端上线（`6a91c978`）——221 行 Python、五组服务端测试、新加坡生产部署（`9d833882`）。服务只接收 Horde Gates 的 Google 登录存档，Earth 继续用原接口，游客进度不迁移；只有已验签的 Firebase UID 能碰云档。

## 一、为什么要独立建一个服务端

Earth 的云档协议（`/client/login` 加 `/saves/current`）是现成的，客户端直接复用。但生产环境不能把两个游戏的存档混进一份接口和数据：Horde Gates 的 `gameId` 对应独立的 Firebase 项目，与内部埋点项目分开配置；埋点那边 `fzu7.com` 控制台压根没有这个 Android 项目，必须另建。CI 用测试锁死了配置隔离（`06e8e6b6`），断言原句是 "Android verifier must ignore the common cloud project"——公共 Profile 里的云档配置不允许漏进 Android 端。

客户端先踩了一个自己的坑。初版 `LoginReply` 只解析 `accessToken`，收到响应只要 JSON 能解析就当登录成功。服务端失败时返回 `{"success": false, "outcome": ...}`，`accessToken` 根本不存在，客户端把空值当令牌继续走——13 分钟后 `47ff1720` 修复，解析加上 `success` 字段，失败时令牌置空。为什么当时会这么写：请求层判断的是「网络成功 + JSON 合法」，而登录协议的成败藏在业务字段里，两层判断没有对齐。

## 二、验签、幂等回执和乐观锁

服务端不引 Firebase Admin SDK，自己验 ID token：从 Google 固定的 JWKS 端点取 RS256 公钥，按 issuer、audience、`sub` 严校验，还强制 `sign_in_provider == "google.com"` 并拒绝 tenant 声明。代码里留了句注释："Never follow a token-supplied URL. Unknown kids cannot force repeated downloads."——未知 `kid` 不触发重复下载公钥，30 秒退避防打爆上游。登录成功后发 120 秒的 `accessToken`，数据库只存它的 SHA256 哈希。

写档的完整性靠幂等回执加乐观锁，两者在同一个事务里：

```python
db.execute("BEGIN IMMEDIATE")
previous = db.execute("SELECT payload_hash, revision FROM receipts WHERE uid=? AND request_id=?",
                      (uid, key)).fetchone()
if previous:
    if previous != (fingerprint, expected + 1):
        raise Fault(409, "idempotency_conflict")
    return {"outcome": "saved", "revision": previous[1]}
row = db.execute("SELECT revision FROM profiles WHERE uid=?", (uid,)).fetchone()
if expected != (row[0] if row else 0):
    raise Fault(409, "revision_conflict")
```

客户端每次上传带一个幂等键，重试同一请求返回首次的版本号，网络超时后安全重发；同键不同内容判 409。`expectedRevision` 不等于服务端当前版本也判 409，禁止直接覆盖。每个账号保留最近 64 条回执。客户端侧同样不省事：同步前比对本地存档、上次同步检查点和远端三方的哈希——本地明确比检查点新就直接上传，本地没动而远端变了就接受远端，两种都判不了才弹窗让玩家选（`AndroidCloudSave.cs`）。判定依据里的命名空间 ID 由服务地址、`gameId` 和环境哈希而来，设备切换端点不会串档。

## 三、幂等和冲突的成熟先例

Stripe 的幂等请求机制与回执表同构：`Idempotency-Key` 至少保留 24 小时，重试返回首次的状态码和响应体（包括 500），同键不同参数直接报 `idempotency_error`——我们的 409 `idempotency_conflict` 就是这条规则，只是按账号保留 64 条而非全局 24 小时。Play 游戏服务的 Saved Games 则把冲突裁决交给了游戏：`SnapshotsClient.open()` 返回 `DataOrConflict`，冲突时同时给出服务器版本与本机版本，官方文档明确「你的游戏必须决定选择其中一个或合并」，通常让玩家决策。我们的三路判定先自动处理两种可判定的情形，判不了才进弹窗。Play 官方还专门警告访客账号连云档时不得自动覆盖，与此处「不迁移游客进度、只有已验证 UID 能碰云档」的设定一致。

## 心得

云档最难的不是传文件，是每条失败路径都不弄丢数据。登录这里有网络成功和业务成功两层判断；重发靠幂等键兜住；冲突靠可判定的规则加玩家裁决。代价照实说：SQLite 单机存储还没有异地备份，正式 Google 登录的双设备验收在 Firebase 配置补完后才能做。

## 参考

- [幂等请求（Stripe API 文档）](https://docs.stripe.com/api/idempotent_requests)：幂等键保留时长、重放首次响应、同键不同参数报错
- [Android 游戏的存档（Play 游戏服务）](https://developer.android.com/games/pgs/savedgames)：冲突解决机制、服务器与本地版本、访客账号警告
- [验证 ID 令牌（Firebase Admin 文档）](https://firebase.google.com/docs/auth/admin/verify-id-tokens)：RS256 签名、issuer、audience 与 `sub` 的验证要求
- 项目内：`services/horde-cloud/README.md` 部署与回滚记录、`ci/horderush/README.md` 项目隔离口径
