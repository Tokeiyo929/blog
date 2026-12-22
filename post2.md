---
title: 弹窗遮罩的两种行为
category: gameplay
date: 2026-11-18
project: 猫骑士
---

猫骑士把 110 个页面的遮罩收成两个枚举：CloseSelf 46 条、BlockOnly 24 条。点遮罩关闭必须复用页面自己的取消入口；想点外不关，先在清单里登记源码依据。一次提交动了 169 个文件。

## 一、每个弹窗自己处理遮罩，没人答得上来谁关谁不关

统一之前没有共享的遮罩组件。ConfirmationPage 11-12 早上随孵蛋功能上线（`e0122672`），初版 `Open` 连「必须二选一」的参数都没有；当天晚上 `a88c2348` 提交信息写着 "unify modal backdrop input"，169 个文件、1.87 万行，几十个 UI Migration 各自处理遮罩的做法被一次收拢。收拢前每个迁移各管各的，遮罩是私有的几个节点加一段输入处理；页面攒到上百个，「点遮罩到底关不关」在不同弹窗答案不同，全工程没有一份清单能回答谁关谁不关。说明窗和必须二选一的确认框用着同一个初版 Open，两种产品语义挤在一个签名里。

## 二、遮罩只留两种行为，例外要登记

解决方案是一个 53 行的 `BlockInputEvents` 组件，行为只有两个值：

```csharp
public void OnPointerClick(PointerEventData data)
{
    data.Use();
    if (!isActiveAndEnabled || !released || data.button != PointerEventData.InputButton.Left || pointer != data.pointerId) return;
    pointer = null;
    if (behavior == ClickBehavior.BlockOnly || owner == null || !owner.activeInHierarchy) return;
    if (closeButton != null) closeButton.onClick.Invoke();
    else PopupMotion.Hide(owner);
}
```

`CloseSelf` 的关闭不是 Hide 一了百了，而是先复用所属页配置的关闭按钮——`onClick.Invoke()`，让遮罩点击和点取消按钮走同一条路；页面没配关闭按钮才落到兜底 `PopupMotion.Hide`。按下与抬起配对（拖出遮罩松手不计、`OnBeginDrag` 清空 pointer），防滑出误触。说明窗默认可关；必须二选一的确认框，`ConfirmationPage.Open` 显式传 `requireDecision: true` 才切到 BlockOnly——这个参数正是统一那天给初版 Open 长出来的。

例外不是口头的。`Migration/Input/modal-input.json` 记录 110 个页面，每个 BlockOnly 条目带 `reason` 和源码摘录，AGENTS.md 写死约定：「`BlockOnly` 必须在 `Migration/Input/modal-input.json` 记录源依据」。谁来核对？资产层 442 条断言逐个校验 modal owner 与 prefab（`Migration/Evidence/modal-input-assets.json`），统一提交 27 分钟后运行时用例补了 49 条（`Evidence/collected-loot-case-modal-input.json`）。工具侧有过返工：迁移批次起初重新生成 prefab，11-19 修嵌套继承（`c877c1d4`），11-23 干脆退役重新生成（`29137125`）——`SavePrefab` 只做纠正，把遮罩 `raycastTarget` 拉回、同层 Graphic 关掉，不再覆盖手工编辑：

```csharp
foreach (var input in root.GetComponentsInChildren<BlockInputEvents>(true))
{
    input.GetComponent<Image>().raycastTarget = true;
    if (input.Owner != null)
        foreach (var graphic in input.transform.parent.GetComponents<Graphic>()) graphic.raycastTarget = false;
}
```

## 三、主流平台也是这两个答案

「点外部取消」在 Android 对话框 API 里就是一个布尔开关，`Dialog.setCanceledOnTouchOutside` 文档原话："Sets whether this dialog is canceled when touched outside the window's bounds."——默认语义即 CloseSelf，例外靠显式传参。Bootstrap 的 Modal 更直接，backdrop 选项的说明是 "specify static for a backdrop which doesn't close the modal when clicked"：默认点外就关，点外不关要写明是 static。两个平台都没提供第三种行为，跟这套枚举是同一个判断：遮罩输入只有「关」和「不关」两个事实，行为多出来的那一刻，先检查是不是该拆成两个值。

## 心得

收成两个枚举、例外登记进清单之后，「谁关谁不关」的答案从「逐页翻代码」变成「查一张 110 行的表」。允许第三种行为，就要允许第三种理由、第四种理由——两个枚举加一份登记，是把自由度关在清单里。

## 参考

- [Dialog — Android 官方 API 参考](https://developer.android.com/reference/android/app/Dialog)："Sets whether this dialog is canceled when touched outside the window's bounds"
- [Modal — Bootstrap 官方文档](https://getbootstrap.com/docs/5.3/components/modal/)："specify static for a backdrop which doesn't close the modal when clicked"
