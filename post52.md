---
title: UIListBatch 列表动态合批实现
category: 优化
date: 2026-12-22
project: 地球防卫队
---

《地球防卫队》12-17 引入 UIListBatch 列表动态合批（`25cddc2e`）：武器满库存 Draw Call 从 76 降到 17，挂载先扩到 48 个预制体又收窄回 17 个。

## 一、每帧排序那版为什么被删掉

12-16 的 `cc80d875` 先做的是 `UIBatchOrder.ts`：每帧递归收集列表节点、按类型重排绘制顺序，外加动态图集主动重置。12 个重点页第四轮均值从 62.25 降到 20.25，数字很漂亮，当时觉得引擎不做的事自己补上就行。

编辑期能定死的层级被搬到运行时，每帧排序最坏 O(n²)，动态图集回收又和引擎自己的分配节奏抢资源。第二天 `3d8314e4` 把它整个删掉，改用预制体分层和静态图集：`docs/ui-drawcall-static-20261216.md` 记录的 83 个场景第四轮均值从 15.31 变成 20.86，12 个重点页从 20.25 回到 43.83。拿 Draw Call 换掉每帧遍历，这笔账合算——高频数字改 CHAR 后，动态图集容量不足次数从 791 降到 0，省回的图集空间比回收逻辑管用。

静态分层对固定界面够用，对任务、商店、签到这类运行时实例化的列表不够。条目滚动、复用、动画都会打乱兄弟顺序，图文又交替出现：79 个页面里 1,744 个断批点，图文交替 671 次、占 38.5%。

## 二、UIListBatch 的提交顺序重排

`25cddc2e` 新增的 `assets/Root/Script/UIListBatch.ts` 只有 198 行。它挂在列表条目的共同父节点上，`first`/`last` 可选，用来限定连续的兄弟区间；启用时包装 Cocos 3.8.8 JS 批处理器 `batcher.walk`，只接管这个区间的直接子节点：

```typescript
batcher.walk = function visit(node, level) {
    const list = active && node.parent && lists.get(node.parent);
    if (!list || !list.drawChild(this, walk, node, level)) walk.call(this, node, level);
};
```

`drawChild` 每帧检查渲染器、材质、纹理和世界包围盒，只在变化时重排；重排把同纹理同材质的条目并进同一 run，但相交元素必须保持画家顺序，代码用 AABB 相交检测卡住这条底线（第 171-197 行）。范围里出现 Mask、Graphics、静态组、嵌套列表、阴影或斜体文字，整段退回引擎遍历。提交过程放在 `try/finally` 里恢复 `walk`，最后一个组件停用就解除包装，原生 JSB 走引擎默认路径。

实测跑在 EgoLite + Spector.js 的 393×852 隔离 Web 构建上。12 个重点页第三、四轮均值 45.75 → 37.42，接入的 6 页合计 320 → 220，签到第四轮 39 → 16。`5f6b0f15` 调 PageMain 底栏绘制顺序、`e93c975d` 把四个首页专用入口预制体并回主预制体并把三个组件合成一个后，第 35 关首页从 33 → 17 → 10 次。开关组件的 30 组像素对照里 29 组零差异，剩下那组差 8 个像素，发生在带特效的签到页。

扩到 48 个预制体、54 个组件后翻车了。35 个组件覆盖了容器全部直接子节点，设置页、分享弹窗、单件详情都在挂，13 个场景只省 1~2 次 Draw Call。`3113a15e` 收窄到 17 个预制体、18 个组件，81 个场景第四轮均值 17.25 → 19.09，重点页 34.50 → 35.58。多付这点 Draw Call 是为了不再让普通弹窗承担每帧收集。撤掉组件后 `PopupOption`、`PopupWechatShare`、`PopupSkinInfo` 的缓存命中耗时归零，签到的缓存命中反而从 80 µs 升到 122.7 µs，整帧耗时也没看出稳定下降。406 项测试通过，两项峰值看不出变化。

## 三、98K 与 FairyGUI 的接管边界

Cocos 论坛的 98K 动态分层合批实测（[原帖](https://forum.cocos.org/t/topic/144873)）也是这么做的。它拦截渲染开始事件，按类型重排容器下所有子节点，渲染结束再把树还原，另用 Culling 矩形做可见区剔除；500 个 item 的背包界面 Draw Call 从 1016 降到 8，5 帧拉满 60。区别在于它改真实节点树，我们只在批处理器里换提交顺序，代价是少了视口剔除。

FairyGUI 把 `fairyBatching` 做成容器属性。`UpdateBatchingFlags()` 认定 BatchingRoot，子结构变化时 `InvalidateBatchingState()` 沿父链打 `BatchingRequested` 标记，更新阶段用 `batchingDepth` 把子树收进同一批；剪裁、遮罩、自定义材质会破坏批次。`cocoscreator-list` 的 `List.ts` 走另一条路，`_calcViewPos()` 算视口、`_delRedundantItem()` 把屏外 item 收回 `NodePool`，并保护 `_scrollItem` 不被回收——项目里已有的 `RumbleViewportList` 就是这套，所以合批组件不必再做剔除。

我们没有视口剔除，也没解决动态图集耗尽后独立文字纹理的断批——重生 55 次、冒险地图 52 次，留在检查单里。`UIListBatch.ts` 依赖 Creator 3.8.8 的 JS 遍历入口，升级引擎要复测；`docs/ui-list-batch-scope-20261217.md` 里的 µs 抽样是浏览器主线程时间，推不出真机 FPS。

## 心得

删掉每帧排序那版之后，Draw Call 回升了二十多次，但帧率并没有输。17 个容器以外的条目全部走引擎遍历。

## 参考

- [【3.x合批亲测】使用这个优化方案，iPhone6也能飞起来，直接拉满60帧（Cocos 中文社区）](https://forum.cocos.org/t/topic/144873)
- [Performance and Draw Call Optimization — FairyGUI（DeepWiki）](https://deepwiki.com/fairygui/FairyGUI-unity/8.2-performance-and-draw-call-optimization)
- [gh-kL/cocoscreator-list（GitHub）](https://github.com/gh-kL/cocoscreator-list)：`ListDemo_3.x/assets/Script/List.ts` 的 `_onScrolling` / `_delRedundantItem` / `_scrollItem`
- [UI 渲染批次合并指南（Cocos Creator 文档）](https://docs.cocos.com/creator/2.4/manual/zh/advanced-topics/ui-auto-batch.html)
