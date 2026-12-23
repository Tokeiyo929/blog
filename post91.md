---
title: APK 分支同步：190 文件一次搬运、单日十还原与守卫断言
category: sdk
date: 2026-12-23
project: 地球防卫队
---

地球防卫队的 APK 发布分支是从主开发分支下游切出来的，两边长期并行改。12-04 的一次同步（`8e48f342`）一口气搬了 190 个文件、+38992/-20951 行，其中夹带了五套明确不想进 APK 的玩法：战斗空投、金币补给弹窗、存钱罐广告激活、攻速增益、签到重设计。四天后（12-08）单日十个提交把该还原的逐个还原，并把「不拿什么」写成守卫断言，当晚 `724dcd97` 出包。这次复盘的关键结论是：下游分支同步的难点不在「拿什么」，而在保证「不拿的真的不在」——纸面排除会被下一次同步原样冲掉，只有物理删除加断言固化才守得住。

## 一、问题现象：纸面排除挡不住整包搬运

同步提交本身带着三件套工具，意图写在注释里。成员级拷贝器自述「Scoped migration helper: copy reviewed class members, never whole APK service files.」（`tools/apk-main-sync.cjs:1`）；数据白名单自述「Deliberately allowlisted data changes; paid pig, gun types and skin mappings stay local.」（`tools/apk-main-sync-data.cjs:1`）；文案白名单用正则圈范围 `/^(Buff_(?!Firepower)|Skin_Intro|...|DailyCheck_|...)/`（`tools/apk-main-sync-localize.cjs:7`）。同一份同步文档里也列了排除清单。意图没有问题，问题是排除只停留在纸面：`8e48f342` 的 diff 里，`RumbleAirdrop.ts` 172 行新增、`PopupUpgradeGold.prefab` 3253 行新增、签到四个新脚本整套入库，`RumbleGame.ts` 净增 441 行、`RumbleBuffs.ts` 净增 35 行——同一份同步文档自己写着「The initial sync included airdrop claims; those are now excluded from APK as noted above.」（`docs/apk-main-sync-20261204.md:59`），代码却原样躺在仓库里。更微妙的是白名单工具本身也放行了一部分后来被还原的东西：文案白名单的 `DailyCheck_` 前缀把签到文案全量放行，`Buff_(?!Firepower)` 把攻速增益文案一并放行——排除清单是演化出来的，12-04 那一版它自己都不完整。

## 二、解决方案：单日十还原与三层固化

12-08 从 11:04 到 16:17 落了十个提交，分两类。还原类六个：`3d652e9f` 删掉存钱罐广告激活——`activateDiamondPig` 在 `RumbleGame.ts` 现在零命中，`diamond-pig-runtime.cjs` 61 行用例整文件删除；`4d6c041a` 还原增益——删掉 `speedBuffTime` 字段、删掉 `comboActive` 组合技和「三 buff 齐 4 倍」的乘区，金币奖励回到 `this.buffs.active(0)?3:1` 一行（`RumbleGame.ts:3142`）；`c95adcce` 删签到四个新脚本、prefab 回退 32002 行；`5822eb45` 还原基地加固的三行动态奖励（`refreshTripleRow`），顺带新增 `tests/base-shared-confirm-runtime.cjs`；`b717ccf7` 把空投三件（`RumbleAirdrop.ts`、`RumbleAirdropRules.ts`、`PopupUpgradeGold.prefab`）从仓库里物理删除；`c86f9482` 删广告达人任务。修正类四个（设置图标、抽卡按钮抽成共享 `RumbleDailyDrawButton.ts`、内购卡片点击范围、商店已购反馈）保留 main 侧的改动——还原和修正不是一回事。

真正让这套链守得住的是第三层：守卫断言。`tests/apk-main-sync.cjs` 里现在钉着四条。空投条最直白：三个文件必须不存在（`assert(!fs.existsSync(...))`），且四个关键文件里不许再出现 `airdrop|upgrade.?gold` 字样；攻速条把行为钉死——增益对象对 type 2 必须 `!b.active(2)` 且 `!b.add(2)`；签到条查数据面——Define 表不许有任何 `daily_check_video_*` 键（`!rules.rows('Define').some(row=>/^daily_check_video_/.test(row._index))`），`claimVideo` 必须是 `undefined`；复活金条把「免费 1 倍、看广告 3 倍、买券 3 倍」的语义整段断言。为什么是断言而不是把还原做一次就完？因为 git 官方文档对还原合并提交有一个警告性的语义：还原一个合并提交，等于声明永远不要那次合并带来的树变更，之后的合并只会带来不属于那次合并祖先的变更——换句话说，还原之后如果照常再同步一次 main，被还原的内容不会自动挡在门外。断言把这层脆弱性变成可执行的合同：下一次同步无论搬进来什么，测试先失败。

## 三、成熟参考方案

Linux 内核 stable 分支的 backport 纪律是「拿什么」的官方答案，规则清单写死在文档里：补丁必须「It must be obviously correct and tested.」，尺寸上限「It cannot be bigger than 100 lines, with context.」，并且「No 'trivial' fixes without benefit for users」——每一条都在把「大包搬运」往「逐条挑选」上逼；即便有偏差也要「this must be very clearly documented and justified in the patch description.」。APK 分支的成员级拷贝器是同一纪律的工具化：拷成员、拷文案白名单，把大 diff 拆成可审查的最小集合。

git revert 的合并语义是「不拿什么」的机制说明：「Given one or more existing commits, revert the changes that the related patches introduce, and record some new commits that record them.」——还原不是删历史，是新增反向提交。而合并提交的还原有额外后果：「Reverting a merge commit declares that you will never want the tree changes brought in by the merge. As a result, later merges will only bring in tree changes introduced by commits that are not ancestors of the previously reverted merge.」这解释了为什么单靠一次还原守不住下游分支，也解释了为什么排除意图必须另有载体。

AndroidX 的 updateApi 机制是「怎么保证」的工程范本：贡献文档要求「When you make changes to an API, you need to run: ./gradlew updateApi」，目的是「keep track of API changes and avoid inadvertently adding APIs or introduce backwards incompatible changes」，并且「CI build will already check for these」。它维护的是一份版本化的文本清单——`activity/activity/api/1.0.0.txt` 到 `1.10.0-beta01.txt` 每版一份入库——API 面不是口头约定，是能 diff、能断言的事实文件。APK 分支的守卫断言是同一思路：把「这个分支不要什么」写成机器可查的测试，同步纪律从文档约束变成 CI 红灯。

参考：Linux [stable-kernel-rules](https://docs.kernel.org/process/stable-kernel-rules.html)、git [revert](https://git-scm.com/docs/git-revert)、AndroidX [contributing](https://github.com/androidx/androidx/blob/main/CONTRIBUTING.md)。
