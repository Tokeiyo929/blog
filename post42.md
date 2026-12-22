---
title: 手动 aim 模式的操作手感
category: gameplay
date: 2026-12-22
project: 炮塔大作战
---

炮塔大作战 9-17 上线手动 aim，到 10-15 五次提交都在修同一类问题：手动和 AI 托管的边界。方向不变会误判、拖动点击分不开、切换楼层会失控、托管旋转会瞬移。

## 一、手动状态和输入意图，都不能靠推断

第一版判断「玩家是否在手动操作」靠推断：方向没变就当不在操作。9-22 就撞上 bug——手指按住不动（方向自然不变），系统判定没人操作，自动跳回 AI 托管。修复（`2782b435`）是加显式标志 `manualAimTouchActive`：触摸期间一律不算托管，托管判定不再从「最近有没有转向」反推。等推断反应过来，手指早就松了。

cabin 内外是两种输入语义：cabin 内拖动是转武器、单击是切换楼层；cabin 外是方向控制。麻烦在按下那一刻意图未知——鼠标或手指落点是一样的，得等动作展开才能分清。`73553667` 的做法是意图延迟判定：

```ts
const MANUAL_FLOOR_DRAG_THRESHOLD = 10;
// 按下只记 pendingFloorDragId 和起点，不决定语义
if (this.pendingFloorDragId && !this.activeFloorDragId) {
    const dx = screenPosition.x - this.floorDragStartScreenPosition.x;
    const dy = screenPosition.y - this.floorDragStartScreenPosition.y;
    if (dx * dx + dy * dy < MANUAL_FLOOR_DRAG_THRESHOLD * MANUAL_FLOOR_DRAG_THRESHOLD) return;
    // 位移超过 10px 才升级成拖拽，此前松手都算点击切换
}
```

位移平方小于 100 保持 pending，超过阈值升级成 drag，松手未超阈值按点击切换楼层处理。触摸生命周期同时补齐成 `start / move / end / cancel` 四相并按 touchId 配对，cancel 不再被当成 end。

## 二、事件丢了会失控，平滑要落在逻辑层

10-09 下午的第二个提交（`ab8d17e6`）修的是失控：切换楼层后引擎偶尔丢掉触摸 end，摇杆以为手指还在，炮口永远在转。兜底绕开引擎事件，直接在原生 canvas 上监听 pointer 事件，按下时 `setPointerCapture` 把后续事件强制派发给 canvas，收到 `pointercancel` 或组件销毁时强制下发 `cancel`，不让任何一次触摸悬在半空。

托管侧的问题是旋转瞬移：AI 接管时炮口一帧对准目标，看着像抽搐。`2129f79a` 在渲染层加了限速——每秒最多转 360°，走最短路径：

```ts
private moveAngleTowards(current: number, target: number, maxDelta: number): number {
    const delta = ((target - current + 540) % 360) - 180;
    return MathUtil.abs(delta) <= maxDelta ? target : current + (delta < 0 ? -maxDelta : maxDelta);
}
```

两天后 `e64576a5` 又补了「真实旋转」：渲染层平滑了，逻辑层的子弹方向还在瞬移，画面和弹道对不上。平滑挪进逻辑层（`advanceAimAngle` 每帧推进），炮口骨骼动画和子弹实际方向读同一个角度值。渲染和逻辑各转各的，玩家看到的就是假的。

## 三、Pointer Capture 和 MoveTowardsAngle 的标准做法

指针捕获是浏览器标准能力。MDN 对 `setPointerCapture()` 的定义是「 designate a specific element as the capture target of future pointer events」，捕获后指针移出元素边界事件也继续派发，直到 `releasePointerCapture()` 或 pointerup。我们兜底监听 canvas 用的就是这条标准路径，`pointercancel` 是规范自带的取消通道，不需要自己发明「事件丢了怎么办」。

角度限速插值在引擎里是现成函数。Unity 的 `Mathf.MoveTowardsAngle` 和 `Mathf.MoveTowards` 的区别只有一句：保证数值在 360° 环绕处插值正确。实现就是把差值归一化到 -180°~180° 再按 maxDelta 推进，我们 `moveAngleTowards` 里的 `+540 % 360 - 180` 干的就是这件事，别让炮口为了转 5° 绕行 355°。

## 心得

手感问题大多是状态机问题：手动/托管边界要显式标志，输入意图要延迟到动作展开才判定，触摸必须有配对和 cancel 通道，平滑要落在逻辑层让画面和弹道读同一个值。这四条没有一条是渲染技巧——操作手感崩坏的时候，坏掉的是状态，不是表现。

## 参考

- [setPointerCapture() - MDN](https://developer.mozilla.org/en-US/docs/Web/API/Element/setPointerCapture)：指针捕获与事件重定向的标准定义
- [Pointer events - MDN](https://developer.mozilla.org/en-US/docs/Web/API/Pointer_events)：pointercancel 触发时机
- [MoveTowardsAngle - Unity 文档](https://docs.unity3d.com/ScriptReference/Mathf.MoveTowardsAngle.html)：360° 环绕的最短路径角度插值
