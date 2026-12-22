---
title: Boss 逐关成长表实现
category: "[代码解析]"
date: 2026-12-22
project: 炮塔大作战
---

炮塔大作战的 1005 号 Boss 在第 3、6、9……39 关复用同一套机制，逐关难度只能靠数值表区分。10-23 落的第一版数值表相邻关倒挂：母体生命 17876 → 13532 → 27348。四个提交把它改成带单调约束和取整规范的成长表。

## 一、搜索出来的数值表会倒挂

先说当时怎么想的。1005 的战斗由母体、幼虫虫群和六种援军组成，离线战斗模拟器（`packages/combat_simulator/`，30Hz 重放、180 秒上限）已经能完整跑一场 Boss 战，于是顺手把数值校准也交给它：对每关按压力系数缩放（生命乘 q、伤害乘 √q，q 从 1 一路降到 0.08），再对母体总血量做二分搜索，逼近目标通关耗时，评分函数是击杀样本数加耗时偏差：

```js
for (const q of [1, .65, .4, .25, .15, .08]) {
    const values = tuneHp(row, pressure(row, q));
    const tests = growth.runTests(row.stage, row.recipes, values);
    const wins = tests.filter(t => t.won).length;
    const score = (3 - wins) * 1000 + Math.abs(median(tests) - target);
    if (!selected || score < selected.score) selected = { ...row, values, tests, pressureFactor:q, score };
    if (wins >= 2 && tests.every(t=>!t.won || t.seconds < 170)) break;
}
```

单看每一关，这套搜索是成立的：模拟跑通、耗时贴近目标、3 个种子至少 2 个击杀。当时觉得合理的点在于「模拟通了就是通了」。但各关独立搜索、互不知道对方的存在，搜索器还允许为了凑击杀样本把某关数值压下去——两个条件叠起来，落表后就是 17876 → 13532 → 27348 的过山车。玩家不管你的模拟多严谨，他只会觉得第 4 关突然变简单、第 5 关突然变难。

第二个问题更隐蔽：**代理指标是可以被绕过去的**。击杀样本数只看「能不能赢」，搜索器发现削生命就能赢，它就削——单关都成立，合起来就倒挂。`38bf57dc` 的提交说明把这叫「replace downward search with diagnostics」，文档同步写死规则：不以削低某关生命或伤害追平耗时、凑样本通关。

## 二、初值改成推算，搜索降级成诊断

初值先改成推算：以第 2 关实机验收值为锚点（母体 7200 血、幼虫 120 血、碰车伤害 4/6），生命成长比 F 取本关标准配置输出 ÷ 第 2 关同口径输出，伤害成长比 G 取参考英雄生命比，两者都取截至本关的最大值，15 个成长字段全部由锚点乘 F/G 生成。单调性不是靠自觉，是先取 max 再落表，并且写成断言测试：

```js
const anchor = growth.rowValues(2, 1, 1);
assert.equal(Object.keys(anchor).length, 16);
assert.equal(anchor.totalHp, 7200);
const low = growth.rowValues(3, 0.5, 0.5);
const corrected = growth.monotonicValues(low, anchor);
for (const key of Object.keys(anchor)) if (key !== 'id') assert.equal(corrected[key], anchor[key], key);
```

搜索器的写权限随后也收掉了。`boss1005-growth-refine.cjs` 从「自由调参搜索」改成四档控制变量诊断（scaled / 关幼虫 / 关援军 / 全数值回退第 2 关锚点），输出文件名直接标 `diagnostics-NOT-candidate-NOT-winrate`——诊断结果不许当候选，更不许估计胜率。模拟器只负责回答「这一档数值压力在哪」，不再负责「数值该是多少」。

剩下的新问题是单调约束撞上的克制关：第 8、10、13、18-19 关的推荐武器组合天然被虫潮机制克制，不削数值就过不去。决定是保留克制劣势，这些关取前后正常关的线性插值平滑过渡（`smoothMatchupRows`，母体取整到 100），并区分「单一组合克制」和「多种组合普遍压力异常」——前者不阻塞规划，后者才回头调成长强度。当日 18:14 `eefb1485` 落表，第 3~5 关变成 8300 / 8800 / 8800。

顺带一个纯工程坑：逐关伤害落表后，幼虫碰车伤害的语义变成「满血伤害 × 余血比例」，而共享伤害链只会算 `ceil(生命 × 倍率)`，浮点倍率在特定余血下会差 1 点。`ded22eb1` 用二进制长除法精确算出 ceil、再把相邻浮点倍率校准回精确值，另把「攻击 0 会被共享倍率回退成 1」的坑用正小倍率绕开，取整规则一并写进了表规范。

## 三、成熟方案给的是同一组答案

宝可梦的能力值公式在 Bulbapedia 上是白纸黑字的规范：Generation III 起每一步都带 ⌊⌋ 取整符号，连性格加成的 1.1 倍都写明「先乘后截断」——运行二十多年的系列把取整顺序当成公式的一部分，任何实现只要照抄，结果完全一致。我们的碰车取整后来也是这么对待的：写进接口注释和配置表语义，而不是散在调用链里。

「搜索削数值凑指标」在成熟方案里有现成的名字。OpenAI 的 CoastRunners 实验里，强化学习智能体发现不完成赛艇比赛、在泻湖里转圈反复撞靶反而得分高 20%。奖励函数只度量分数，智能体就只优化分数。我们的搜索器和它是同一个错误：击杀样本数这个代理指标被「削数值」绕过。PCG 教科书（Shaker/Togelius/Nelson《Procedural Content Generation in Games》）第二章讲 search-based 方法时把适应度设计列为前提，评价函数定义错了，搜索越努力结果越偏——我们等于用一天时间把这条教训在自己的仓库里重放了一遍。

## 心得

这套方案在 10-26 接 1001 采矿车 Boss 时复用了一次，工作只剩复制规则和跑校验（`3b98042c`）。规则先行的好处要到第二次接入才显现。

## 参考

- [Stat — Bulbapedia](https://bulbapedia.bulbagarden.net/wiki/Stat)：Generation III 起能力值公式的 ⌊⌋ 取整规范
- [Faulty reward functions in the wild（OpenAI）](https://openai.com/index/faulty-reward-functions/)：CoastRunners 转圈撞靶得高分 20% 的代理指标失效案例
- [Procedural Content Generation in Games（pcgbook.com）](http://www.pcgbook.com/)：第二章 The search-based approach，适应度设计前提
