# 第四章 E22　触发反馈与语义分数的离线可行性检验

**本轮已完成。** 采用相同语法预检时，根据历史触发结果和多位置语义分决定是否跳过触发测试，在两组开发记录中均增加了总费用。该策略不进入新的实测。E21 的固定双预检结论保留。

- [预登记](PLAN.md)说明原假设、六种策略及停止条件。[执行记录](refine-logs/EXPERIMENT_TRACKER.md)列出预登记和运行时间。
- [试验结果](RESULTS.md)区分实测输入、拼接估计和借助未来信息的理论参考。[决策文件](schedule.json)记录匿名分组和每一步实际选路，[汇总](summary.json)记录逐池费用、触发结果、预算和逐一删除分析。
- [代码复核](refine-logs/EXPERIMENT_CODE_REVIEW.md)与[结果复核](review-stage/AUTO_REVIEW.md)属于同系列独立上下文暂定评审。[文件清单](MANIFEST.md)列出归档摘要。

本轮使用 E1 的两份冻结分数和 E21 的已完成记录。验证器仅需 Python 标准库。运行 `python -B verify.py` 核对现有文件。在原服务器上可用 `bash launch.sh check` 从冻结记录重新推导决策、计算估计值并与已保存字节比对。运行入口读取原环境脚本与 E21 的核号文件，主验证逻辑不依赖 GPU。
