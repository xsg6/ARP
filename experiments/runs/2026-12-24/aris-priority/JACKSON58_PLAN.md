# JacksonDatabind-58 的属性处理与接口行为补证登记

2026 年 12 月 24 日。前次[逐输入诊断](CLI_RESULTS.md)结束后，209 份不同修改中尚有 28 份缺少可区分两版本的对照。18 份来自同一缺陷 JacksonDatabind-58，全部纳入，保留原 219 条分配记录。按缺陷和证据缺口选取，不依据得分、模型、先后次序或候选输出。实验只用于盲审补证，不调整排序器、标签或主检验。

## 触发条件与检查目的

原 [Jackson 问题 877](https://github.com/FasterXML/jackson-databind/issues/877) 记录了构建异常对象时处理 cause 属性出现的兼容问题。[上游回归测试](https://github.com/FasterXML/jackson-databind/blob/b2ccdee0fdc52cd46577a90cb50dc011d6d681bf/src/test/java/com/fasterxml/jackson/databind/misc/AccessFixTest.java)使用 IOException、空对象输入和关闭公共成员访问覆盖的映射器。前两轮分别设置字段可见性与忽略属性注解，没有覆盖同一条属性构建路径。本次在 Defects4J 原缺陷版本上覆盖编译原登记区域。上游同一次提交涉及多处文件，不能把上游整体版本等同于该基准的单区域参考修复。

按 [BeanDeserializerModifier 的公开扩展接口](https://github.com/FasterXML/jackson-databind/blob/b2ccdee0fdc52cd46577a90cb50dc011d6d681bf/src/main/java/com/fasterxml/jackson/databind/deser/BeanDeserializerModifier.java#L52-L66)，只旁观属性定义并原样返回列表。以 [Java 8 的 isAccessible](https://docs.oracle.com/javase/8/docs/api/java/lang/reflect/AccessibleObject.html#isAccessible--) 记录同一个成员对象在处理前后的标志。该标志不说明是否实际读写过字段。检查程序不读取字段内容，不设置访问标志，不安装或替换安全管理器。原运行平台的权限限制未在此重建。对照禁用观察器的独立调用，检查外部返回是否相同。

## 样本和判据

- 固定 8 项异常对象输入。IOException 与 IllegalArgumentException 各使用空对象、消息、空原因和带消息的嵌套原因。只观察最外层对象。根据 [Throwable 接口](https://docs.oracle.com/javase/8/docs/api/java/lang/Throwable.html)记录异常类型、消息及原因。每项分别以普通和旁观模式在新的映射器中运行。
- 固定 6 项普通对象对照。覆盖同名 cause 字段、异名 note 字段及公开 setter，分别给出非空与空值，使用公开 getter 取回结果。候选若对所有字段或所有同名属性一律处理，可能影响普通对象。仅比较可观察的返回与异常，不将实现方式相同作为正确性要求。
- 原缺陷、按候选方式重编的原缺陷、参考修复和 18 份修改共 21 个版本。各执行两次，每次用一个新的 JVM 完成 14 项输入，各输入的两种模式使用各自的映射器。单次堆上限 768 MiB，限时 40 秒。所有输入均保留。脚本在独立临时检出目录运行，沿用 CPU 35、nice 19、空闲 I/O、隐藏 GPU 与保护窗。禁止修改原实验。
- 两次整组观测必须稳定，原缺陷与重编原缺陷相同。未稳定、探针异常、观察器改变公共结果、无属性记录和参考异常分别列出。接口比较使用参考正常返回的输入，普通模式与旁观模式必须一致。按原缺陷和参考不同、相同两类分列。参考不能正常返回的输入只记异常，不参与差异判定。每份修改在有效输入中与参考不一致时仅登记差异线索，按盲号与既有 23 份去重。
- 机制比较只用原缺陷、重编版与参考的公开结果相同且均正常、两边都能唯一定位字段、处理前标志相同且处理后标志不同的异常输入。对候选区分标志同参考、同原版、其他轨迹及无法观察。仅当至少一项输入满足上述条件且候选在全部有效项均能稳定观察时才记为机制覆盖。缺失标志不能当成同参考，更不能判为错误。机制覆盖与接口差异、已有行为证据、人工标签分别报告。
- 两套私有观测材料按原盲序另存，保留错误和不利项。检查只附观测与条件，不自动给出正确性判定。全部 18 份修改最多涉及 1 个缺陷。
