# E27 · 计数勘误与异常明细

[原始汇总](summary.json)和[封存程序](check.py)保留原字节。以下勘误来自独立读取各候选阶段、退出码和终态。各项费用均原样计入，未删池、补跑或重新判定超时项。

## 同一次超时被两个计数器记录

DeepSeek 的 R 在 JacksonCore-3 原编号 3 上只出现一次相关测试超时。[原始第 097 池 R 记录](jobs/097_R.json)中只对应一行。原程序先累加终态名称 probe_timeout，再把阶段前缀 probe_ 与状态 timeout 拼接，两次使用同一键。因此原汇总 summary.deepseek.methods.R.counts.probe_timeout 为 2，该池行内的 counts 同样为 2。按唯一的来源、缺陷、臂和候选编号，R 实际超时 **1 次**。复算文件 results.deepseek.methods.R.terminal.probe_timeout 为 1。两次计数没有重复执行或重复计时，不改变时间、通过集合、预算或预登记判定。

## 五次实际超时

|来源与候选|条件|超时阶段|自本项启动至结果返回（秒）|逐项记录|
|---|---|---|---:|---|
|Qwen JacksonCore-8 编号 6|B1|检出|186.331|[记录](jobs/062_B1.json)|
|DeepSeek JacksonCore-3 编号 3|B1|全测|180.006|[记录](jobs/097_B1.json)|
|DeepSeek JacksonCore-3 编号 3|B0|全测|180.003|[记录](jobs/097_B0.json)|
|DeepSeek JacksonCore-3 编号 3|M0|全测|180.002|[记录](jobs/097_M0.json)|
|DeepSeek JacksonCore-3 编号 3|R|相关测试|180.003|[记录](jobs/097_R.json)|

单候选上限为 180 秒。这里的墙钟计至控制程序收到结果，包括超时信号后的退出等待，清理另计。Qwen 的 JacksonCore-8 编号 6 在 B1 只执行了检出，其余八臂均通过全测，正确性未知。该次检出返回耗时 186.33 秒。日志只定位到检出阶段，无法确定底层延迟原因。

DeepSeek 的 JacksonCore-3 编号 3 在 B0、B1、M0 全测超时，在 R 相关测试超时，在 B2、B3、P、A、M3 的第一个触发测试失败。B0 未返回确认失败，逐项对应条件不成立。终态不一致与超时诊断可能指向同一候选，不能把问题标签逐个当作异常事件。

预算字段 completed 按结果返回时刻计数，包括超时终态。五次超时均在相应池的 600 秒前缀内返回，均未在 180 秒前缀内返回。超时不会记作通过、已知正确或已确认测试失败。单次候选超时和执行进程意外中断分开记录。本次未发生整臂中断。
