# G298　按仓库编号和基准提交核对两套 Java 名册

2026 年 12 月 30 日 · C3-09 · [G297 原名册登记](G297_PLAN.md)后追加。此时仅知道两个固定版本的目录、官方 Java 仓库名称、旧基准字段和既有结项记录。尚未读取这两套新名册的实例或仓库编号。固定以下版本、比较和解释规则。

## 研究问题和范围

完整仓库名可能随组织迁移而改变。起始代码版本相同的任务也可能对应不同问题。本次核对两个方面。一是按 GitHub 编号和可获得的上下游编号比较项目同源，二是检查新任务的完整起始提交是否也出现在已有 Java 基准的版本记录中。

[Multi-SWE-bench 固定 Java 目录](https://huggingface.co/datasets/ByteDance-Seed/Multi-SWE-bench/tree/56ff018c04a38e27ada1e9d0a6d5839a51f88f0d/java)有 9 个路径。[SWE-bench Multilingual 的固定版本](https://huggingface.co/datasets/SWE-bench/SWE-bench_Multilingual/tree/846e647b9f33c0b51b739d005d13d85493c9af09)按[官方语言表](https://www.swebench.com/multilingual)有 6 个 Java 项目。仓库名按小写去重后为 14 个，逐个登记如下。

- alibaba/fastjson2
- apache/druid
- apache/dubbo
- apache/lucene
- elastic/logstash
- fasterxml/jackson-core
- fasterxml/jackson-databind
- fasterxml/jackson-dataformat-xml
- google/gson
- googlecontainertools/jib
- javaparser/javaparser
- mockito/mockito
- projectlombok/lombok
- reactivex/rxjava

## 资料和检查顺序

1. 只接受 G297 双路核验通过的身份字段。逐实例保留两个来源的全体 Java 记录，分别报告，不跨来源合并。任一来源未闭合时，相关记录层结论保持待查。公开已知的仓库层核对仍可单独进行。
2. 限上列 14 个公开项目，先核当前完整名称、稳定编号、可见性与归档标志。GitHub 连接器未提供父仓库、根仓库和许可标识，按 [GitHub 公开仓库接口](https://docs.github.com/en/rest/repos/repos#get-a-repository)另核 fork、parent、source 和声明的 SPDX 标识。许可记录只对应查询时仓库的默认信息。只取公开仓库元数据，不请求代码、补丁、拉取请求、日志、测试或成绩。遇限额停止该途径，缺失、转移或两路冲突单列，禁止按同名自动补上编号。
3. 旧名册依次为 [Defects4J 2.0.1](https://github.com/rjust/defects4j/tree/a83e47921152721569cb95d6d7b91c4be277d940/framework/projects) 17 个项目的 835 个活跃缺陷、[GitBug-Java](../../2026-12-24/aris-priority/IDENTITY.md) 全部 199 个修复，以及 [Bears](../../2026-12-24/aris-priority/BEARS_REFS.md) 原版 251 个与其中的当前 118 个。只读旧的版本、项目与提交字段。GitBug-Java 55 个原项目中 54 个已有原仓库编号，另核 55 个镜像，保留缺失原编号。Bears 以作者提供的原仓库与上游编号为依据，分版报告，保留现状无法确认的情况。不得用缺失编号计作证实无交集。
4. 比较完整项目编号。另将来源编号及可得父、根编号组成集合，检查与旧集合及两个来源之间的交集。相同仓库和上游关系分列。缺失、别名和上游信息不全均保留。旧名册字段按冻结版本核实，不将当前查询回填至历史样本。
5. 检查每个新任务的完整 40 位十六进制起始提交，在旧基准各自的缺陷侧、修复侧或两侧是否出现。Defects4J 版本号非完整 Git 标识时单列，不做短串或数字近似。GitBug-Java 使用前序与修复提交，Bears 用[原项目缺陷构建和修复构建提交](../../2026-12-24/aris-priority/BEARS_COMMITS.md)。不使用合成分支末端代替原构建。同一提交的跨库命中也保留，并标记项目身份关系。按实例、项目和不同提交数分别汇总，保留分母及重复，采用直接集合和独立关系查询复算。
6. 仅读取受控目录已有的固定名册与 Git 元数据，不检出仓库。未作独立性认定。相同仓库不能直接判作相同缺陷，相同起点不能直接判作相同修复，未命中不能排除训练污染、复制或血缘关系。不得由此更换样本、阈值或检验。未复现与未判定项不转入 C3-10。
