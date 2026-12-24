# 两个缺陷的特定接口补测登记

2026 年 12 月 24 日。沿用[补证协议](PLAN.md)、[上轮边界检查](BOUNDARY_RESULTS.md)及[前轮隔离记录](JACKSON58_ISOLATED_RESULTS.md)。在仍缺外部和内部区分证据的 10 份修改中，本批检查两个各有两份修改且允许接口对照的缺陷，按 JacksonDatabind-83、Jsoup-24 的次序处理原盲号全集。JacksonDatabind-93 的两条原跳过记录保持不变。其余四个缺陷各一条继续保留。只依据触发条件和接口约定确定输入，不看候选排名、工具、生成来源或表现。

## 问题与输入

- [JacksonDatabind-83 上游问题](https://github.com/FasterXML/jackson-databind/issues/1629)的触发用例 testWeirdStringHandling 同时涉及 UUID 转换及已注册的异常处理器。既有 UUID 输入未注册处理器，另一次注册处理器的对象为整数。此次使用[相应版本的处理器接口](https://github.com/FasterXML/jackson-databind/blob/9a083ad56b20711eab368a7818fb079a870feb93/src/main/java/com/fasterxml/jackson/databind/deser/DeserializationProblemHandler.java)。每项新建映射器。编号 1 至 8 为错误格式搭配固定替代 UUID，9 和 10 为错误格式搭配空返回，均要求只触发一次且目标类型及字符串正确。11 和 12 由处理器声明无法处理，保留其异常或返回，预先排除出比较。13 至 16 为两个有效 UUID、JSON 空值和使用空返回处理器的有效 UUID，均要求处理器不被调用。
- [Jsoup-24 上游问题](https://github.com/jhy/jsoup/issues/115)及 handlesQuotesInCommentsInScripts 指向脚本注释内的结束标签片段。前次使用引号和注释，未系统覆盖紧接在片段后的字符。按 [HTML 对转义脚本结束标签的解析规则](https://html.spec.whatwg.org/multipage/parsing.html#script-data-escaped-end-tag-name-state)，本轮 1 至 12 为不同大小写、长度及尾随字符的非闭合片段，13 至 16 为单独引号、非字母开头或普通文本等对照。用[片段解析接口](https://github.com/jhy/jsoup/blob/04b8921d4dcab019b02588620d953c4f19d43a58/src/main/java/org/jsoup/Jsoup.java)解析内存中的被动字符串，核对脚本元素数量、完整数据及后续 span 文本。无浏览器及脚本执行。

## 执行与判据

每个缺陷 16 项输入，两份修改加原版、同法重编原版、参考修复共五个版本。每个版本在两个独立 JVM 中各运行整组一次，共 20 次计划进程调用、320 项计划输入观测。沿用已封存 trial2.py 的隔离检出、覆盖编译与同一套 classpath。CPU 35、nice 19、空闲 I/O、隐藏 GPU、Java 8，单次运行 40 秒、堆上限 768 MiB。守候原计时保护窗，按完整缺陷原子写入，已写结果不可替换。

1. 每个版本两次均须完整稳定。原版和同法重编版必须一致。按[封存输入程序](focused_inputs.py)逐项核对，参考返回必须正常且符合预先列出的期望值。参考异常、偏离预期、非比较项、进程失败及不可用版本留在分母中。
2. 满足上述条件并能区分原版与参考的输入称为区分输入。每份修改须完整稳定且存在至少一个该类输入才算补足外部行为证据。对所有可用输入分别统计区分输入与其他输入中的候选差异。按原盲号汇总，任何多次命中只计一份。已有 27 份线索按编号去重。无差异不推断等价，异常不自动定错，不新增正确标签。
3. 仅在两项记录和封存核验完成后复算，另存两套原顺序观测。原 219 条记录、209 份修改、此前 181 份外部证据、18 份仅内部观察均分别保留。两项同源补测属探索性分析，不合并入原显著性检验。只归档匿名统计、执行和核查脚本。
