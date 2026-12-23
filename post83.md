---
title: 云存档账号绑定：空串身份、上传下载不对称与解析不偷改源档
category: sdk
date: 2026-12-23
project: 地球防卫队
---

地球防卫队 12-08 打包 10 暴露一个问题：Google 登录成功、云端明明有存档，玩家却永远进不了「使用哪份存档」的选择，界面停在游客数据上。真机是黑盒，我们往包里塞了一个只读探针（`tools/android-login-diagnostic.js`），它在登录路径上旁路观测真实请求但不打断流程，把每次云端载荷的摘要写进真机文件 `account-login-diagnostic.json`——一眼看到关键字段：云端存档里 `accountId` 是空串。修复当晚进了打包 11（`0bb389d2`，12-09），改的核心是一行校验，但根因要从半个多月前说起。

## 一、字段存在不等于已绑定

11-13 `78da9628`「google登录，云存档兼容」建起整套账号存档路由：`accountSaveAction` 按本地身份与目标账号的关系分四态（`RumbleAccountSave.ts:6`）——本地是别的账号且有云档走 `cloud`，没云档走 `fresh`；本地未绑定且有云档走 `choose`（等玩家选），没云档走 `upload`。配套的读取校验只有一个条件（当时）：

```text
if(hasOwnProperty(raw,'accountId') && raw.accountId!==accountId) throw Error('Account mismatch');
```

注释写的是「Missing legacy identity may be migrated; an explicit foreign identity must never be rewritten」——设计者眼里只有两种身份：**字段缺失**（旧档，可迁移）和**字段有值**（要么匹配要么外来，永不覆写）。第三种被漏了：**字段存在但为空串**。

空串不是脏数据，它是游客态上传的合法产物。同一版里上传守卫 `localMatchesAccount` 三个条件选一放行：本地未定（`this.account===undefined`）、档里没写 `accountId`、两边相等。游客登录时 `GameServerClient` 的 `accountId` getter 兜底返回空串（`playerId??''`），`this.account` 与档里的空串 `accountId` 恰好相等，守卫按「两边相等」放行，本地 `accountId:''` 的档原样上云；云端于是躺着一份空串档。而下载校验是另一套判定，字段存在且不等于本地身份就拒——空串在游客态对空串侥幸相等，换到登录后的真实账号就是 `''!=='B'`，按外来身份拒收。同一个字段，上传守卫把它送上去，下载校验在登录后把它挡下来，两套约束对不上，`choose` 分支就永远到不了。

11-24 `982413de`（提交名只叫「埋点」）又顺带加厚了防线：任务奖励冲突时缺 `accountId` 字段的档直接判「身份模糊」拒绝（`RumbleAccountSave.ts:22`），奖励执行记录对不上账号也拒（`:24`），写入端加了校验回读。防污染的栅栏一根根立起来，但空串这个第三态依然从所有缝隙里穿过——防线加厚救不了分类错。

## 二、空串豁免与三个钉子

12-09 的修复是给两端校验各加一个 `!==''`（`RumbleAccountSave.ts:20`、服务端 `RumbleServerCloudSave.ts:67`，行号按当前文件），注释同时升级成「Guest and missing legacy identities may be bound; a foreign account must never be rewritten」——游客身份从「缺失可迁移」升格为「可绑定」。比这一行更值得记的是测试钉死的三件事：

**规则两端对称。** 客户端 `readAccountCloudSave` 和服务端 `RumbleServerCloudSave` 必须同一条豁免规则。只改一端，另一端会在玩家下一次上传时把同款档打回 `server_cloud_account_mismatch`——不对称正是这次根因，修复不能再造一份不对称。

**解析不偷改源档。** 测试里钉着一句断言文案：「Parsing must not bind the source guest」——`readAccountCloudSave` 把云端空串档解析成账号档时，源对象本身必须保持 `accountId:''`。解析函数只读身份，绑定决策留给上层的选择界面。绑定要是被解析悄悄做掉，取消选择就没有干净的原点可退。

**取消可还原、上传有守卫。** 新增测试整段标题就是「unbound account-route cloud save waits for selection and cancellation restores the guest」：云端出现空串档时先等玩家选，取消则还原游客档，且禁止上传（`uploadAllowed=false`、`flush()` 返回 false、落盘零写入）。上传端还有三道闸兜底：选择未决期间 `safe=false`，上面两条 false 正是它的表现（`RumbleServerCloudSave.ts:164`）——选择没落地，写入端一切免谈；真要写时先过基线预检，云端快照与预期不符就抛 `server_cloud_changed`（`:261`）；最后是身份闸（`:169`），本地身份不在档里或与账号一致才允许写云。玩家选错也不会把两份身份搅在一起。

## 三、成熟参考方案

游客身份升级成正式账号是云服务的公共课题，两家主流后端的文档把语义讲得很透。

Firebase Auth 的匿名账号页把这条路径叫「Convert an anonymous account to a permanent account」，方法是「Pass the AuthCredential object to the sign-in user's link method」（`linkWithCredential`）——绑定是一个显式动作，而不是某个解析环节的副作用。文档还补了一句容易被忽略的后果：「If you "upgrade" an anonymous account by linking it to any sign-in method, the account will not get automatically deleted」——绑定后匿名身份仍在，历史不因升级而消失。这和本仓库把 `guestUuid` 连同 `accountId` 一起写进绑定后的档，是同一个取向：绑定是加字段，不是换身份。

Supabase 的匿名用户文档则把「云端已有正式账号」的岔路写成了两条路径：新用户「Link an identity to an anonymous user to make them a permanent user and keep their data」，已有账号则「sign them in to it and copy their data across instead」。它还专门警告了一步之差：调用 `signUp()` 会创建第二个用户，匿名数据留在第一个身份上——「Convert the anonymous user with `updateUser()` instead」。这条警告和「Parsing must not bind the source guest」是同构的教训：身份绑定走错了门，数据不会跟着走。

回头看这半个多月的链路：11-13 的校验没有错在「严格」，错在把身份枚举成两种；11-24 加固的防线没有错在「多余」，错在沿用了同一种枚举；12-09 的一行豁免修的是分类，钉死的三个测试修的才是纪律——同一条规则两端各写一遍、解析不碰绑定、上传守卫兜底。

参考：Firebase Auth [Anonymous authentication](https://firebase.google.com/docs/auth/web/anonymous-auth)、Supabase Auth [Convert an anonymous user](https://supabase.com/docs/guides/auth/anonymous-sign-in)（文档源码见 [supabase/supabase convert.mdx](https://github.com/supabase/supabase/blob/master/apps/docs/content/guides/auth/auth-anonymous/convert.mdx)）。
