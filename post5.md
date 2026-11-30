---
title: 弹窗互斥不建栈：挡不挡战斗，摊开写在字段里
category: "[代码解析]"
date: 2026-11-18
project: 猫骑士（Unity 小游戏）
---

《猫骑士》的 UI 没有 Window 基类，也没有 UI 栈。`RootUiController` 只挂 pages/dialogs 两个宿主，67 个 Page 全是 sealed MonoBehaviour，互斥和暂停都写在 MainPage 的字段清单里。弹窗一多，这份清单差点被手抄抄漏。

## 一、守卫条件靠手抄，教学副本停了城主收益

UI 骨架 11-11 落地，初版 MainPage 只有 49 行（`88dd7f36`）。每个弹窗自己挂字段、自己写 Open，页面少，判空够用，连回滚都没写。11-13 晚 `9732982c` 把成长坞搬上战场，弹窗开始和战斗抢输入，每个 `OpenXxx` 前面都长出一串「有弹窗就不开」的判空，这串条件靠各入口手抄。同一份提交里就有抄漏的痕迹：有的入口记得防 LvbuWheel 转盘和 CurrencyPage，有的入口漏了。两小时后 `43b80b15` 修掉一个真 bug，教学副本里城主收益停了。副本判断写的是 `world.DungeonId != 0`，教学副本也有 DungeonId，被误判成「在副本里」，停收益的就是它。

## 二、把互斥聚成 HasDockModal 和 IsCombatPaused

解决方案是把散落的互斥条件聚合成两个属性，定义只写一处：

```csharp
private bool HasDockModal => automaticMerge?.Offer != null || campaignHud?.DebugPage != null || bag.HasModal ||
    Mansion?.Treasure != null || Mansion?.Help != null || PetBag?.Details != null ||
    PetBag?.Acquisition != null || PetBag?.EggPanel?.Busy == true || world?.Battle?.HasChestReward == true;
public bool IsCombatPaused => applicationPaused || applicationUnfocused || PetGuide?.RestrictsNavigation == true ||
    HasDockModal || SideDungeonMenu != null || TowerPage != null || RaidPage != null || ShopPage != null ||
    Activity != null || VipPage != null || VipLevelUp != null || TasksPage != null || IncomePage != null ||
    Leaderboard != null || DailyGift != null || TreasureHelp != null || RewardSummary != null || LanternPage != null;
```

入口守卫从「把每个条件抄一遍」变成引用 `HasDockModal`，挂进 IsCombatPaused 清单的弹窗就挡战斗，教学副本这类特例在 `43b80b15` 里写成了显式排除。打开一个弹窗是三步：挂字段、锁输入、try 包住 Open。

```csharp
var page = Instantiate(prefabShopScene, dialogs, false).GetComponent<CatKnight.Frames.Shop.ShopPage>();
ShopPage = page; battleInput.Stop(); battleInput.SetBlocked(page, true);
try { page.Open(runtime, () => { if (ShopPage == page) ShopPage = null; battleInput.SetBlocked(page, false); Changed("shop_closed", null); }); }
catch { page.gameObject.SetActive(false); Destroy(page.gameObject); ShopPage = null; battleInput.SetBlocked(page, false); throw; }
```

回滚也在这次迭代里定型。`90b1bd09` 之前 OpenShop 手工记 wasForbidden、在 try/catch 里配对 Stop/Resume，之后换成 `SetBlocked(page, true/false)` 成对交接，谁开弹窗谁负责解锁，catch 里销毁页面、清字段、解锁、再抛出。正确性由 81 个 `*UiChecks.cs` 编辑器检查拦下，这套检查比 MainPage 还早 6.5 小时（`75d95fad`），开弹窗、核对字段、恢复现场，跑一遍就现形。

## 三、暂停是字段，toast 是队列

主流方案也没把暂停做成结构查询。Unity 的暂停是 `Time.timeScale = 0`，官方文档原话："When timeScale is set to zero your application acts as if paused if all your functions are frame rate independent."——不改层级，暂停就是一个读得出来的字段。Toast 类组件把「一次显示谁」交给队列，Material 组件库的 SnackbarManager 源码里，新消息进来是 "create a new record and queue it"，旧消息以 DISMISS_EVENT_CONSECUTIVE 收尾。全工程唯一真正的队列也是 toast。弹窗不排队是我们的取舍：互斥是玩法事实，挡不挡战斗只有各弹窗自己说得清，栈答得了「有没有开着」，答不了这个。

## 心得

守卫条件是抄不得的，抄一遍就错一遍，教学副本停收益就是代价。换成两个聚合属性后，守卫只在一处定义，回滚只写在 catch 里，81 个检查文件又比 UI 先落地，新弹窗接入时只登记，不再抄写。

## 参考

- [Time.timeScale — Unity 官方文档](https://docs.unity3d.com/ScriptReference/Time-timeScale.html)："acts as if paused"，暂停做成字段
- [SnackbarManager.java — material-components-android 源码](https://github.com/material-components/material-components-android/blob/master/lib/java/com/google/android/material/snackbar/SnackbarManager.java)："create a new record and queue it"
