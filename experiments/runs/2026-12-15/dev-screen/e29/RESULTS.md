# E29　传统 APR 候选资料的可比性

2026 年 12 月 23 日 16 时 38 分 37 秒（北京时间）完成元数据审查。按 [预登记](PLAN.md) 核查 6 组资料，**能够确认符合全部条件的工具、缺陷与预算配对为 0**。这表示目前材料不足。各工具的生成量和失败率没有据此赋零，未计算跨方法差异。

## 核查结果

✓ 表示本项有支持，× 表示所查材料与本项不符，? 表示证据不足。完整理由见 [逐项记录](sources.json)，[输入索引](inventory.json) 保存材料标识与摘要。每行审查一种材料用途，同一研究可能涵盖多个工具。

|资料|传统生成|缺陷匹配|定位匹配|尝试与顺序|完整前缀|同口径验证|
|---|---|---|---|---|---|---|
|A　[E27 失败测试优先](../e27/PLAN.md)|×|✓|✓|×|×|✓|
|B　公开补丁标注索引|×|?|?|×|×|?|
|C　[BenchmarkingAPR](https://github.com/mutrepair/BenchmarkingAPR)|✓|?|?|?|?|?|
|D　[GreyboxAPR 的候选空间](https://github.com/UNIST-LOFT/GreyboxAPR/blob/main/README_ASE24_detailed.md)|?|?|?|?|?|?|
|E　[APRStudy](https://github.com/Kui-Liu/APRStudy)|?|?|?|×|×|?|
|F　[PraPR](https://github.com/prapr/prapr)|✓|?|?|?|?|×|

本项目 E27 的 A 臂使用 LLM 生成的补丁，适配了 ASTOR 的失败测试优先规则。标注库按 E1 的 70 个编号求交，主表重合 0 行，扩展表重合 52 行，涉及 Codec 15 个、Csv 15 个、JacksonCore 22 个。全部来自 Defects4J 2.0.0，标注为正确，工具栏均为 N/A。没有从标注库提取补丁或引入新标签。

## 最有希望的后续资料

[BenchmarkingAPR 单行缺陷表](https://github.com/mutrepair/BenchmarkingAPR/blob/main/d4j_scripts/resources/single_line_bug_list.txt) 共有 140 个编号。转为统一的项目名和缺陷号后，19 个与本研究重合，其中 Codec 9 个、Csv 5 个、Gson 2 个、JacksonCore 3 个。该数目是编号交集，各工具是否对这些缺陷生成过完整清单尚未核验。

[原论文第 3.2 节](https://yicheng-ouyang.github.io/files/BenchmarkAPR.pdf#page=4) 对传统工具采用已知缺陷位置和最长五小时的穷举设置。[TBar 生成入口](https://github.com/mutrepair/BenchmarkingAPR/blob/main/tools/TBar/runTbarOnMutBenchD4j.py) 会检查补丁信息文件。[Zenodo 归档索引](https://zenodo.org/records/7814630) 确有 Defects4J 原始项目的补丁压缩包和编译日志。网页读取失败后已从公开元数据接口核实文件名与大小。此次仅核验索引，没有下载、解压或验证原始补丁。五小时上限本身不能还原前 10、20 或 50 次尝试。补丁文件编号是否连续对应未过滤尝试、重复项是否保留、定位区间与源版本是否一致，仍需逐缺陷证据。[原项目验证流程](https://github.com/mutrepair/BenchmarkingAPR/blob/main/validation/README.md) 使用 UniAPR，不能直接合并两边的失败标签。

如后续取得可核验日志，优先核对上述 19 个编号涉及的所有 TBar 与 SimFix 清单，保留未命中、空池、重复、无效和超时记录。须将原始尝试序号对应到每个修改，在同一源码版本上核验文件与区域，再按预登记预算和 E28 标准流程统一处理。由当前资料无法判断两类生成器的错误构成有无差异。

## 检索范围与局限

只读核对本项目已有开发方法和公开资料索引。公开检索围绕 Defects4J 2.0、TBar、SimFix、PraPR、SimAPR、完整候选空间、编译失败和生成顺序。仅将表中六组材料纳入本次判定。GreyboxAPR 说明了构造空间及搜索的过程，现有说明未建立同一尝试预算与修改区域的映射。APRStudy 收录的正确或通过测试的补丁及计数不能恢复所有失败项。PraPR 在字节码层变异，缺少对应的源码编译阶段。

本次没有运行新的候选生成和验证，未读取独立结果或调整原协议。证据缺口仅限于此次审查范围。E28 仍然只能说明已测两种 LLM 上的开发现象。

## 来源版本与复核

[BenchmarkingAPR 固定版本](https://github.com/mutrepair/BenchmarkingAPR/tree/b6cbf39373ff6133e160007014f6e42c285d2368/tools)提供 TBar 和 SimFix 的生成入口。[PraPR 固定版本](https://github.com/prapr/prapr/blob/43c87c45c3a66005abc7f1a706e29931155974aa/README.md)列出 2.0.2 的配置示例。上述版本用于识别工具，不能证明某个已有补丁由该版本产生。GreyboxAPR 与 APRStudy 的材料版本已记录，但对应生成器版本的证据不足。初次审阅后将这两行首项改为未核实，初版保留在 refine-logs。资格标准、目标清单、零个可确认配对及效应留空均未改变。
