---
title: Cocos 组件菜单规范
category: gameplay
date: 2026-12-22
project: 炮塔大作战
---

炮塔大作战 9-28 用 `0ea39485` 整理 86 个组件的 `@menu`，顶层分类从 10 个收敛到 4 个，规范 `cocos-component-authoring` 同提交进仓。判断标准一条：另一个成员能否从 Add Component 菜单合理地找到它。

## 一、菜单长成了垃圾抽屉

整理前 `git grep @menu` 的顶层分类有 10 个：`自定义控件` 40 个、`Game` 24 个、`Animation` 4 个，还有 `界面`、`车库`、`界面切换动画`、`多语言`、`i18n`、`Root/Game`、`framework`、`【Game】`、`【战斗】`。没人定错，是每次加组件的人按当下直觉挑了个能装下的名字——做 UI 的塞进"自定义控件"，做界面的叫"界面"，多语言先后用了中文和英文两套。半年下来，加一个按钮要在四五个语义重叠的目录里猜。

比分类更难受的是路径写法。`Game/Render/BossEntityView模块化Boss表现` 类名和中文粘在一起，`MiningTruckThrowerWeaponView 矿车投石器武器` 又是对的；Boss 专属表现和通用表现全堆在 `Game/Render` 根下，找个部件要在一长串平铺项里翻。`Root/Game`、`framework`、`【Game】` 把项目结构和装饰符号编进菜单——路径一旦带上书名号，就别想挪到别的 Cocos 项目复用。

## 二、一条判断标准加一张迁移表

`0ea39485` 没去逐个争论"这算 UI 还是 Game"，而是先立判断标准：另一个成员看到组件名，能否从 Add Component 菜单找到并正确使用它？答案不明确就不加 `@menu`。抽象基类、代码自动挂载类、只服务单个 prefab 的内部零件因此退场——这些类本不该暴露，路径只是次要问题。

留下来的按固定五类收敛：`Game`/`UI`/`Core`/`Tool`/`ThirdParty`，路径 `Area/Category/ClassName 中文说明`，类名开头、空格隔开说明。一次 diff 把三种旧写法拉齐：

```ts
-@menu("【Game】/AutoMove背景滚动")
+@menu("Game/Render/AutoMove 背景滚动")
-@menu("自定义控件/ButtonCommon 通用按钮")
+@menu("UI/Component/ButtonCommon 通用按钮")
-@menu("Root/Game/SegmentedCurveTerrainRenderer")
+@menu("Game/Render/SegmentedCurveTerrainRenderer 分段曲线地形渲染")
```

迁移表是关键产出：`自定义控件/* → UI/Component/*`、`【战斗】/* → Game/UI/*`、`framework/* → Core/Component/*`、`Bosses/<BossKey>/Render → Game/Render/Boss/<BossKey>/*`，连"补空格"都写成规则。整理后顶层只剩 `UI` 50、`Game` 32、`Tool` 2、`Core` 1。skill 和 86 个文件的菜单改动是同一个提交，改动与规范同步入库。

## 三、引擎把菜单当什么

Cocos 官方对 `@menu` 的定义只有一句：把当前组件加入 Add Component 菜单，路径像 `Rendering/CameraCtrl` 这样一个路径名。官方只给入口，分类由项目自定，这也解释了为什么每个项目长出的菜单都不一样。

Unity 的 `AddComponentMenu` 同构：官方文档写明它用来把脚本放进 Component 菜单、改善添加脚本的工作流，另有 `componentOrder` 控制排列顺序。两个引擎都把菜单定位成查找入口，不映射代码结构。按"别人能不能找到"来取舍分类，和官方的方向一致。

## 心得

菜单整理最忌讳逐条辩论归类。先把"该不该出现"的判断标准立住，再把历史命名收敛成一张可查的迁移表，86 个文件的一次性整理才不会变成没人敢接的口水仗。规范随代码入库，下一次改组件的人不必重新发明分类。

## 参考

- Cocos Creator 官方 API：`@menu` 装饰器（把组件加入 Add Component 菜单的路径参数）
- Unity 官方文档：`AddComponentMenu`（Component 菜单组织、`componentOrder` 排序）
