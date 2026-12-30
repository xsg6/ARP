# G297　两个仓库级 Java 基准中，有多少任务未命中已有基准的项目名

2026 年 12 月 30 日 · 第三章 C3-09 · [核对前登记](G297_PLAN.md) · [计数、版本及文件摘要](G297_VERIFIED.json)

**Multi-SWE-bench 有 52 条 Java 任务未命中旧基准的项目名，SWE-bench Multilingual 有 34 条。** 两组分别来自 4 个和 5 个仓库。第一组中 38 条来自 Logstash，占该组的 73.08%。第二组中 17 条来自 Lombok，占该组的 50.00%。后续评估需要同时考虑任务数量和项目集中程度。

本轮将两个来源中的全部 Java 记录保留在各自分母中。这里的“未命中”只表示与 Defects4J、GitBug-Java 和 Bears 的登记名称未匹配。尚未对这些任务开展缺陷复现、补丁生成或正确性判定。本次新增可用于独立排名检验的缺陷为 0。

![分来源的全部项目及任务数](G297_FIGURE.svg)

## 一　名册范围

| 来源 | 仓库 | Java 任务 | 身份字段齐全 | 最大项目任务数 | 最大项目占比 | 未命中仓库 | 未命中任务 | 未命中占比 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Multi-SWE-bench | 9 | 128 | 128 | 42 | 32.81% | 4 | 52 | 40.63% |
| SWE-bench Multilingual | 6 | 43 | 43 | 17 | 39.53% | 5 | 34 | 79.07% |

- M 为 [Multi-SWE-bench](https://huggingface.co/datasets/ByteDance-Seed/Multi-SWE-bench/tree/56ff018c04a38e27ada1e9d0a6d5839a51f88f0d/java)。固定版本 Java 目录 9 份 JSONL 全部纳入，合计 128 条非空记录。记录中的组织及仓库名与源文件一致。只投影组织、仓库、拉取请求号和起点提交，按字段边界跳过无关值。
- S 为 [SWE-bench Multilingual](https://huggingface.co/datasets/SWE-bench/SWE-bench_Multilingual/tree/846e647b9f33c0b51b739d005d13d85493c9af09)。按[官方语言表](https://www.swebench.com/multilingual)确定 6 个 Java 仓库及任务数。在唯一分区的 300 条记录中按仓库取 43 条 Java 记录，其余 257 条只计数量。投影 repo、instance_id、base_commit 三列，逐仓库与官方总表一致。这里的 Java 指基准的语言归类，尚未确认每项修改的实际语言和范围。

## 二　按项目名称核对

组织和仓库全名统一为小写。Defects4J 使用 [17 个登记项目](G256_RESULTS.md)，GitBug-Java 使用[全部 199 个修复](../../2026-12-24/aris-priority/gitbug.csv)对应的 55 个仓库。Bears 使用[两份固定分支名册](../../2026-12-24/aris-priority/BEARS_SCOPE.md)，2019 年版 251 个分支有 72 个名称前缀，当前版 118 个分支有 39 个。匹配前去除末尾两个构建号及明确的兼容后缀，再将待核仓库的组织名和仓库名用连字符连接。此法仍可能混淆原名中已有的连字符。

| 名称关系 | M 仓库 | M 任务 | S 仓库 | S 任务 |
|---|---:|---:|---:|---:|
| 与 Defects4J 同名 | 5 | 76 | 1 | 9 |
| 与 GitBug-Java 同名 | 0 | 0 | 0 | 0 |
| 与 Bears 2019 年版同名 | 1 | 42 | 0 | 0 |
| 与 Bears 当前版同名 | 1 | 42 | 0 | 0 |
| 以上各类并集 | 5 | 76 | 1 | 9 |
| 第一层归入 Defects4J | 5 | 76 | 1 | 9 |
| 其余归入 GitBug-Java | 0 | 0 | 0 | 0 |
| 再归入 Bears 任一版 | 0 | 0 | 0 | 0 |
| 均未命中 | 4 | 52 | 5 | 34 |
| 两套新来源共用的仓库 | 1 | 5 | 1 | 9 |

前四行允许重叠。M 中的 jackson-databind 同时与 Defects4J 和 Bears 两版名册匹配，涉及 42 条任务。分层时优先归到 Defects4J，因此后两层没有再增加任务。最后一行单列两个新来源间的关系，不参与求和。

| 来源 | 仓库全名 | 任务 | 字段齐全 | Defects4J | GitBug-Java | Bears 旧版 | Bears 当前版 | M 与 S 共用 |
|---|---|---:|---:|---|---|---|---|---|
| M | alibaba/fastjson2 | 6 | 6 | 否 | 否 | 否 | 否 | 否 |
| M | apache/dubbo | 3 | 3 | 否 | 否 | 否 | 否 | 否 |
| M | elastic/logstash | 38 | 38 | 否 | 否 | 否 | 否 | 否 |
| M | fasterxml/jackson-core | 18 | 18 | 是 | 否 | 否 | 否 | 否 |
| M | fasterxml/jackson-databind | 42 | 42 | 是 | 否 | 是 | 是 | 否 |
| M | fasterxml/jackson-dataformat-xml | 5 | 5 | 是 | 否 | 否 | 否 | 否 |
| M | google/gson | 5 | 5 | 是 | 否 | 否 | 否 | 是 |
| M | googlecontainertools/jib | 5 | 5 | 否 | 否 | 否 | 否 | 否 |
| M | mockito/mockito | 6 | 6 | 是 | 否 | 否 | 否 | 否 |
| S | apache/druid | 5 | 5 | 否 | 否 | 否 | 否 | 否 |
| S | apache/lucene | 9 | 9 | 否 | 否 | 否 | 否 | 否 |
| S | google/gson | 9 | 9 | 是 | 否 | 否 | 否 | 是 |
| S | javaparser/javaparser | 2 | 2 | 否 | 否 | 否 | 否 | 否 |
| S | projectlombok/lombok | 17 | 17 | 否 | 否 | 否 | 否 | 否 |
| S | reactivex/rxjava | 1 | 1 | 否 | 否 | 否 | 否 | 否 |

两套名册共有 14 个不同仓库名。其中 9 个未命中旧项目名，另外 5 个与旧项目同名。两个来源间只有 google/gson 同名。它在 M 和 S 中分别占 5 条和 9 条，均已在 Defects4J 同名层中计入。

## 三　记录与提交是否重复

| 来源 | 比较键 | 有效记录 | 不同键 | 出现多次的键 | 涉及记录 | 重复出现次数 |
|---|---|---:|---:|---:|---:|---:|
| M | 仓库及编号 | 128 | 128 | 0 | 0 | 0 |
| M | 仓库及起始提交 | 128 | 127 | 1 | 2 | 1 |
| S | 仓库及编号 | 43 | 43 | 0 | 0 | 0 |
| S | 仓库及起始提交 | 43 | 43 | 0 | 0 | 0 |

M 的编号来自 number，S 取 [instance_id 末尾的编号](https://huggingface.co/datasets/SWE-bench/SWE-bench_Multilingual/blob/846e647b9f33c0b51b739d005d13d85493c9af09/README.md)，并核对前缀对应完整仓库名。起始提交采用 40 位十六进制 Git 标识。重复出现次数等于有效记录数减去不同键数。M 中两条不同编号的记录共用同一仓库及起始提交。

两个来源间按“仓库与编号”匹配到 1 对，按“仓库与起始提交”也匹配到 1 对。两种匹配各自计数，不相加，也不据此合并缺陷。现有汇总没有记录两种键同时匹配的情况，因此仅凭这两项计数无法判断是否为同一对记录。不同编号可能指向相同起点，同一代码起点也可以对应不同问题。

## 四　材料核验及研究用途

10 个文件合计 28,259,932 字节。先核文件路径、字节数及上游公布的 Git 文件对象标识或 LFS 内容摘要，再投影身份字段。9 份 JSONL 采用两套边界读取逻辑，列式文件使用同一 PyArrow 27.0.0 的整列和分批读取。每项投影均相符。无空行、无法归类的仓库、身份字段不全或投影失败。项目归属、重复数与跨来源交集分别由集合运算和关系查询复算，结果一致。文件计时仅记录取得和投影的耗时。

[Multi-SWE-bench 的说明](https://huggingface.co/datasets/ByteDance-Seed/Multi-SWE-bench/blob/56ff018c04a38e27ada1e9d0a6d5839a51f88f0d/README.md)将 CC0 声明限定于发布方拥有的相关权利，另列上游项目许可要求。[SWE-bench Multilingual 的说明](https://huggingface.co/datasets/SWE-bench/SWE-bench_Multilingual/blob/846e647b9f33c0b51b739d005d13d85493c9af09/README.md)标注 MIT。本轮只发布项目级计数、公开文件核验摘要和核查方法。

下一步按[独立登记的仓库编号与提交核查](G298_PLAN.md)追踪改名、分叉和起始提交重合。判断能否用于第三章还需要核实缺陷版本、定位权限、提示长度、生成预算、验证环境和独立正确性依据。两个基准提供的是仓库级问题，不能直接把现成任务数换算成含已知正确候选的缺陷数。
