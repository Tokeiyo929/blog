---
title: Sys 层解耦的规范实现
category: gameplay
date: 2026-12-22
project: 炮塔大作战
---

Sys 解耦规范生在兄弟项目 ClawHero：4-27 `4c64725b` 一次清掉 4 个 Sys 文件里的 30 处 FrameHelper 调用，119 行规范同提交进仓；5-27 随「还原了Root」移植进炮塔大作战，如今 Core/Sys 16 个文件 grep 不到一处 UI 引用。

## 一、业务逻辑长在弹窗里

ClawHero 整理前的商店购买长这样：`ShopFrame.ts` 175 行，视频购买次数检查、`DataHelper` 改数据、`addTaskProgress(TaskType.BuyItem)` 推任务进度、`FrameHelper.showFrame(TipsFrame, "今日获得次数已用完，请明日再来！")` 弹提示，全在一个类里。改个提示文案都可能碰坏扣款判断——规则和弹窗纠缠在一起。

4-21 的 `68e12706`（1356 文件，+62655/-77401）建了 `Root/Script/Sys` 目录，`ShopFrame` 改成调 `SystemHelper.GetSystem(SysShop).CoinBuy(+data)`。目录建了，契约还没建立：`SysShop.ts` 自己还 import 着 FrameHelper，14 处调用——`showFrame(PopFrame, "钻石不足")`、`showFrame(PopFrame, "金币不足")`、`getFrameShowing(ShopFrame)` 直接刷 UI。SysWeapon 9 处，SysRole 6 处，SysBag 1 处。这一步只完成了「把代码挪个地方」，弹窗文案还在业务层手里。

## 二、一次清理和一份 119 行的规范

六天后的 `4c64725b`（4-27，27 文件，+3843/-2976）把四个文件里的 FrameHelper 全部清出去：SysRole ±240 行、SysShop ±159、SysWeapon ±56、SysBag ±22。同一个提交里落了 `sys-decouple/SKILL.md`，119 行。规范记录的是刚做完的事：

```ts
- FrameHelper.showFrame(PopFrame, "钻石不足");
+ return { ok: false, code: "NotEnoughDiamond" };

- const frame = FrameHelper.getFrameShowing(ShopFrame) as ShopFrame;
+ EventHelper.emit(CoreEvent.ShopChanged, { reason: "Buy", id });
+ return { ok: true, data: { id } };
```

契约只有两样。同步返回 `SysResult`：`ok`、`code`、`data`，code 是每个 Sys 自定义的枚举字符串——`SysWeaponResultCode` 列了 `MaxLevel`、`NotEnoughDebris`、`SwapRequired`，UI 拿 code 映射 PopFrame 文案，业务层不给字符串。异步发领域事件：粗粒度的 `XxxChanged`，payload 带 `reason` 区分场景，事件名集中注册在 `CoreEvent.ts`。UI 订阅必须成对解绑，持久化只准放 Model 层。

4-29 的 `4a806706` 把规范复制进 `.claude/skills`，同提交还写了 weapon-impl-guide 和 CLAUDE.md。5-29 的 `860c57b1` 做解锁提示时把 `cc.sys.localStorage` 加进禁止清单——这规范后来还改过几次，每次都在收紧。

## 三、规范跟着提交换了项目

炮塔大作战 5-27 建仓，吴戈飞当天两笔提交：`c22e7162` 带入通用框架和这两个 skill（spec 先到），`cfdffec7`「还原了Root」2338 文件把整个 Root 搬进来，Sys 层随之落地。7-08 JJ 的 `a9d63289` 目录整理（1082 文件）把它挪到 `Core/Sys`——和 ClawHero 六天前 `6212a1b`「代码移动回子包」的落点一致，两边到现在保持着同一套布局。

现在的质量门槛是一条 grep：Sys 目录里搜 `FrameHelper` 是 0，搜 `cc.sys.localStorage` 也是 0，两个项目都过了。skill 的 Review Checklist 逐条对着写：文件顶部没有 Frames 的 import、可失败操作都有 SysResult、事件名不散落字符串。Martin Fowler 对 Domain Event 的定义是「Captures the memory of something interesting which affects the domain」——`ShopChanged`、`WeaponChanged` 记的就是这类「域内出了事」，谁关心谁订阅，Sys 不负责通知具体某个界面。失败值方面，Rob Pike 在 Go 博客里讲得更直接：「Errors are values」，值就可以编程——`SysResult` 让失败能被传递、被映射到文案，而不是一次弹窗调用。

## 心得

顺序是关键：先建目录（4-21），发现 Sys 里还有 30 处弹窗调用，再一次性清干净并当场写下规范（4-27）。规范描述的是刚发生的改动，每一条都能对着 diff 验证。移植时也依赖这个性质——skill 先半天到，代码第二天落地，接手的人打开仓库就知道 Sys 里不准出现弹窗，因为上次清理就是这么干的。

## 参考

- [Martin Fowler — Domain Event](https://martinfowler.com/eaaDev/DomainEvent.html)
- [Rob Pike — Errors are values (The Go Blog)](https://go.dev/blog/errors-are-values)
