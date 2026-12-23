# E28　生成次数与多阶段验证成本

2026 年 12 月 23 日北京时间 15 时 48 分 44 秒完成。四个开发项目 70 个缺陷，两种生成器、246 个新配对、492 份匿名计时、4,080 次候选处理。10 次到 20 次的节时率增量，Qwen 为 10.40 个百分点，DeepSeek 为 5.60 个百分点。DeepSeek 标准流程全测超时一次，两来源联合判据未满足。完整清单通过与已知正确身份一致，首次等待多数变长。

- [实验设计](PLAN.md) · [结果和图表](RESULTS.md) · [逐池数据](pools.csv) · [独立复算](audit.json)
- [匿名输入](sealed.json) · [处理程序](run.py) · [汇总程序](report.py) · [原始测量](jobs/) · [完成标记](finished.json) · [日志](run.log) · [逐候选汇总](summary.json)
- [启动快照](README_START.md) · [启动清单](MANIFEST_START.md) · [进度](refine-logs/EXPERIMENT_TRACKER.md) · [代码复核](refine-logs/EXPERIMENT_CODE_REVIEW.md) · [结果复核](review-stage/AUTO_REVIEW.md) · [归档清单](MANIFEST.md)

## 离线复核

保留同层 E1、E27 和预登记依赖。使用 CPython 3.12，在本目录依次运行以下命令。程序核验既有文件，保留原始计时。

```sh
python -B report.py
python -B verify.py
python -B present.py
```

旧会话 50 次数据仅作历史参照。无 100 次同协议记录。匿名材料可核对前缀顺序、编号、复用关系、评分费和标签。原文一致性依赖服务器封存时的内容比对。独立确认仍缺合格新样本。
