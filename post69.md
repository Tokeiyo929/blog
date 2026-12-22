---
title: 换肤执行层的验收注册表实现
category: "[代码解析]"
date: 2026-12-22
project: 地球防卫队
---

地球防卫队换肤的第三步是执行层 `cocos-ui-reskin`：owner 预先授权自主执行，代价比是 `ui-workspace/reskin/registry.json` 里 80,377 行的验收账本，按资产、消费者、屏幕分条记。自主授权怎么被验收门和"游戏内容默认保护"边界框住，是这篇要拆的。

## 一、自主授权不是放开手

执行层拿到的授权写在 SKILL.md 的 "Uninterrupted Execution Preference" 一节，原文很直白："The owner has authorized autonomous visual decisions for this workflow, including future uses"——尺寸、九宫格、alpha 清理、候选取舍都不许停下来问第二遍。授权同时带着刚性约束：自主权下全程只许一次事先宣布的纠正生成，用完之后要么用最佳可用结果，要么保留原图；不许换新 requestId 重试一个不确定的受理，也不许绕过 provider 的认证机制。

这条链有一个精确到单行的提交。`7725dbd2`（2026-11-05 09:44，"UI二次替换"）整次提交只往 SKILL.md 加了一行：多屏工作时"a screen-specific failure must not block other screens"——失败屏幕记入 deferred 队列，立刻推进下一个未处理的屏幕，全部跑完第一遍再回头，不许在一屏上反复重试而其他屏幕原封不动。约束条件逐字保留：验收标准、生成预算、权限边界都不变。单行提交说明这是实战里撞出来的：某块屏幕卡死时，默认行为是停下来跟它死磕。

这个"继续做能做的，失败照实上报"的结构，GNU Make 的 `-k` 是老前辈：手册原文说 `make -k` 在一个目标文件编译失败后继续编译其他文件，"the real purpose is to test as much as possible of the changes made in the program"；失败目标及其依赖被跳过，但最后退出码仍是非零——继续不是为了把构建"跑绿"。deferred 队列加退出码照报，和它是同一件事。

## 二、默认不碰游戏内容

执行层的第二条边界是 "Preserve Game Content Art by Default"：换肤改的是界面装饰，不是界面里显示的游戏内容。角色立绘、皮肤、武器装备物品图标一律留在原位，文件、UUID、运行时路径、数据绑定都不动——"Do not regenerate them for style consistency"，周围 UI 全换了也不构成迁移理由。拿一张截图说"把整个 UI 换掉"不等于授权重画游戏内容；拿不准的内容归类为 preserved pending clarification，省下生成次数。

这条规则也是撞出来的。`ee83a9f4`（11-04 18:35）补进了"按角色分类标题吉祥物"条款：明确授权的装饰性页首吉祥物可以当 UI chrome 重画，但这个例外不许扩散到列表立绘、皮肤和物品美术——分类看的是它在这块界面里的角色，不是它长得像不像玩法角色。海狸吉祥物换白鸭那次授权（见规划层一篇）就靠这条条款框住范围。

边界在注册表里的落点是一类专门状态。全库 80,377 行里 `retained-original` 出现 201 次，每条记录精确到节点和 UUID：

```json
{"prefab": "PopupPet", "node": 240,
 "asset": "assets\\Icon\\IconPet\\Pet_01.png",
 "uuid": "a8d1f978-1130-546d-b58e-a9c44b563f43@f9941",
 "status": "retained-original"}
```

宠物图标留在原路径，新库不许收编它，legacy 清理也不许碰它。这套"默认拒绝、明确授权才放行、授权范围不自动扩散"的结构，和 AWS IAM 的策略评估逻辑是同一条原则：默认所有请求被隐式拒绝，任何一条策略里的 explicit deny 无条件压过 allow。换肤版的 explicit deny 就是这 201 条 retained-original，大范围授权语句改写不了它们。

## 三、80,377 行的验收账本

注册表是 `ui-workspace` 里仅有的三个进 Git 的文件之一，87 个批次键，从 11 月一直记到 12 月。每个批次有 scope、implementation（动过的代码文件）、art、verification 分节，动一颗星星的 `mainDeepSpace20261120` 批次连流星尾迹 UV 速度区间、首次彗星出现秒数区间都落在 JSON 里。

状态词汇表比多数迁移记录诚实。全库状态分布：`completed` 264、`candidate` 211、`retained-original` 201、`accepted` 65、`accepted-art-resource` 28，剩下的全是复合状态——"current-runtime-reviewed; reference-differences-remaining" 21 条、"layout-and-pointer-verified-with-disclosed-visual-differences" 14 条、"runtime images and states reviewed; owner review pending" 11 条。collected、installed、进了新库都不等于 accepted，资产验收、逐消费者适用性、整屏验收是三条独立的线。

这个三层拆分也是 `ee83a9f4` 补的。v1 的措辞是 "A generated asset is a candidate until accepted"，一句话管所有情况；v2 改成 "Track asset acceptance, per-consumer suitability checks, and whole-screen acceptance separately"。一张图标验收过，不代表它适合下一个消费者——复用时要按新消费者自己的参考、支持的尺寸和状态范围重新验证，一套源满足不了就造有理由的变体，不硬塞。分层验收在测试金字塔里有对应的说法：Fowler 的文章说得很硬，单元测试通过"只是因为你的 Mock 是正确的"，单层全绿证明不了上层——所以哪一层发现缺陷，检查就归属哪一层。

## 四、自主权换来的交付纪律

自主执行把人从逐项确认里解放出来，代价是验收门必须更密。SKILL.md 的 Acceptance Gates 一节列了六类门：真 alpha（画出来的棋盘格不算）、亮暗饱和三种底上的边缘检视、PNG 几何对 `.meta` 和九宫格、运行时几何对 reviewed contract 出逐节点误差、真实指针序列断言状态变化（点一下成功不算数，要点穿、双触发、hold/cancel 都试）、布局/保真/内容/交互四类分开判定。最后还有一条对照 protected baseline 的审计——确认没有未授权的功能改动，而不是嘴上说"功能没动"。

交接报告同样被钉死：编辑了哪些文件、复用与生成的资产数、实际 API 调用数对最终切图数、来源与注册表位置、验证结果，加上排除项、未解决的动态路径依赖和未验证检查。一块屏幕做完不等于项目迁移做完——"Do not imply that a finished screen means project-wide migration or cleanup is complete"。

代价也要认。`ee83a9f4` 把 `scripts/__pycache__/geometry.cpython-313.pyc` 连同工具一起提交进了 Git，至今还在库里；`da0fb4f2`（11-05）把 workspace 产物的存储政策反转成"registry 留 Git、batches 本地留档"时，只字未提清理这些字节码。验收账本管资产和屏幕，不管构建产物卫生；这类遗留就留在交付报告的"unresolved"里，不冒充干净。
