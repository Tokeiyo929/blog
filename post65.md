---
title: 配置表双向同步的实现
category: sdk
date: 2026-12-22
project: 炮塔大作战
---

炮塔大作战 7-24 `50a174cf` 给配表工具补上反向同步：656 行服务把改过的 Json 写回 Excel，写入前先出差异预览和备份，写完用重新生成做校验。204 行 skill 同提交进仓；当前 Excel 档 18 张，Json 三包共 41 个（default 38、B 2、D 1）。

## 一、Json 改完，Excel 停在原地

配置数据的正路是单向的：策划在飞书表格上改，工具把 xlsx 拉到本地 `excel/`（`421903f8`，6-18 建工具时带飞书导出下载），再生成 `assets/StaticData/Group*/*.json` 和 SDB 类给游戏读。麻烦出在逆流：11-18 zzx 调 B 包数值，`83316fd1`、`ce1ee608` 改 `GroupB/Boss1001Stage.json`，`fd24c4c3` 改 `GroupB/TerrainMaps/2.json`——三笔都只动 GroupB 的 Json，Excel 档一动没动。定案之后谁把数值抄回 Excel？靠人手工对表，早晚抄漏。

旧解法是 `excel-tools/reverseConfig.js`，6-02 出现，617 行，塞在「武器的AOE和特效」这个不相干的提交里。它要先给 ExcelJS 打猴补丁才能解析共享字符串表——能用，但没有差异预览，写坏了也没有备份可退。

`50a174cf`（7-24，12 文件，+1311）把它换成正经服务：`reverse-sync-service.js` 656 行，加编辑器面板和 204 行 skill。十六天前 `b54f4ab9`（7-08 拓展迁移）引入 `--json-package` 参数，反向同步第一天就支持三包目标。

## 二、预览、备份、验证三道闸门

skill 给 Json→Excel 定的流程是硬的：先 `--dry-run`，没有指定目标表就先问，不默认全量反写；dry-run 有错误就停；真实覆盖必须 `--write --backup --verify`。这些流程服务里都有对应实现：dry-run 输出的是单元格级差异——`表 id=X 字段: 旧值 -> 新值`、`新增 id 到 Excel 行 N`、`清空多余 id`，超过上限截断计数。备份落在 Excel 同目录的 `.backup/`，带时间戳。

最狠的是 verify。写完 Excel 后服务把目标 JSON 快照取出来，重新跑一遍生成，逐文件比对：JSON 不存在报 `VERIFY_JSON_MISSING`，内容不一致报 `VERIFY_JSON_DIFF`，生成失败报 `VERIFY_GENERATE_FAILED`。通过标准一句话——「目标 JSON 可由 Excel 重新生成」。Json→Excel→Json 走一圈必须回到原点，否则整次操作算失败，且只要有错误，所有 Excel 写入一起跳过。

## 三、副本各自被改时的和解机制

Wikipedia 对单一事实来源的定义是「每个数据元素只在一个地方被 master（编辑）」，并列举了主数据被复制后的三种情形，其中「副本也允许更新」的对策是「需要一个和解机制（reconciliation mechanism）」。Excel 和 Json 就是两个都被改过的副本：正向生成是正向同步，反向同步加闭环验证就是那份和解机制——哪边能通过验证，就暂以哪边为准。

先预览再执行，rsync 就是现成例子：dry run 词条提到它提供 `--dry-run`，让用户在真实复制前确认参数有效、模拟会发生什么。配表工具的约束更严——rsync 预览完你可以直接跑，这里的 skill 规定预览和覆盖之间必须隔一次人工确认，因为写坏的是策划手里的二进制工作簿。skill 还如实列了做不了的场景：`Config` 这类没有标准 id 的表不适合反写，重复 id 直接阻止写入，`Wave`、`EmitterLevel` 等 merge 输出不保证无损，必须以 CLI 报告为准。

## 心得

配表漂移这种事，堵是堵不住的——数值策划总会先改手边那份文件。能做的是让差异先看得见，覆盖前有备份，覆盖后用「重新生成还能不能对上」来裁决成败。比每条规则更重要的是它们都在同一个提交里变成了代码，skill 里的每一句禁令都有对应的实现和报错码。

## 参考

- [Wikipedia — Single source of truth](https://en.wikipedia.org/wiki/Single_source_of_truth)
- [Wikipedia — Dry run (testing)](https://en.wikipedia.org/wiki/Dry_run_%28testing%29)
