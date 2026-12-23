# E30　候选生成规模与跨生成器的验证收益差

基于 E28 的开发记录，按同一缺陷配对。Qwen 减 DeepSeek 的节时率增幅差为 4.81 个百分点，95% 区间为 [−4.86, 14.38]。主区间跨零，同时存在一次 20 次档标准全测超时，稳定方向差的判据未通过。没有运行新生成、验证或独立测试。

- [结果表](RESULTS.md) · [配对区间图](paired.svg) · [420 条逐池记录](pairs.csv) · [统计量及分组](summary.json)
- [预登记](PLAN.md) · [冻结输入](lock.json) · [代码摘要](seal.json) · [执行记录](refine-logs/EXPERIMENT_TRACKER.md)
- [配对分析](paired.py) · [独立复算](verify.py) · [核查输出](audit.json) · [图表脚本](present.py)
- [代码复核](refine-logs/EXPERIMENT_CODE_REVIEW.md) · [结果复核](review-stage/AUTO_REVIEW.md) · [材料清单](MANIFEST.md)

## 复核方法

保留同层 E1、E27 和 E28 的冻结材料。使用 Python 3.12，在本目录运行以下命令。已存在的汇总和图表只作一致性核查。

```sh
python -B paired.py smoke
python -B paired.py
python -B verify.py
python -B present.py
```

核查脚本从两轮 758 份不同的匿名计时文件及 E1 标签还原各臂。以纳秒重组时间并重新抽样，核对 78 个区间、复用映射和两次跨会话的超时事件。逐池表中的 420 行对应 70 个缺陷 × 两种来源 × 三档尝试次数。数据包含复用和空池，不能当成 420 个独立观测。
