---
title: Unity 迁 Cocos 的验收台账实现
category: sdk
date: 2026-12-23
project: 地球防卫队
---

地球防卫队从恢复出的 Unity 工程迁到 Cocos Creator，18 个文件 1908 行的迁移 skill 在 11-03 `67cd7681` 进仓。核心不是转换代码，而是 8 个方向的验收台账——完成度逐项拿证据换，mock 不算数。

## 一、两次「完成了」：能编译和能玩之间的假完成

迁移工具的产出天然带假象，提交标题自己就是证据。11-03 `67cd7681`「完成了探险系统的迁移，抽奖还未测试」，10 天后 `88ae15ec`「完成了分包」——这次没留余地，结果把已验收的 UI 覆盖掉了。声明层面全对，错的只有真实运行那一层，编译器一个都抓不住。

skill 进仓时带了一份经验复盘（`lessons-learned.md`），里面的现场清单说明这类错误长什么样：**树偶尔消失但血条仍在**——inactive 渲染器换 Mesh 后保留已释放的 submesh，组件字段全对也没用；**材质名含 `ADD` 但混合状态不对**——至少两个材质的名字不等于有效混合状态；**「100 次产生粒子仍不足以证明修好」**——粒子可能被挡、离屏、太暗、时序不对。最扎心的一行是「mock 用例通过，真实点击失败」：mock 没模拟引擎补空参数、生命周期、渲染模型池和输入调度。

## 二、8 个方向逐项换证据

台账由 `init-ledger` 建立，条目初始状态全部是 unverified（`migration_toolkit.py:573`）。每个验收项要填方向、关键性、前置条件、步骤、预期、实际；证据附 SHA-256 和 revision。8 个方向是工程、核心、成长、界面、规则、表现、持久化、交付；规范开头先把 95% 的路堵死——「不是原始源码恢复率、自动翻译率、资源数或测试通过率」。

证据方法有最低档，写死在 `check-ledger` 里（`migration_toolkit.py:632`）：

```python
required = {'engineering': 'build', 'core': 'natural-ui', 'growth': 'natural-ui', 'ui': 'main-runtime',
            'presentation': 'comparison', 'persistence': 'restart'}
if item.get('category') in required and required[item['category']] not in methods:
    problems.append(identity + ': missing ' + required[item['category']] + ' evidence')
if item.get('critical') and origins & {'synthetic', 'forced', 'mock'}:
    problems.append(identity + ': auxiliary fixture/mock cannot establish critical acceptance')
```

关键项的 synthetic、forced、mock 来源直接进 problems，core 还要额外一条自然可达——规范里的原话是「复制合法存档可以验证后期局部行为，但不能代替新存档自然可达性」。结论怎么写也有上限（`migration_toolkit.py:645`）：

```python
'conclusion': 'ready-for-human-review' if not problems and not gaps else 'not-demonstrated',
'scope': 'Validates declarations, required evidence metadata, paths and hashes only. Cannot prove truthful execution or automatically award 95%.'}
```

结论封顶 `ready-for-human-review`，工具自己声明只验声明、不验真相。台账的另一半价值在证据绑定 revision：11-13 `be14e70c` 恢复 `88ae15ec` 覆盖的 UI 时，40 行核查文档按基线 `490e1ef1` 逐节点列恢复清单——PageMain 41 个节点、IngameHudPanel 55 个节点——并新增 `migrated-ui-recovery.cjs` 验 513 条动态图标路由，写明「没有整体回滚同事提交」。目标工程每动一次，哪些旧证据失效要重测，台账说了算。

## 三、转译器的同行们怎么认账

c2rust 把 C 整体转成 Rust，README 对产出写得很直白：「The output of `c2rust transpile` is unsafe and unidiomatic; it is merely the first step in a longer migration process.」——转译是起点不是完成，后面还挂着一整个迁移流程。台账把这句自白变成了字段：转换结果只是素材，每项证据要单独绑定身份。

Playwright 站在同一边，它的自动等待写明「Playwright waits for elements to be actionable before performing actions」——先等真实界面可交互再断言，而不是让人工超时凑绿。`natural-ui` 和 `main-runtime` 两档证据就是这条约束的项目化重写：mock 时间轴上的绿，不算真实界面上的绿。

## 心得

95% 最危险的是数字本身。规范判定一节写死「不能机械称“只剩5%”」，工具结论封顶 `ready-for-human-review`——它知道自己不输出自动百分比。这套台账最值钱的产出不是达标结论，而是未验项的登记：枪口粒子的 40% 表现尺寸是显示调校不是原版参数，这类数字全留在复盘表里，给下一个迁移当输入。

## 参考

- [c2rust — GitHub](https://github.com/immunant/c2rust)
- [Playwright](https://playwright.dev/)
