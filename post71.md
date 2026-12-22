---
title: 组件编写规范的纯文本实现
category: "[代码解析]"
date: 2026-12-22
project: 地球防卫队
---

earth 仓库的 9 个 skill 里，这是唯一一份不带脚本、只讲当前项目编写纪律的规范文本——260 行 Markdown，从炮塔大作战逐字节复制过来。它的 @menu 那一半（86 个组件的一次性整理）之前写过；这篇写另一半：Inspector 字段该怎么写，以及一份没有任何检查器的纯文本规范，凭什么真的管住了写代码的人。

## 一、Inspector 字段是编辑器 API

`@property` 暴露给 Inspector 的字段，出错的三种方式都不报错。字段会被序列化进 prefab 和场景文件，字段名就是存储格式的一部分，改名之后旧数据读不回来，界面上默默回到默认值，没有异常栈。不写 `displayName`，同事在 Inspector 里看到的是 `spacingY`，而不是"纵向间距"，每个用这个组件的人都要去读源码才知道能调什么。运行时才算出来的状态挂了 `@property`，prefab 里就存了一份假数据，覆盖手头的真值。这些错误在编辑器里都静默通过，判断哪些字段该暴露、暴露的形态是什么、暴露之后改名怎么办，这三件事不落成文本，就只能口口相传。

## 二、260 行管四件事

`cocos-component-authoring` 的 SKILL.md 没有脚本，四块内容——暴露、形态、寿命、检查清单——全是判断规则。暴露这块说 `@property` 字段默认写成 `private`，外部系统要调用就用 `public` 方法表达，"另一个成员能否从 Add Component 菜单合理找到它"这个判断标准同时管着 `@menu` 的去留。形态这块要中文 `displayName`、容易误解的字段补 `tooltip`、数值用 `min`/`max`/`range` 圈住、运行时状态不进 Inspector。寿命这块是一条禁令："不要随意改名已有 `@property` 字段，Cocos 序列化依赖字段名"，要改必须考虑 prefab 迁移；`visible: false` 只许用于兼容旧序列化和隐藏内部状态。检查清单八个问题，最后两问分别对着改名迁移和 `@executeInEditMode`。

skill 里的模板字段长这样：

```ts
@property({ type: cc.Node, displayName: "战车父节点" })
private carRoot: cc.Node = null;
```

## 三、落地次日，另一个作者照着写了

规范入库是 `8acfa7f1`（11-04 16:38），四个 skill 一起进 earth。第二天晚上 20:43，团队成员 zzx 提交了 `6adfbed9`——"expose per-list vertical spacing for source UI grids"，新建 13 行的 `SourceGridSpacing.ts`，给网格布局加一个可调的行间距：

```ts
@property({displayName:'纵向间距',min:0,tooltip:'仅覆盖当前节点的 SourceUI 网格行间距。保存后运行预览查看；不需要同步 UnityRectLayout。'})
private spacingY=90;
```

把字段和规则逐条对上：中文 displayName，`min:0` 圈住数值，`private`，默认值 90 是安全值，tooltip 写的不是字段是什么、而是它的作用范围——"仅覆盖当前节点""不需要同步 UnityRectLayout"，还附了验证方法。同一提交里 `SourceUILayout.ts` 的改动用 `getComponent(SourceGridSpacing)` 加 `enabled` 检查来消费它：组件不挂或禁用，布局回退到默认行为。作者不是规范的制定者，写出来的字段和模板同构。

扩散面也有数字。earth 全库 156 个 Inspector 字段，153 个带中文 `displayName`，3 个例外全是 `@property({visible:false})`——规范明确豁免的场景，零未豁免违规。`@menu` 更少，277 个脚本里只有 6 个组件进了编辑器菜单，五个顶层分类（UI 五个、Core 一个）全部合规，创建日期全在规范入库之后（11-05、11-06、11-10、12-04）。炮塔大作战当年要整理 86 个菜单，公开组件总量远小于当年待整理的规模——earth 的菜单从第一天起就没有欠债。

## 四、失配与对照

纯文本规范的代价也在同一份文件里。"当前项目 @menu 整理表"列着 `自定义控件`、`车库`、`界面` 这些待收敛分类，earth 的 git 历史里从未出现过其中任何一个——这节内容描述的是炮塔大作战的债务，在 earth 对不上任何实际分类。"组件基本写法"一句"保持项目现有 Cocos Creator 2.x 风格"，配的示例是 `cc._decorator`，而 earth 是 3.8.8、代码用的是 3.x 的 `_decorator`。规范文本不区分"可迁移的纪律"和"项目绑定的事实"，两处失配都靠读者自己过滤。检查清单的八问也没有对应任何检查器，兜底是人工复核：拿一条字段对照规则，30 秒内能出结论。

规则本身在两个引擎的官方文档里有对应物。Cocos 的属性参数参考里，`displayName`（"在属性检查器面板显示为另一个名字"）、`tooltip`、`min`/`max`/`range`、`visible` 全是官方参数，而 `formerlySerializedAs` 是官方承认的改名逃生门——"重命名属性时，声明这个参数来兼容之前序列化的数据"，skill 那条改名禁令对应的就是这个机制，禁令之外留了正规通道。Unity 的 `[SerializeField]` 文档标题就叫 "Force Unity to serialize a private field"，示例是 `[SerializeField] private bool hasHealthPotion = true;`——把字段暴露给编辑器但不公开给代码，跨引擎是同一条规则。没有官方对应物的是扩散结果本身：规范落地次日被另一位作者原样执行、入库至今零违规，这份数据是文本规范跑出来的，不是工具查出来的。

- Cocos Creator 官方文档：属性参数参考（`displayName`、`tooltip`、`min`/`max`/`range`、`formerlySerializedAs`）
- Unity 官方文档：`SerializeField`（Force Unity to serialize a private field）
