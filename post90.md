---
title: 首关难度 AB 包：同名表覆盖、四次削血与切包清档
category: gameplay
date: 2026-12-23
project: 炮塔大作战
---

猫骑士的首关卡人：11-09～11-17 的运营数据里，第 1 关通关率约 9.73%，失败用户率约 95.49%，平均失败 3.26 次；第 2、3 关分别是 61.47% 和 90.43%（`上线后关卡数值迭代记录_V1.md:16-18`）。问题集中在第 1 关，但直接改主线数值表是死路：所有玩家同时换数值，既没有对照组，回滚还得再发一版。所以方案是"包"——把削过的难度表放进独立的 GroupB，用 AB 分组只把一部分新玩家送进去。11-18 16:38 机制提交落库（`799ec573`），之后 76 分钟里连落四个数值提交（`fd24c4c3`、`ce1ee608`、`83316fd1`、`d7761f85`），次日再补一个切包清档工具（`996192b3`）。

## 一、问题现象：AB 包机制早就写好了，开关却是焊死的

翻 `SysAbGroup` 才发现，分组机制的骨架早就存在，但远端配置拉回来后被扔掉——旧代码写的是 `this.abVersionList = ['a']//abVersionList;`：解析结果不赋值，版本列表永远焊死在 `['a']`，新玩家"随机"到的永远是 a，任何 AB 配置都从未生效过。`799ec573` 的核心一行就是把注释接回去（`SysAbGroup.ts:150`），拉取失败才回落默认版本 `c`（`:156`）。这一环不接，后面的数值链全都无处安放。

## 二、解决方案：一次接通、四次削血、一次清档

### 机制：optional 的 GroupB 同名覆盖

B 组的加载计划是"默认包永远在，实验包 optional"：`AB_BUNDLE_MAP` 里 a 只有 `[Group]`，b 是 `[Group, GroupB optional:true]`（`SysAbGroup.ts:42-46`）。GroupB 加载失败只是 `files: []` 加一条 warn，不影响进游戏（`StaticDataHelper.ts:238-243`）——失败落安全侧，这是 AB 包和热更包的本质区别。

覆盖规则在收集阶段完成：加载计划按源顺序倒序排优先级，高优先级数据源已收的表，低优先级同名表直接跳过（`StaticDataHelper.ts:252-264`），注释写死语义："加载多组静态数据，高优先级数据源会跳过低优先级同名表"（`:271`）。策划文档同口径："B包加载时以GroupB同名表覆盖默认表"（`迭代记录_V1.md:32`）。地图是特例——`isStaticDBAsset` 把 `terrainmaps/` 从通用表收集中排除（`:228-231`），改由 `TerrainMapAssetLoader` 按单图声明处理："缺少覆盖图时继续基础包；已声明的地图加载失败则报错，避免分组与实图不一致。"（`TerrainMapAssetLoader.ts:17-22`）——覆盖可以缺省，不能错位。

### 数值：76 分钟四次削血

四个提交是逐层收紧的链：普通单位 → Boss 表 → 大矿石 → 全关卡定案。

1. `fd24c4c3`（16:42）：`GroupB/TerrainMaps/2.json` 里 545 处 `hpScale` 乘 0.8（如 0.6237→0.49896），倍率保留 6 位小数；文档特意标注"实际生命仍按程序取整，低血量单位的最终降幅可能略有偏差"（`迭代记录_V1.md:25`）。等效跨关 K 从 1.10 降到 0.88，六阶段等效倍率 0.88/1.32/2.20/3.52/3.52/3.52（`:26-27`）。
2. `ce1ee608`（16:55）：`Boss1001Stage.json` 整表复制进 GroupB（834 行、39 个 Boss），第 1 关 Boss 各生命 -20%：Boss 本体 10000→8000（`迭代记录_V1.md:36`），大矿石随普通单位降到 1680。
3. `83316fd1`（17:14）：大矿石单独切到 1050——不是再乘 0.8，而是按原版 2100 的 50% 直算（B 包列现值，`迭代记录_V1.md:38`）。原因写在文档里："大矿石按剩余生命结算撞击，降低生命也会降低其剩余生命对应的撞击伤害。"（`:46`）——撞死人的车，砍血等于砍伤害。
4. `d7761f85`（17:58）：定案扩到全关卡，`id=1～39` 的大矿石统一为原版成长值的 50%，文档记录"第1关从B包1680降到1050，再降37.5%"（`:62`），当天实机多轮验证通过（`:64`）。

全程的纪律写在同一份文档里：地图布局、敌人数量、攻击倍率、功能箱、武器、战车、肉鸽和经济配置全部不动（`:28`）；"若仍偏难，只继续调整第1关生命数值，不直接修改武器、战车、攻击力或经济配置。"（`:58`）——AB 包只换生命，绝不夹带玩法改动。

### 清档：切包的另一半

新玩家的归桶逻辑本身有三道闸：拉配置 → 没有归桶记录就 `randomAbVersion` 等分（`SysAbGroup.ts:71-77`、`:223-226`）→ 不在远端开放名单里的版本一律归回默认 c（`:79-83`、`:228-230`）。但测试者要主动进 B，就得有切包工具。GM 面板加了「强切 A」「强切 B」按钮（`DebugFrame.ts:431`），`setAbVersion` 先校验目标版本在远端名单内（`SysAbGroup.ts:134`），切完 `cc.game.restart()` 生效。

真正的坑在存档侧：归桶信息跟着存档走，且"云存档已恢复；首条埋点前落盘，避免退出后升级重新归桶。"（`SysAbGroup.ts:61`）——要重新归桶，就得连云档一起删；而退出时的自动上传又会把刚删掉的档原样写回云上。`996192b3` 的 `CloudSavesHelper.del()` 因此分三步：先挂起本轮上传，再等所有在途上传请求落定，成功后才清云档，注释原句"等旧档上传结束后再清云档，避免在途请求把旧档写回。"；「清本地及云档」按钮挂在 GM 面板（`DebugFrame.ts:364`）。配套 152 行 `debug-save-ab.test.cjs` 钉住这条时序。

观察指标和定案条件同一天写进文档：通关率从约 10% 提到 30%～50%、平均失败次数降到 2 次以内、进第 2 关转化改善、且第 2 关通关率无异常（`迭代记录_V1.md:50-53`）。四条全满足才转正；目前第 1 关实机已过，运营数据未回（Boss 表首行备注原文："B包第1关，大矿石原版50%已实机确认，其余生命80%，运营待验证"）。

## 三、成熟参考方案

Kubernetes 的 kustomize 把"覆盖不改基线"制度化："Manage traditional variants of a configuration - like development, staging and production - using overlays that modify a common base."——base 加 overlay 出变体，和 Group 加 GroupB 同构。它的 fork 场景更贴："The resources in this directory could be a fork of someone else's configuration. If so, you can easily rebase from the source material to capture improvements, because you don't modify the resources directly."——不直接改源配置，才能永远 rebase 回上游；B 包不改 Group，A 组基线和"原版"参照系就永远干净。

Android 构建系统的 source set 合并规则是同一件事的官方表述："If there are resources with the same name defined in two or more source sets, priority is given in the same order as the list in the previous example."——同名资源按源集顺序定优先级，Gradle 用声明顺序，本项目用加载计划倒序，机制同源。WordPress 子主题是内容侧的变体："Child themes are extensions of a parent theme. They allow you to modify an existing theme without directly editing that theme's code."，同名文件即覆盖："you have the option to overwrite any template, part, or pattern that exists in the parent theme by adding a file of the same name in your child theme."

Cocos 官方对 Asset Bundle 优先级另有约束："当同个资源被 不同优先级 的多个 Asset Bundle 引用时，资源会优先放在优先级高的 Asset Bundle 中，低优先级的 Asset Bundle 只会存储一条记录信息。"，且跨 bundle 共享时"必须在加载低优先级的 Asset Bundle 之前 先加载高优先级的 Asset Bundle。"本项目没有走 bundle 优先级，而是表级同名覆盖——因为覆盖单位是整张 JSON 数值表而不是单个资源，bundle 打包粒度做不到"同一张表按分组取不同版本"，后者只能靠加载计划自己排。

参考：kustomize [README](https://github.com/kubernetes-sigs/kustomize)、Android [Configure your build](https://developer.android.com/build/build-variants)、WordPress [Child Themes](https://developer.wordpress.org/themes/advanced-topics/child-themes/)、Cocos [Asset Bundle](https://docs.cocos.com/creator/2.4/manual/zh/asset-manager/bundle.html)。

代码上线的不是结论，是能被推翻的对照。观察指标回来后，B 包要么转正（转正也只是一次配置发布，架构不动），要么整包回落——`optional: true` 本来就是为这个写的。
