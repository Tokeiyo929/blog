---
title: 战斗模拟器的确定性改造
category: gameplay
date: 2026-12-22
project: 炮塔大作战
---

炮塔大作战 7-21 的 `5ec5db55` 把整场战斗搬进终端模拟器，三天后 `cb8b3836` 补上战斗专用随机源和帧级日志，同 seed 才真正跑出同一局。此后调关卡节奏不再靠真人试玩：批量 seed 采样，看通关率和 P50/P90。

## 一、一局一个样，问题没法归因

模拟器出现之前，关卡节奏靠真机试玩来调。慢不算大事，跑一章十几分钟，验证一处改动至少再跑一遍；真正麻烦的是同样操作打两局，结果不一样。查了根因，随机数是共享的——`RandomUtil` 是静态单例，战斗规则和 UI、表现层消费同一条随机流，表现层每抛一个随机数，战斗的骰子就跟着偏一次。一局战斗从第一帧起就不可复现，玩家反馈"第 3 小关太拖"，你自己再打一遍可能根本遇不到。

7-21 的 `5ec5db55` 是全仓最大的单提交（171 文件，+25613/-20360），重构怪物行为与地形系统的同时，新建了 `packages/combat_simulator`。模拟器不做自己的战斗——它直接 import 游戏里那个 `CombatWorld`，吃同一份 `StaticData` JSON，在终端里把整章从头打到尾。首版 19 个文件，到今天长成 187 个。

## 二、同一场战斗，先让它可复现

终端跑通了，新问题跟着来：模拟器的结果和真机对不上。`cb8b3836`（30 文件，+986/-711）就是为此而来，提交信息写着"战斗倍速同步成一种结果，统一随机数，添加日志系统"。

随机数是第一刀。新建 `CombatRandom`，战斗规则专用，由 `CombatWorld` 按 `config.randomSeed` 重置：

```ts
export default class CombatRandom {
    private static stream: RandomUtil = new RandomUtil();
    public static reset(seed?: number): void {
        CombatRandom.stream.reset(seed);
    }
    public static random(): number {
        return CombatRandom.stream.random();
    }
}
```

暴击、弹道散布这类影响战斗结果的随机全部换成走这条专用流；表现和 UI 继续用原来的 `MathUtil`/`RandomUtil`，两条流互不干扰。顺带把旧 `RandomUtil` 的静态种子改成实例字段——全局只有一个种子的写法正是污染源头。规范同步写进 CLAUDE.md：战斗随机禁用 `Math.random()`，支持 URL 带 `CombatSeed` 参数复现现场。

另一个改动是日志。`CombatBattleLogger` 挂在 Bridge 层，每帧记录请求的 dt、实际执行的 dt、暂停状态和全部输入——倍速、暂停这些会改变战斗路径的因素，全部落在日志里可查。真机一局和模拟器同 seed 一局，逐帧对比就能验证"一种结果"是不是成立。

## 三、批量 seed 就是采样实验

确定性立住之后，模拟器的用法变成了固定流程，写进了 skill：先单 seed 看完整过程，再批量 10 个 seed 看统计——通关率、P50/P90 体验时长、失败与超时分布。`CombatSimulationService` 里的 `percentile()` 算这些分位数；`CombatDiagnosisAnalyzer` 按固定标准归类问题：小关前过渡超 20 秒算空窗过长，战斗时间长但承伤峰值低算低压拖时，单点承伤显著冒尖算压力突刺，单个 Boss 承伤占比长期超六成算压力集中。肉鸽选卡对节奏的影响也有专门的 `RogueSelectionSimulator`。要看真实玩家数值，`LocalStorageCdpClient` 走 CDP 从 Creator 预览的 localStorage 读真实档案进来，不用默认档案凑数。

这套流程的数学骨架不是新东西。Wikipedia 对蒙特卡洛方法的定义：基于"repeated random sampling for obtaining numerical results"，核心思想是"用随机性解决本质确定性的问题"——每个 seed 是一次采样，通关率和分位数就是样本统计量，seed 够多，统计量就趋近真实值。模拟器一次跑十个 seed 出一份 P90，对应试玩时代十个下午的手工采样。

帧级日志对应的也是老办法。Record and replay debugging 在调试器词条里又叫"software flight recording"：把执行过程捕获存盘，事后回放，专治"intermittent, non-deterministic, and other hard-to-reproduce defects"。`CombatBattleLogger` 记录的 dt 与输入序列就是这份飞行记录——线上出现"这一局不对劲"，拿 URL 里的 CombatSeed 重放同一局，逐步对日志。

## 心得

顺序只能是先修可复现，再谈统计——同 seed 同结果之前，批量采样和分位数都没有意义。`cb8b3836` 修的是地基：把"每次骰子结果一样"从运气变成配置项。

## 参考

- [Wikipedia — Monte Carlo method](https://en.wikipedia.org/wiki/Monte_Carlo_method)
- [Wikipedia — Debugger (Record and replay debugging)](https://en.wikipedia.org/wiki/Reverse_debugging)
