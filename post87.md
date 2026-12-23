---
title: 离线推关耗时校准：陨石参数落盘、Lindley 积压递推与固定种子采样
category: gameplay
date: 2026-12-23
project: 地球防卫队
---

地球防卫队的离线推关多算了一关。10-30 初始提交留下的估时公式是「普通波清场时间 × 1.3 + 3.5 秒」，12-01 `9c445ca1` 把它换成一次启动期模拟才对上账——测试钉出的现场是：同样的 60 秒离线窗口，旧公式排得下 3 关，实际只够 2 关。

## 一、问题现象：旧公式对陨石关失明

旧公式只看 `combat.time`（普通波清场时间），而后期的陨石关是另一回事：陨石从天而降，母体碎裂出子体，清不完就积压。测试 `tests/analytics-offline.cjs:339`（meteor timing distinguishes dense waves with nearly identical spawn spans）钉出两处失明：

- 1 只鸭的早期关和 4 只鸭的密集关，`combat.time` 相差不到 0.2 秒——普通敌人对两种阵容都秒清，旧公式因此对阵容完全不敏感；但陨石段密集关比早期关慢 8 秒以上。
- 密集关的实测最慢通关在 35.70 秒之外（断言注释 "offline duration must cover the slowest measured clear for this lineup"），旧公式在 60 秒窗口里却排得下 3 关。

更麻烦的约束是：离线投影发生在 boot 期，场景还没加载。`RumbleOffline.ts:11` 的注释写着 "Main-field geometry uses source-world units, so boot-time save projection needs no scene."——不能跑场景、不能起事件循环，一切几何和时机只能来自配置与存档。

## 二、解决方案：参数落盘、递推积压、种子采样

`9c445ca1` 一笔提交改三处，全在 `assets/Root/Script/RumbleOffline.ts`：

**参数落盘**。在线场景的陨石时机抽成 14 个参数（`MeteorTiming`，`:12`）写进 `offline-settings.json`：出生高度 62、弹幕射击占空比 shotUptime 0.8、瞄准空窗 aimTime 0.12、拥挤减速 crowdDrag 0.07……每枪每层陨石的击杀率在 `:76`：

```text
meteorRates[tier] += simultaneous / (hits*cooldown/timing.shotUptime + aimTime)
```

`hits*cooldown` 是一轮弹幕总时长，除以占空比 0.8 折成纯开火时间，再加 aimTime 是弹着到再瞄准的空档——击杀率从「面板 DPS」变成「对这层陨石的秒杀数」。

**递推积压**。`meteorClearTime`（`:84`）把陨石关当单服务台排队问题：每层的服务时长先算好，split 子树的工作量叠进父层（`:88` 注释 "The subtree work counts each generation once and services the parent first."），再按到达时刻逐个递推（`:92` 注释 "Gaps in arrivals can clear earlier work; overlapping groups build a backlog."）：

```text
clear = Math.max(clear, arrival.at) + seconds[arrival.tier]
```

到达间隔够宽，前面的活早清完了；重叠着来，就得排队积压。9 份布局各递推一条完成时间，取 2/3 分位数再除以重打加速系数 roundSpeed（`:97`；totals 里它存的就是 `cleared`，`:43`——打过这一关的按 `clearedWaveSpeed` 设置加速重打，没打过的恒为 1）——偏悲观的那个样本，不是均值。最后与旧公式取 max，外加 clearTimeBuffer（按 15% 折算、夹在 3–4.5 秒）：在线实机偶尔比模拟慢，余量别算进真实过渡时长。

**种子采样**。9 份布局不能碰 `Math.random()`——云和本地两路投影必须逐位一致（`tests/analytics-offline.cjs:306` 测试名 actual save projections with real models and tables remain pure candidate calculations）。做法是固定种子 1..9 各跑一份 LCG（`:111`）：`seed=(Math.imul(seed,1664525)+1013904223)>>>0`。乘法必须走 `Math.imul`：普通乘法落进 double 会失位，`>>>0` 截不出同种子序列。布局采样还复刻了主战场的屏外间距：弹道重叠时，后出生的陨石要等先落的让出弹道。诚实边界在 `meteorClearTime` 开头（`:85`）：任何一层击杀率不有限或非正（打不死），陨石时间整体退出参与（测试断言 timing cannot make an uncleared stage pass），退回旧公式取 max——模拟器不能把过不去的关卡算成过。

## 三、成熟参考方案

积压递推不是拍脑袋。排队论 1951 年就把这条递推写成了定理，维基百科 Lindley equation 词条的定义句是 "In probability theory, the Lindley equation, Lindley recursion or Lindley process is a discrete-time stochastic process A_n where n takes integer values and: A_{n+1} = max(0, A_n + B_n). Processes of this form can be used to describe the waiting time of customers in a queue or evolution of a queue length over time."，FIFO 队列的等待时间形式是 W_{n+1} = max(0, W_n + U_n)，其中 U_n = 服务时长 − 到达间隔。把「等到几时」换成「做完到几时」，正是本仓库的 `max(clear, arrival.at) + seconds`。

为什么不起一个真的事件循环来仿真？离散事件仿真的标准形态像 SimPy，库文档开头一句是 "SimPy is a discrete-event simulation library. The behavior of active components (like vehicles, customers or messages) is modeled with processes. All processes live in an environment. They interact with the environment and with each other via events."——进程挂起、事件唤醒，靠一个常驻泵。boot 投影没有这个泵，30 秒离线窗口要对几十关各算一遍，于是退一步用闭式递推直接求解到达序列，只保留「服务时长先算好、到达按序推进」这两条 SimPy 语义。

种子复现同样是老承诺。OpenJDK `java.util.Random` 的类注释写着 "If two instances of Random are created with the same seed, and the same sequence of method calls is made for each, they will generate and return identical sequences of numbers."，实现公式是 48 位线性同余 `(seed * 0x5DEECE66DL + 0xB) & ((1L << 48) - 1)`。本仓库 9 份样本的 `1664525 / 1013904223` 是同族常量（Numerical Recipes），JS 里再补上 `Math.imul`——MDN 对它的说明是 "Math.imul() allows for 32-bit integer multiplication with C-like semantics."。固定种子加固定算法，云和本地才算得出同一个数。

回头看旧公式的错处：它把陨石关当成普通关乘个系数；新公式把陨石关当成排队问题——参数从场景落盘，积压按序递推，布局用固定种子复现。多算的那一关，是这么错的，也是这么堵上的。

参考：Wikipedia [Lindley equation](https://en.wikipedia.org/wiki/Lindley_equation)、SimPy [Basic Concepts](https://simpy.readthedocs.io/en/latest/simpy_intro/basic_concepts.html)、OpenJDK [Random.java](https://github.com/openjdk/jdk/blob/master/src/java.base/share/classes/java/util/Random.java)、MDN [Math.imul](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/Math/imul)。
