---
title: Cocos Creator Web 构建：数组展开被降级成 concat，迭代器塌成单元素
category: sdk
date: 2026-12-23
project: 地球防卫队
---

地球防卫队 12-11 晚发布 Web 预览（afcbad9a，18:03），51 分钟后同一晚打回修复（2ede4db3，18:54）：发布版的列表创建/回收路径直接崩了。业务代码在源码层完全合法——崩的根源在构建器把数组展开降级的方式上。

## 一、展开在发布构建里换了语义

列表组件里有三句典型的 ES2015：

```ts
const fades=[...exiting].map(index=>{...});
const fronts=[...frozen].map(index=>{...});
instances.map(entry=>({...entry,patches:[...defaults.values(),...entry.patches]}));
```

`exiting`/`frozen` 是 Set，`defaults.values()` 是 Map 迭代器。微信端等现代运行时按迭代器协议逐项展开，Web 构建却不这么做：Creator 3.8.8 的构建器为体积把数组字面量里的展开降级成 `[].concat(...)`——**concat 只对数组参数逐项追加，其他参数原样收进去当一个元素**。判据是数组身份，不是迭代器协议——迭代器哪怕逐项吐数组，concat 也整收。于是 `[...exiting]` 变成 `[Set]`，`cells[Set对象]` 是 undefined，列表回收当场崩。

另一类更危险，不崩，错形。付费存档恢复里一句顺手写的去重（ddb7024e，11-12 就种下了）：

```ts
const purchasedProducts=[...new Set(products)];
```

发布构建后它等于 `[new Set(products)]`：外层数组永远只有一个 Set 元素，RumbleCommerce 构造函数里 `includes(row._product_id)`、`.some(id=>/_(vip_pass|luxury_pass|luxury_upgrade)$/.test(id))` 这些已购判定全部匹配不中——赛季通行证标记、升级包串联在载入时静默丢失。没有任何报错，错形要等用户数据暴露：通行证标记丢了，等于白买。

## 二、修复三件套：物化、门禁、复刻

2ede4db3 一步做了三件事。

**生产代码物化。**10 个文件里所有「迭代器展开」改成 `Array.from` 显式物化（9 个 Rumble 脚本，外加深处的 AnalyticsCore.ts）：`Array.from(defaults.values()).concat(entry.patches)`、`Array.from(exiting).map(...)`。数组与数组之间的展开不受影响、原样保留——降级只错杀迭代器，所以只改非数组操作数。

**静态门禁。**新加 web-iterable-spread.cjs：起 TypeScript program 拿 typeChecker，全量扫 assets 下每个 SpreadElement 表达式，推断类型命中 Set/Map/Iterable/Iterator 就报错退出。这一步把「展开的操作数是不是数组」从运行时爆炸变成提交时失败。

**降级复刻。**光有门禁还不够：单元测试跑在 Node 原生语义上，发布构建跑在降级语义上，两边语义不同，测试过了也可能线上崩。loose-array-spread.cjs 用 12 行 transformer 复刻构建器的降级（`[...x]`→`[].concat(x)`，混合时非展开元素才包数组：`[a,...x]`→`[].concat([a],x)`），让本地测试始终跑在和发布构建同一套错误语义上；web-free-commerce-runtime.cjs 再在发布版上复跑原本崩溃的列表路径，注释里钉着「originally crashed」。

## 三、成熟参考方案

这个「假设所有可迭代都是数组」的降级不是 Creator 发明的，Babel 有同款并明确标了名：@babel/plugin-transform-spread 的 loose 模式，官方文档原句「In loose mode, all iterables are assumed to be arrays.」——同款假设有专有名字（iterableIsArray），且被标注为陷阱选项。

TypeScript 的 downlevelIteration 文档则把 spread 与 concat 的可观察差异写成正式章节：`[1, ...arr2]` 与 `[1].concat(arr2)`「在少数边界情况下可观察地不同」（observably different in certain rare cases），比如含洞数组 spread 会填 undefined 而 concat 保留洞；并注明该选项在 6.0 弃用、7.0 移除——官方也在退掉 ES5 降级这条路。两份主流文档指向同一结论：展开不是一个可以无损翻译的语法糖，它的语义绑定在目标运行时上。

## 心得

写 `[...]` 之前先问一句：目标构建会不会假设它是数组？判断标准是操作数类型——数组对数组随便展开；一旦右边是 Set/Map/迭代器，就在展开点用 `Array.from` 物化，把迭代器协议的消费写显式。再配一道 typeChecker 门禁，让翻译边界变成 CI 的职责而不是下一个发布夜的教训。

## 参考

- [Babel — @babel/plugin-transform-spread](https://babeljs.io/docs/babel-plugin-transform-spread)
- [TypeScript — downlevelIteration](https://www.typescriptlang.org/tsconfig/#downlevelIteration)
