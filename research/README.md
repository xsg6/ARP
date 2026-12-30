# 自动程序修复研究交接

**当前任务 · 2026-12-31**　[第三章编译反馈筛选预实验（从这里开始）](pilots/compile-feedback-679/README.md)

给实验机上的 Codex：在 `xsg6/ARP` 的 `thesis-experiments-20261204` 分支，先检查本机是否已有进度，再按入口中的命令和[执行协议](pilots/compile-feedback-679/PROTOCOL.md)实施。分支上已归档实验计划、匿名样本和历史耗时复算。尚无新方法的同因命中数、误拦数和实测净节时。

1. 核验原始补丁与编译诊断，报告 679 条中有多少能在更早的不同修改中找到同一失败条件，能否低成本确认该条件仍成立。
2. 先测全量、增量缓存和仅按修改内容选规则的静态检查，再和反馈方法比较。使用同一批候选、相同顺序和等价的检查能力，核查每条误拦。
3. 提交匿名结果、复现代码、输入摘要和结论，回传提交号与路径。保留论文正文、旧实验和在跑队列。不要把回放估算或假设值写成实测结果。

| 需要了解什么 | 入口 |
| --- | --- |
| 先运行哪些命令，如何防止提前读到答案 | [预实验入口](pilots/compile-feedback-679/README.md) |
| 前人做到哪一步，反馈的增量如何验证 | [研究方向与文献对照](pilots/compile-feedback-679/DIRECTION.md) |
| 如何恢复数据、定义各组、计时和交付 | [执行协议](pilots/compile-feedback-679/PROTOCOL.md) |
| 怎样测算首次失败的代价 | [交互报告](pilots/compile-feedback-679/literature-and-cost.html)（下载后用浏览器打开） · [历史复算脚本](pilots/compile-feedback-679/cost_audit.py) |
