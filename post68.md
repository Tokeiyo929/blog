---
title: 重绘规划层的状态分组实现
category: "[代码解析]"
date: 2026-12-22
project: 地球防卫队
---

地球防卫队换肤的第二步是重绘规划层：导出包里有 14 个状态截图，规划层把它们分成 8 组设计、28 条资产规格，然后才允许花钱调生成接口。下文是状态分组的落地过程，ON 和 OFF 为什么不该生成两次，以及"先烧钱后补分组"怎么被写进检查器。

## 一、14 张截图不等于 14 个设计

导出包（见上一篇）给的是 `(screenId, stateId)` 粒度的截图。拿着它直接开工的后果可以预演：设置界面 ON 状态和 OFF 状态各生成一次整屏图，同一个面板、同一只鸭子被重新掷两次骰子，两个状态长得不一样；三个模式的失败结算各画一张，金币图标在每个界面私下重画。按截图数计费的接口会把这种浪费精确放大。

规划层 `cocos-ui-redraw` 在 SKILL.md 开头就把边界钉死：它是现有 `cocos-ui-reskin` 的上游设计协调者，不是另一个生产美术阶段——"Never edit, replace, rename or copy its skill files"，新的上游图全部只是候选，验收权留在 reskin。它不许建第二套审批注册表，不许分配新 UUID，style 审批也不等于资产验收。分组、声明共享、打包交接，就这三件，其余都越界。

## 二、先分组，再花钱

`references/state-grouping.md` 要求把三个身份分开：导出的 `(screenId, stateId)`、一组设计的一个代表构图、构图内的组件/数据变体。设置界面的 ON/OFF 是一个构图加四个共享开关组件；签到已领是七天构图加一个已领覆盖层；胜利 x2/x4 是一个构图加独立倍数文本。同屏多个组要写 `splitReason`，排除状态要写原因——"不排除变体来躲运行时检查"。

分组写成 `design-groups.json` 后跑 `design_groups.py`，80 行只读检查器。两条规则最关键：

```python
require(variant.get("wholeScreenGeneration") is False,
        f"{gid}: component/data variant must not trigger whole-screen generation")
...
require(covered == captured, "Grouping omits captured states")
```

第一条把"开关切换触发整屏生成"直接判非法；第二条要求 14 个 captured 状态每个恰好被消费一次。返回报告里 `wholeScreenBaseCalls` 等于组数，预算从分组推导而非截图数推导。

必须承认操作顺序：实际批次 `20261104-reference-ui-redraw-02` 是先花了 15 次调用（含 1 次纠正，算上上一任务的图标图集调用任务全程 16 次）才回头补的分组。`reviewBasis` 字段原文写着 "Corrective grouping of this existing draft, not a claim it preceded historical calls"——14 状态收拢成 8 组是纠偏，不冒充先见。纠偏本身也有预算约束，`correction-budget.json` 记录了那一次纠正调用的原因："Collected attendance made all remaining days gold and drifted composition"（签到领取第一天后，剩余格子全变金色，构图漂移了），`correctiveLimit: 1`，任务全程纠正封顶一次。

分组规则很快被真实错误反向加固。第一版 design-workflow 只有一行"White fallback pixels are capture background, not a panel color"。生成图把纯色底当 UI 画进去后，`0c04c745`（"去纯色背景"）把它扩成整节规范：任意颜色的展示底都算透明区域，"an alpha channel alone does not prove transparency"，禁止全局抠色伤到同色文字。第二天 `da0fb4f2` 又把"每次只许开新批次"改成"可复用未完成批次增量工作"。规划层跟着导出包政策一起，承认产物是迭代的。

## 三、一个键一个声明

共享资源计划的核心是 `(themeId, assetId, variant, version)` 只声明一次，每个界面映射到这个键，而不是各自私养一枚金币。实际批次 28 条资产全部声明为 `reskin-generate`——规格而非成品，`spec` 里连生产前置都写死："Measure chosen reference target and actual renderer before asset work"、动态文字不得烘进图。共享计划 `shared-plan.md` 落到实例：设置符号一次生成 8 个候选（4 类功能 × 开/关），切图后两个状态复用同一源文件；签到七个槽位必须全保留，不许删第七日长槽。

动作分三类：`reuse-accepted` 引用既有验收记录，`legacyRecord` 必须带 RFC6901 指针加记录哈希，验收是引用不是新授——"Never rewrite status aliases or the registry to make a checker pass"；`offer-candidate` 必须带 provider 的 requestId 作 provenance，仍是未验收候选；`reskin-generate` 是生产规格，不许把缺图伪装成成品。共享项缺失先成为 COMMON 任务，排在屏幕专属工作之前。

这个"声明一次、处处引用"在浏览器世界有同构物：W3C Design Tokens 格式的 alias 机制，`$value: "{color.palette.black}"` 让同一值有多个名字，规范要求工具尽量保留引用而不提前解析、循环引用必须报错。tokens 管的是值，我们管的是位图文件，所以每个引用都得带 sha256，指针本身不能当证据。

## 四、交接包：设计说明不是验收结论

`handoff-contract.md` 定义上游设计包 v1：所有文件引用是 `{root, path, sha256}` 哈希引用，design/project 两个根，拒绝绝对路径、目录穿越和逃逸符号链接；formal 交接不许引用 temp 目录，15134 字节的 mapping 连用户明确要求删除的节点都带精确 locator——`"reason": "Explicit user removal; do not restore in implementation"`。`handoff_tool.py` 提供 task/check 两个命令，task 生成的 `reskin-task.md` 拒绝覆盖，check 校验任务文件与 manifest 一致。

关键边界在状态字段：`readyForReskin` 表示"设计说明完整"，不表示资产验收、导入完成或运行时验证通过。实际 manifest 停在 `draft`，limitations 如实列着七个 isolated-fallback 状态无正常流程覆盖、逐节点测量未验证。交接是"普通任务输入"，不是隐藏的规则覆盖。reskin 的现有验收流程仍是执行权威，manifest 里的布尔值 grant 不了任何未授权调用。

这层纪律在设计工具里有成熟对应：Figma 的 variants 机制把 ON/OFF、尺寸做成组件的属性组合而不是复制多份画框，官方文档明确"You don't need to have a component for every possible combination"，且建议布尔/文本属性承接简单差异、variants 承接结构性差异，和我们的 `kind`（control-state/data-only）加 `strategy`（shared-component/dynamic-data）分层是同一条原则。把这套纪律做成可执行检查器没有现成先例：预算从组数推导、状态全覆盖硬校验、纠正调用封顶，都是"按次扣费"这一约束下的取舍。
