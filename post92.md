---
title: 陨石 Boss 火焰循环：光流烘焙 32 帧、await 死锁解除与失败降级
category: 优化
date: 2026-12-23
project: 地球防卫队
---

地球防卫队陨石 Boss 战里那圈火焰，美术交付的其实只有 8 张静态图。11 月它第一次动起来，靠的是序列帧慢放；12 月 `41e17808` 把它换成离线光流插值烘焙出的 32 帧循环表，运行时只剩查表。这次复盘的链条里还藏着一个更隐蔽的组合 bug：把「等一次性动画播完」的通用改进，套到「永不结束的循环动画」上，Boss 的进入流程就挂死在半路。复盘结论一句话：序列帧的本质是查表，复杂度应该留在离线烘焙，运行时只保留钳制和降级。

## 一、问题现象：8 帧慢放，以及一个活了半个月的死锁

素材现实是 8 张 PNG（`Ingame_Bg_Boss_fire 1_0..7.png`），序列帧 clip（`db02da722e179ac499b6a0d76cf732f2`）里 8 个关键帧、间距 1/24 秒、总长 0.333 秒、loop。11-06 `bc14f961` 把它接进陨石 Boss：资源缺失就 `throw new Error('Boss meteor fire animator missing')`，然后 `await animation.play(...)`。这两个 throw 加一个 await 本身没有错——错的是它的正确性依赖 `play()` 的返回语义。

11-24 `982413de`（埋点提交）把 `UnitySourceAnimation.play` 重写成 async，注释写明意图：「Resolve at the actual end or interruption, not when frame preloading finishes.」（`UnitySourceAnimation.ts:37`）——让调用方能真的等到播完。但 sample 的循环分支只做 `this.elapsed=0` 重开，从不调 `stop()`，promise 永不 resolve。调用处没跟着改：`await animation.play('db02da...',()=>{})` 挂在 enter() 的 try 块中间，后面的 show 页面、`combat.startBoss`、`meteor.active=true` 全部不执行，finally 里的 `release()`（`RumbleBossRuntime.ts:81`）也不执行——UI 输入锁死。这颗雷在库内存活了半个月：`rebirth.unlocked(4)` 把陨石 Boss 门在轮回四之后，这段深后期路径上没有留下触发反馈或修复记录，直到 12-09 才被顺带拆掉。两个各自合理的提交叠在一起，产生了一个谁都没写出来的死锁。

## 二、解决方案：离线烘焙 32 帧，运行时查表加降级

`41e17808`（12-09，fix(ui): loop meteor boss flames）分两步。第一步是离线把 8 帧变成 32 帧，工具 `tools/bake-boss-meteor-fire.py`：8 源帧按 `ORDER=(0,2,4,6,1,3,5,7)` 重排对齐，底部留 2px（`HEIGHT-2`）；先用光流在相邻姿势间估出的中间帧，混合修正左舌突变的四个姿势（权重 6→0.88、1→0.50、3→0.60、5→0.37+0.66，只修底弧以上）；然后 `cv2.DISOpticalFlow` 算相邻关键帧的双向位移场（位移钳在 ±18px，底部权重压低以稳住底弧），`between()` 三轮迭代求中间位移、预乘像素混合，每对关键帧插 16 个样本，共 8×16=128 帧密集循环；最后按「等视觉距离」选帧——相邻样本的像素差（RGB 加 alpha 折半权重）做累计距离，`np.interp` 在均匀 32 等分处取帧，火焰变化快的段落自动采样密、慢的段落疏。256 色量化后输出 6 列 sheet（1560×720）。

第二步是运行时替换（`RumbleBossRuntime.ts`）：常量 `fireWidth=260,fireHeight=120,fireColumns=6,fireCount=32,fireFps=60`（`:17`，注释直接指向烘焙工具）；`prepareFireFrames` 加载纹理后先做尺寸校验——`sheet.width!==fireColumns*fireWidth||sheet.height!==Math.ceil(fireCount/fireColumns)*fireHeight` 就 `throw new Error('Invalid boss fire sprite sheet size')`（`:99`），网格 `rect` 逐帧 `new SpriteFrame().reset(...)` 并 `frame.packable=false`（`:103-105`，不让这 32 帧进动态合图）；enter() 里改成 `Promise.all` 并行预热，火焰这条腿失败时 `then(()=>true, error=>{console.warn(...);return false;})` 落 false 而不是中断（`:46-51`）；火焰挂在陨石底部靠 `setAnchorPoint(.5, 2/fireHeight)` 锚在 2px 基线上（`:63`），与烘焙对齐用的 `HEIGHT-2` 精确对应。采样是纯查表：`this.fireTime=(this.fireTime+Math.min(Math.max(0,dt),1/30)*fireFps)%fireCount`（`:118`）——dt 先钳进 `[0,1/30]`（最大步长 30ms，后台回来不会一帧跳几十格），乘 60fps 累计，对 32 取模，`Math.floor` 取帧号，帧号没变就跳过赋值。降级也有两层：图集不可用时 `if(!this.fire)` 回退旧的 8 帧路径（`:74`），旧路径自己 `void play().catch(...)` 也不阻断（`:113-114`）——同样的动画，失败语义从「throw 掉整个 Boss 进入」变成「warn 一下继续跑」。

## 三、成熟参考方案

Glenn Fiedler 的 *Fix Your Timestep* 是变步长播放的权威答案，关于钳制他写道：「Alternatively you can clamp at a maximum # of steps per-frame and the simulation will appear to slow down under heavy load. Arguably this is better than spiraling to death, especially if the heavy load is just a temporary spike.」`tickFire` 的 1/30 秒钳制是同一决策：宁可慢半拍，不一次吞几十帧。

PixiJS 的 `AnimatedSprite` 是同族机制的工业实现：`update` 里 `const elapsed = this.animationSpeed * deltaTime;`（`AnimatedSprite.ts:644`），带逐帧时长时走 lag 机制把帧数换算成毫秒（`lag += elapsed / 60 * 1000`，`:654`），最终 `this._currentTime = Math.floor(this._currentTime);`（`:666`）取整帧——和 `fireTime` 累计取模取整是同一套数学。Phaser 的 `Animation` 则把帧率显式化为毫秒：`target.msPerFrame = 1000 / target.frameRate;`（`Animation.js:278`，未配置时默认 24fps），播放用累加器推进——`getNextTick` 里 `state.accumulator -= state.nextTick; state.nextTick = state.msPerFrame || state.currentFrame.duration;`（`:514-518`），允许每帧自带时长。这两个开源实现共同确认了一件事：运行时序列帧播放器的全部复杂度，就是「时间→帧号」这一步映射；其余的——插值、姿势修正、等视觉距离——都该发生在烘焙阶段。

参考：Glenn Fiedler [Fix Your Timestep](https://www.gafferongames.com/post/fix_your_timestep/)、PixiJS [AnimatedSprite](https://github.com/pixijs/pixijs/blob/dev/src/scene/sprite-animated/AnimatedSprite.ts)、Phaser [Animation](https://github.com/phaserjs/phaser/blob/v3.88.2/src/animations/Animation.js)。
