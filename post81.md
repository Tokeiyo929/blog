---
title: 战斗循环音效：请求序号门闩、暂停生命周期与停不掉的幽灵循环
date: 2026-12-23
category: 优化
project: 炮塔大作战
---

循环音效和普通音效不是一回事：点击声播完就停，激光声、引擎声没有终点，只有 stop 能结束它。更麻烦的是这个 stop 经常埋在音频还没加载完的时刻——播放要等资源回来，停止却不等。塔防项目给子弹和战车做循环音效，第一个提交（8ad91bbf）就把两个听得见的问题都踩了：暂停面板下面枪声继续响；退出战斗回主界面，射击声还在响——退出路径上没有任何一行代码去停循环。第三个问题埋得更深：全量清理函数里的一次清零会让整个防护失效，但那个函数当时一次都没被调用。

## 一、第一版带着防护上场，防护边上埋着一颗雷

第一版的播放函数已经带着竞态防护：开始前先 stop 同一个 key 的旧循环，给这次请求记一个自增的序号，然后去 await 音频加载；加载回来发现序号对不上，说明这次请求已经被作废，直接丢弃。这个门闩防住了异步间隙里的赛跑。

但同一个提交的全量清理 cleanupAll 是这么写的：把正在播放的循环全部 stopEffect 之后，两张表一起清空：

```ts
this._playingBattleLoopSfx = {};
this._battleLoopRequests = {};
```

清零的写法是坏的。假如这个函数被调用：下一场战斗对同一个 key 重新 start，请求序号从 1 数起；而清零前有一批音频还在加载，它们携带的序号恰好也是 1。旧音频加载回来，序号对上了号，播了出去——落进一个已经 stop 过的世界。它的 audioId 存进播放表后，又被新循环的 audioId 覆盖，从此没有任何代码持有这个句柄：一个停不掉的循环音效。

清零就藏在上面这个函数里，而整个提交里 cleanupAll 没有任何调用者。雷埋在一条没人走的路上，还没炸；真正的退出 bug 更简单——退出战斗的路径上根本没有停止调用，循环声就这么一直响到主界面。

## 二、暂停只停了逻辑，没停声音

打开设置面板，战斗逻辑被暂停了，枪声还在响。因为暂停走的是战斗系统自己的 pauseCombat，音频层根本不知道这件事。修复提交（e4a4b16a，距第一版 52 分钟）给音频层补了 pauseAllSfx 和 resumeAllSfx 两个全局开关，接进面板的开关生命周期。同一个接口的另一个变化：循环的 key 在调用侧从数字 id 改成 String(this.id)——JS 对象的 key 本来就是字符串，把隐式转换写显式，key 的类型在调用两侧才有一致的理解。

## 三、排掉没人走的路上的雷

修复提交对 cleanupAll 的处理是收编：把 stopEffect 循环加清空的写法，整个换成一个新函数 stopAllBattleSfxLoops——对每个 key 调 stopBattleSfxLoop：播放表删掉条目，请求序号递增，但从不归零。序号永远向上，就算哪天这个函数真的被调用，清零前在途的旧请求也永远对不上号，幽灵没有复活的机会。退出战斗的收尾同步补上：stopAllBattleSfxLoops 接进设置面板的退出按钮；第二天又升级成 stopAllSfx，退出时所有音效都停，不再依赖全量清理顺带处理。

成熟项目处理同一竞态的方式各不相同，但都不归零计数器。howler.js 给每个声音分配全局自增 id（`self._id = ++Howler._counter`），未加载完的 stop 不丢弃，而是推进队列等加载完成再执行——用「延迟停止」代替「过期请求自证无效」；React 官方文档的竞态示例用 `let ignore = false` 标志位，cleanup 时置 true，原文写明这确保代码不受 race conditions 影响；Web Audio 规范则直接规定一个 AudioBufferSourceNode 的 start 只能调一次，第二次抛 InvalidStateError——所以每次循环播放都是新节点，节点的生灭必须有人拿句柄管着，这正是 id 索引存在的意义。

## 心得

停止和加载分居异步两侧，「先 stop 再加载」的调用顺序在 await 面前不作数，只有序号作数。而序号这种版本号门闩，重置时只能递增：清零不是回到干净状态，是把旧版本号发给了新一代请求，历史和现实在同一个数字上汇合。防线建好之后，还必须检查每一条会碰它的路径——这次雷埋在一条没人走的路上，拆掉它不是因为有人会踩，而是确认没有人会踩；死代码里的清零，炸起来一样是停不掉的幽灵循环。

## 参考

- howler.js：声音实例的全局自增 id 分配，与未加载完成时 stop 进入加载队列的实现。[github.com/goldfire/howler.js](https://github.com/goldfire/howler.js)
- React 官方文档：useEffect 数据竞态示例与 ignore 标志位说明。[react.dev/reference/react/useEffect](https://react.dev/reference/react/useEffect)
- Web Audio API 规范：AudioBufferSourceNode 的 start 只允许调用一次，重复调用抛 InvalidStateError。[w3.org/TR/webaudio](https://www.w3.org/TR/webaudio/)
