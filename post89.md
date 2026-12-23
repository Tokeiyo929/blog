---
title: 皮肤 AB 实验：六层分配、失败落 A 与专属配置端点
category: sdk
date: 2026-12-23
project: 地球防卫队
---

地球防卫队想验证一套新鸭皮图对留存的影响，12-11 把皮肤 AB 实验合进主干（`75606471`）：A 组用本分支现有的皮肤图，B 组用主干的 40 张正常图加 40 张开火图，单独放在 `assets/Root/ab-skins/main/`，UI 头像、预览和战斗皮肤共用同一个分组感知的加载器（`docs/ab/README.md:5-8`）。框架三个文件 `RumbleAbGroup`、`RumbleAbRequest`、`RumbleAbPackage` 从主干原样拷贝。但这个实验上线第一天就带着两个坑：配置端点指向的是别人的配置，构建当轮在 Web 端炸了。

## 一、问题现象：实验上线了，分组计划没生效

README 当天就承认端点不对（`75606471` 版本原文）：CI profile 里的 `configUrl` 还是旧公共配置 `https://fzu7.com/config/ABConfig.json`，"The existing endpoint was read on December 11, 2026. It provides `AbVersion: ["a","b"]` and a weighted `0723.1` plan. It does not yet provide `1211.1`."——实验要的 `1211.1` 加权方案在服务端根本不存在，框架只能回落到 `AbVersion` 列表，新存档全部等分进 a/b，weighted 100/100 计划形同虚设。

提交后 20 分钟（12-11 18:54），`2ede4db3` 又补了一轮修复：Creator 3.8.8 的 Web 构建对迭代器展开做降级时出问题，`RumbleAbGroup`、`RumbleAssetLoader`、`RumbleGame` 等 8 个脚本里的集合迭代器逐处物化。直到 12-17（`57757f00`），端点才切成游戏专属的 `https://wujiegameserver.site/config/IdleDuckGunnerPlay.json`，同一提交里 `enableGM: true` 打开 GM 面板、versionCode 11 改 12。错误链三段：框架先行、端点迟到六天、构建降级当天就修。

## 二、解决方案：分配、粘性、校验三件事

框架的分配是一个六层优先级：URL `?group=a|b` → 构建 `ab.version` → GM 偏好 → 存档身份 → 远程分布 → A（`README.md:57-58`）。前三层命中就旁路远端请求并标记 debug（`RumbleAbGroup.ts:75-80`）；远程请求失败或配置无效时新档落 A（`RumbleAbGroup.ts:86-88` 把 `manifestStatus` 置 `failed`，README `:47` 写死 "Network failure assigns new saves to A. Existing identities are never rerolled."）。

粘性没有引入 sticky bucket，就是存档本身。`RumbleAbGroup.ts:91` 的注释钉住语义："已有分组不因方案变化或断网重新随机"——存档里已有 `abVersion` 就原样返回，`source` 记 `saved`。身份是三个字段 `abVersion`/`abPlanVersion`/`abRegisterVersion`（`README.md:60`），在进玩法前做 checkpoint，写失败就开保存保护而不是冒领一个持久分组（`RumbleGame.ts:407-411`）；云存档各自保留身份，legacy 云档沿用当次启动的分配。改 URL 或 plan 只影响新分配、不动老玩家（`README.md:48`）。

远程包过三道闸。`validateAbTables` 逐表验 schema、行数与基础表一致、行键唯一、列型兼容（`RumbleAbPackage.ts:25-41`），缓存键 `earth.ab.package.v1.<scope>.<group>`，`configUrl` 变了就作废重拉（`:47-59`）。本实验的 `RumbleStaticData` 钉死只回基础表（`RumbleStaticData.ts:33-35` "Skin-only experiment: no group may override economy or gameplay tables."），把配置注入面收窄到皮肤这一层。

剩下的是可观测性：B 组缺图回退 A 组并记入 `skinFallbacks`（`RumbleAssetLoader.ts:37-41`），请求票据防止过期的异步图覆盖新皮肤（`RumbleAssetLoader.ts:47-53`）；启动打出 `[AB] ready` 与 `abDiagnostics()`（`RumbleGame.ts:413`）；`ab_group`、`ab_plan`、`ab_register_version`、`ab_track` 冻结进新事件，已排队的历史事实不重标（`README.md:66-67`）。GM 面板由 `enableGM` 控制，`gmSetAb` 拒绝改写 URL/构建锁定（`RumbleGame.ts:2797-2802`）。

## 三、成熟参考方案

Unleash 的 stickiness 文档把这套语义说得更直白："Stickiness is how Unleash guarantees that the same user gets the same features every time."；实现是确定性哈希——"To calculate stickiness, Unleash hashes a context field together with the strategy's groupId into a number between 0 and 100 using the MurmurHash hash function."，且 "Because the process is deterministic, the same input always produces the same number."。它还有一句对照本框架最合适："If neither field is available, the calculation returns a random number and stickiness is not guaranteed."——随机数本身不构成分组，只有像本框架这样把抽中结果写进存档、再靠「不重摇」守住，随机才变成可复现的身份。Unleash 把 groupId 当重洗阀："You can also use the groupId as a stickiness reset mechanism: changing it changes the hash input, so all users are reassigned."——本框架的 `planVersion` 扮演的正是这个角色。

GrowthBook 的 Sticky Bucketing 解决的是同一个问题的另一半："Keep users in the same experiment variation when you change targeting, rollout, or sticky bucket settings mid-test."——中途改定向或放量时把用户留在原组。它的实现靠持久化：前端 `BrowserCookieStickyBucketService`、后端 `ExpressCookieStickyBucketService`、跨服务用 `RedisStickyBucketService`。本框架没有这些服务，存档就是唯一持久层，所以 checkpoint 失败开保护这条才值得写死。

Firebase A/B Testing 作为平台侧参考："You can start your experiment with a small percentage of your user base, and increase that percentage over time."——本次 1211.1 方案的 100/100 权重就是小比例起步的形态；决策阶段文档建议 "monitor your experiment until you identify a leader"。回头看验收注脚（`README.md:106-118`）：24 个 AB 用例与 437 项回归全过，但 Web 视觉验收明确声明 "No successful A/B screenshots or on-device acceptance are claimed."——实验框架上线了，判定还远未开始。

参考：Unleash [Stickiness](https://docs.getunleash.io/concepts/stickiness)、GrowthBook [Sticky Bucketing](https://docs.growthbook.io/app/sticky-bucketing)、Firebase [A/B Testing](https://firebase.google.com/docs/ab-testing)。
