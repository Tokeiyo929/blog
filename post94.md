---
title: 三个小程序一天换原生 SwiftUI：显式导入、tel: 拨号校验与未签名 IPA
category: sdk
date: 2026-12-23
project: 家庭联系人
---

12 月 22 日上午十点四十九分到五十一分，三个仓库先后提交了同一句话「整理架构」；12 月 23 日中午十二点零九分到十二分，同样的三个仓库把微信小程序整体换成原生 SwiftUI，收尾一笔落在十二点十六分，当天各自发出未签名 IPA。三个应用是家庭联系人、朋友和健康手记：原本都是「Worker 接口 + 微信小程序」的形态，UI 要在小程序标记里写一遍，测试也只能压在小程序侧。一天搬三个客户端能成立，靠的不是手速，而是迁移前夜先立好的护栏，和迁移当天暴露出来的三个真问题。

## 一、问题现象：构建绿了，隔离编译红了

护栏是什么样？迁移前夜三个仓库各自补了一层 JS 测试：家庭联系人 `6b58aa3` 39 文件重排（+1394/-1682），新增 444 行测试（pages 251 行、tree 98 行、worker 95 行）；朋友 `f2ec2af` 35 文件（+1092/-839），281 行小程序测试加 107 行 worker 测试；健康手记 `b0468f3` 26 文件（+1090/-952），239 行交互测试。这批测试第二天就随小程序退役，但它们逼着各自在迁移前把业务逻辑和接口边界拆干净——迁移时整段搬走的是逻辑，不是泥球。

当天第一个翻车是编译。家庭联系人 `45fbf7f` 用原生 SwiftUI 替换小程序（56 文件，+1502/-1878），核心的家谱布局引擎 `FamilyTree.swift` 用 `CGSize`、`CGRect` 做卡片排布（`:5` 的 118×76 卡片尺寸、`:117` 起的逐成员矩形落位），Xcode 工程里构建全绿。可我的测试链不止 Xcode：`Compile core tests` 一步用 swiftc 把核心代码和测试单独编译，这一步直接红——`CGSize` 未定义。原因是 SwiftUI 的模块接口公开重导出了 CoreGraphics，工程内 `import SwiftUI` 就顺手拿到了几何类型；脱离工程单独 swiftc，`import Foundation` 什么都遮不住。`efed1da` 补上显式 `import CoreGraphics`（FamilyTree.swift 和 CoreTests.swift 各一行），两边的编译才同时绿。

第二个翻车在拨号。朋友应用里拨号入口最初写在视图层：`phone.filter { $0.isNumber || $0 == "+" }` 拼进 `tel:` URL。`isNumber` 对「１２３」这类全角数字同样返回 true，过滤完的串看起来是号码，拨号面板却拿不到可拨的号。`66016b4` 把校验收进模型层 `dialURL`，视图层只消费 URL 或不显示按钮。

第三个翻车在时序。CI 的截图巡访要等模拟器完全启动才能跑，最初一版把 boot 和等待挤在同一个「Boot iPhone simulator」步骤里，`simctl bootstatus -b` 一等就是六分钟起步的超时上限。家庭联系人 12 点 14 分的 `f43f298` 把它拆开：`Start iPhone simulator`（3 分钟上限）只发 `xcrun simctl boot`，`bootstatus -b` 挪到后面真正要用模拟器的步骤里再等。同一笔顺手把 Actions 版本升齐；朋友同日同款升版本，健康手记还给 checkout 加了 `persist-credentials: false`。

## 二、解决方案：先立护栏，再搬客户端

迁移当天三个仓库各一条主线，结构出奇一致：删干净小程序目录，Swift 侧从模型层开始重建，工作流发未签名 IPA。

家庭联系人 `45fbf7f`：删 29 个小程序文件（js/wxml/wxss/json/mjs）、加 15 个 Swift 文件外加一份 CoreTests。`FamilyTree.swift` 的布局引擎沿用 JS 版语义重写：卡片固定 118×76（`:5`），按血缘边 propagate 出世代（`:83`），再逐成员 place 成矩形（`:117-139`）。朋友的 `ca487d6` 更重：143 文件（+1536/-6552），加 10 个 Swift 文件；紧接着的 `66016b4` 补拨号校验、新增 33 行 `Package.resolved` 锁依赖、优化模拟器巡访。

健康手记走的是另一条存储路线：`56669b4` 62 文件（+1344/-8786）换上 13 个 Swift 文件，`HealthLogApp.swift` 里记录直接落在应用沙盒的 `Application Support/entries.json`——原子写入加 iOS 完整文件保护，读取失败就暂停修改；原小程序已停止维护，两端沙盒独立，历史数据不自动迁移。没有数据库、没有第三方依赖，一次迁移要搬的东西也最少。

### 拨号校验收口（两仓库同款收口）

朋友的 `66016b4` 把 `dialURL` 收进模型层：剥掉国家码加号后，每一位都必须 `isASCII && isNumber`，否则直接返回 nil——全角「１２３」从根上被拒。回归测试钉住了这个边界：`precondition(rows[0].dialURL == nil && rows[1].dialURL?.absoluteString == "tel:+1381234")`。家庭联系人同款收口落在 `Contact.swift:57` 的 `dialURL`，视图层 `ContactDetail.swift:27` 只认 `person.dialURL`。

## 三、成熟参考方案

RFC 3966 给 `tel:` URI 立的规矩集中在「号码形态」上：「All phone numbers MUST use the global form unless they cannot be represented as such.」带加号的国家码全局形态是默认要求；「Visual separators ('visual-separator') merely aid readability and are not used for URI comparison or placing a call.」分隔符只帮人读，不参与拨号。而用户逐键拨入的拨号串，文档反而声明「Dial strings are beyond the scope of this document.」——标准把边界划在号码本身。`dialURL` 恰好站在这条边界上：把「看着像数字」的字符收敛成全局形态的纯号码再交给拨号面板，是客户端替标准补的课。

fastlane 的 match 文档解释了为什么三个仓库当天都只发未签名 IPA：match 把签名证书与描述文件集中存进私有 Git 仓库，按需拉给构建机签出正式包。CI 里没有这台 macOS 机器和这套仓库时，流水线先把「能跑的 IPA」发出来——contacts-unsigned.ipa、friends-unsigned.ipa、health-log-unsigned.ipa 三个工件，「能上架的签名 IPA」是下一阶段的事，两者分开各自验收。

Cargo 官方对依赖锁文件的建议很直白：「When in doubt, check Cargo.lock into the version control system (e.g. Git).」Cargo.lock 记录的是依赖的精确版本，连 git 依赖的具体 revision 都一起锁住——「when you give your package to someone else, they’ll use the exact same SHA, even though you didn’t specify it in your Cargo.toml.」SwiftPM 没有 fork 这套设计，但 `Package.resolved` 承担同样的职责——朋友仓库的 33 行 resolved 文件入库，就是把「CI 构建可复现」从口头约定变成文件事实。

参考：RFC 3966 [The tel URI for Telephone Numbers](https://www.rfc-editor.org/rfc/rfc3966)、fastlane [match](https://docs.fastlane.tools/actions/match/)、Cargo [Cargo.toml vs Cargo.lock](https://doc.rust-lang.org/cargo/guide/cargo-toml-vs-cargo-lock.html)。
