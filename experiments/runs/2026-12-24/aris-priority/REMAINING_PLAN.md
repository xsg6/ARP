# 四个缺陷的接口补测登记

2026 年 12 月 24 日。[前轮结果](FOCUSED_RESULTS.md)核实 219 条记录对应 209 份修改，185 份有可区分的外部观察或有效触发变体，18 份仅有内部观察，另 6 份仍缺两类证据。按[原跳过规则](CONTROLS.md)保留 JacksonDatabind-93 的 2 份。本批对其余 4 个缺陷各 1 份修改全部补测。触发测试用于设计行为检查，不向评分器或生成器提供信息。

## 输入和预期

每个缺陷 12 项，具体顺序和预期由[输入程序](remaining_inputs.py)固定。仅访问受控的内存数据。按下列次序执行，无浏览器、网络输入或外部 XML 资源。

1. [Compress-31](https://github.com/apache/commons-compress/blob/f8bf45444c49053a92f6f560c5008d5ac43aa27f/src/main/java/org/apache/commons/compress/archivers/tar/TarUtils.java) 对照 [COMPRESS-301](https://issues.apache.org/jira/browse/COMPRESS-301) 的八进制字段解析。此前主要覆盖尾部填充。本批 1 至 8 在数字和非填充字符之间放入零字节，9 至 12 只有合法填充。预期前者由解析器以 IllegalArgumentException 拒绝，后者按八进制返回。为区别业务预期拒绝与实验失败，专门把该异常编码为 rejected。其他异常按失败保留。另以正常数字返回为限单列覆盖，明确依赖异常判据的结果。
2. [Compress-34](https://github.com/apache/commons-compress/blob/e6e24766377e705e89358fb9cf6253e2e9e645db/src/main/java/org/apache/commons/compress/archivers/zip/X7875_NewUnix.java) 对应 testParseReparse。此前检查字节内容和 ID。本次在 12 对 ID 下重建本地字段，直接比较中央目录声明长度和字节数，检查两者是否均为零、本地长度与字节数是否一致、两个 ID 是否保持。
3. [JxPath-12](https://github.com/apache/commons-jxpath/blob/d52074012200f55cbd3635591b914e2c1b19674f/src/java/org/apache/commons/jxpath/ri/model/dom/DOMNodePointer.java) 对应 testElementDOM。对无命名空间感知且仅外部注册、无命名空间感知但文档也声明、具有命名空间感知且文档声明三种条件各作四项查询。限定固定字面 XML，检查两个元素及两个属性的值。
4. [JxPath-20](https://github.com/apache/commons-jxpath/blob/820a69d81b3b5d33f4a2b2cd9f153450f7535452/src/java/org/apache/commons/jxpath/ri/compiler/CoreOperationRelationalExpression.java) 对应 testComplexOperationWithVariables。此前第三个变量是数组。本次三个变量均为单个整数，固定为 2、3、6，比较加法、乘法值与单个变量，检查左右互换、相等边界和常量对照。预期取普通整数比较的布尔值。

## 数据与判据

每个缺陷对原版、参考修复、同法重编原版及该份修改各启动两个 JVM，每次完整执行 12 项。计划 32 次进程调用、384 项输入观测。每个缺陷独立临时检出，使用 trial2.py 的编译、类路径和重复检查。CPU 35、nice 19、空闲 I/O、隐藏 GPU。Java 8，单次运行限 40 秒、堆限 768 MiB，沿用原资源保护窗，按缺陷完整写入，不覆盖已有记录。

两次完整稳定且原版和重编原版一致后，逐项检查参考输出是否符合预定接口预期。未满足预期、未捕获异常和运行失败均保留，排除出有效比较。两版可区分且该候选测量完整时才计入新增区分证据。将可区分输入和相同返回的对照输入分列，任一有效输入上出现候选差异均登记盲号，跨轮去重，不自动分配标签。Compress-31 若仅依赖预期拒绝则单独标明，与旧口径分别统计。独立复核逐项输出及顺序后，另存两套观察，原标签和主检验不变。
