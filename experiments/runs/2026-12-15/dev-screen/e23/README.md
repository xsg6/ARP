# E23　直接验证前缀与批量预检

第四章开发回放，run_20261219_6d9c6752。主方案在两来源的首次返回和累计用时上均落后于固定双预检，停止这项规则。

[结果与边界](RESULTS.md)　[预登记](PLAN.md)　[执行跟踪](refine-logs/EXPERIMENT_TRACKER.md)　[代码复核](refine-logs/EXPERIMENT_CODE_REVIEW.md)　[结果复核](review-stage/AUTO_REVIEW.md)　[产物清单](MANIFEST.md)

## 复核

将 e1、e21、e23 放在同一父目录下，保留原始 LF 字节。依赖仅为 Python 3.10 及以上版本的标准库和匿名开发数据。用 `python -B verify.py` 复核归档，用 `python -B replay.py sanity` 执行合成自检。禁止开启优化模式。

原服务器的 `bash launch.sh check` 还会在单核、低优先级、GPU 不可见的环境中重新计算并逐字节核对已封存文件。该入口依赖原环境初始化文件和 E21 本机核号记录。其他 Linux 主机可在 E23 目录用 `CUDA_VISIBLE_DEVICES='' taskset -c N nice -n 18 python -B replay.py check`，把 N 换成一个允许使用的空闲核。浮点实现差异可能影响逐字节比较，可用独立的 verify.py 复核数值。无须执行模型或原始补丁测试。

[输入和代码摘要](sealed.json) 固定程序与数据，E21 的 finished.json 逐项绑定 jobs 中的 B0、B3 路径。模型只在其他项目上拟合。[选路](schedule.json) 写盘后再计算[指标](summary.json)。归档保留每个空池、逐项时刻、各预算下命中的候选编号和删除检查。
