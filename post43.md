---
title: APK 逆向交接证据包实现
category: "[代码解析]"
date: 2026-12-22
project: Wonder Drill 还原
---

还原安卓游戏 Wonder Drill（`com.abstratum.drill` 1.0.0，Unity 6000.0.78f1 的 IL2CPP 构建）时，我们把 APK 静态分析固化成 10 个脚本共 795 行的自校验证据包：1,245 个原生方法入口、105 份玩法配置、21 段 GLES3 程序，跑一遍 `python scripts/verify_handoff.py` 全部重新核对。接手的是另一个 AI agent，证据包就是它的地基。

## 一、工具输出堆在一起，证据和推测分不开

Il2CppDumper 和 AssetRipper 是社区标准选择，我们照常跑了一遍：`dump.cs` 全量导出混着几十个程序集的类型，游戏自己的代码只散在其中三个程序集里；AssetRipper 导出 3 个场景、38 个 Prefab，但 shader 是默认的 Dummy 模式——材质全部灰掉，导出的 `.shader` 文件只剩属性和占位渲染代码。最麻烦的是 Ghidra：对 `libil2cpp.so` 直接开自动分析，ARM64 的尾调用（`b` 代替 `bl`）会被当成普通跳转，函数边界切错；二进制里还有三个抛异常不返回的运行库入口，反编译器把它们的调用点继续往下推断，错误顺着一串调用链扩散。

这些坑单看都有文档可查，叠在一起就是另一回事：接手的 agent 拿到的是几十个目录的混合物，分不清哪份是实测、哪份是工具猜的。

## 二、每个脚本带断言门，终检一条命令

流水线固化成 10 个脚本：9 个 Python 加 1 个 Ghidra Java 扩展，最大单文件 180 行。

| 脚本 | 产出 | 断言门 |
| --- | --- | --- |
| analyze_dump.py / extract_sections.py | 按程序集切出 dump.cs 全文 | Image 表类型区间覆盖 |
| index_native.py | 1,245 个 RVA 索引 | gameplay 数 > 0 |
| WonderDrillExport.java | 伪代码 + ARM64 汇编 + 调用边 | 逐 RVA 状态入表 |
| index_assets.py | 1,022 个 GUID + 105 份配置 + 场景层级 | MineDef=12、RigStatDef=7 |
| extract_shaders.py | 21 段 GLES3 程序 | Drill/Ground 等着色器必在 |
| verify_handoff.py | 总验收 | 7 项 SHA-256 + 全量条目核对 |

关键设计是把**领域事实刻进断言**，`verify_handoff.py` 里的两处：

```python
assert len(native) == len(rvas) == 1245 and all(entry["status"] == "ok" for entry in native)
# ……（中间约 30 行：MCP 探针、调用边、资源计数、场景对象的核对）
copper = configs["Mine 001 Copper Sands"]["fields"]
assert tuple(copper["blueprint"][key] for key in ("widthUnits", "depthUnits", "mineSalt")) == (64, 850, 2)
assert copper["contract"][0]["amount"] == 360
```

第一行保证 1,245 个入口全部反编译成功；后三行把 Copper Sands 首矿的地形尺寸（64×850 格）、盐值和 360 铜的首局合同钉死——配置哪天被重新导出弄坏，跑一遍脚本立刻知道。137 个伪代码文件的 RVA 头集合必须与索引完全一致，少一个方法都过不了；README 里每个 markdown 链接指向的文件也必须存在，交接文档自己烂掉同样会被抓住。

Ghidra 那两个坑在导出脚本 `WonderDrillExport.java` 里正面处理：

```java
// These build-specific ARM64 shims all raise exceptions without returning to the caller.
for (long rva : new long[]{0x2103688L, 0x2103690L, 0x2103698L}) {
    Function exceptionShim = getFunctionAt(base.add(rva));
    if (exceptionShim != null) exceptionShim.setNoReturn(true);
}
```

尾调用按「无条件跳转 + 目标是已知方法入口」识别后改成 CALL_RETURN 流覆盖；并行反编译用 ThreadLocal 给每个 worker 发独立 DecompInterface（它不是线程安全的），单函数 12 秒超时。最终 1,245 个入口全部 `status=ok` 写进 `native_status.tsv`，这个表又被 verify_handoff.py 反向核对。

shader 走另一条路：绕开 AssetRipper 的输出，直接进 Unity 的 compressedBlob。解 LZ4 段、按平台 ID 9（GLES3）过滤，段内探测 `#version` 头再解出 GLSL 文本：

```python
entry_count = struct.unpack_from("<I", segment)[0]
for entry in range(entry_count):
    start, size, segment_index = struct.unpack_from("<III", segment, 4 + 12 * entry)
    payload = segment[start:start + size]
    if b"#version" not in payload:
        continue
    program = ShaderSubProgram(EndianBinaryReader(payload, endian="<"))
    glsl = bytes(program.m_ProgramCode).rstrip(b"\0")
```

9 个游戏着色器共恢复 21 段可读程序，每段的 SHA-256 写进 index.json 供终检复核；地层、地图迷雾、UI 的着色器全部从这里重建。

## 三、成熟工具链的答案是同一套

这套做法不是发明。**Il2CppDumper 官方就把自己定位成分析器喂料器**：README 明确输出 script.json 给 IDA/Ghidra/Binary Ninja 的脚本导入符号，DummyDll 用 dnSpy 查看——index_native.py 只是把它没做的部分（RVA 边界、gameplay 过滤、状态表）补上。**AssetRipper 官方承认 shader 反编译的局限**：Dummy Shaders 是默认且最稳的模式，反编译模式仅支持 DirectX 的一部分且无人维护；绕开导出物直接解运行时数据块是 shader 恢复的常规出路。证据清单本身在数字取证里是标准动作——取证镜像交付必附哈希清单，`sha256sum -c` 核对文件的同构惯例；落到我们工程里，就是交接前必跑的那条 `python scripts/verify_handoff.py`。

## 心得

证据包的真实客户是接手的 agent：人可以翻目录问同事，agent 只能读文件。795 行脚本里，决定交付可信度的是那些 assert——「MineDef 必须是 12 个」这类事实写成跑一遍就判生死的门，解析逻辑只是搬运工。

## 参考

- [Perfare/Il2CppDumper（GitHub）](https://github.com/Perfare/Il2CppDumper)：script.json / DummyDll 输出与 IDA/Ghidra/Binary Ninja 脚本生成机制
- [AssetRipper（GitHub）](https://github.com/AssetRipper/AssetRipper)：shader 导出模式与 Dummy Shaders 局限
- [Ghidra](https://ghidra-sre.org/)：反编译器 API 与脚本扩展（DecompInterface / FlowOverride）
