# E31　候选生成质量、错误构成与验证节时

开发研究的主判据未通过。控制候选数、项目和生成器与档位组合后，编译失败占比每高 10 个百分点，整批节约时间的估计差为 +0.12 秒，95% 区间为 [−1.48, 1.69]。仅对已有记录作二次分析。

- [结果与解释](RESULTS.md) · [区间图](associations.svg) · [逐池表](pools.csv) · [四项研究汇总](SYNTHESIS.md)
- [预登记](PLAN.md) · [输入摘要](lock.json) · [代码封存](seal.json) · [执行记录](refine-logs/EXPERIMENT_TRACKER.md)
- [统计程序](analyze.py) · [原始分析输出](summary.json) · [独立复算](verify.py) · [核验结果](audit.json) · [绘图与报告](present.py)
- [部署复核](refine-logs/EXPERIMENT_CODE_REVIEW.md) · [结项复核](review-stage/AUTO_REVIEW.md) · [归档清单](MANIFEST.md)

## 复核

保留同层 E1、E27、E28 冻结材料。服务器使用 Python 3.12.3、NumPy 2.2.6，在固定单核、低优先级和空闲 I/O 环境运行。脚本关闭 GPU 可见性并限制数值库线程。原分析脚本精确检查封存结果，不同数值库的最末位可能有差异。其他平台优先用独立复算脚本核对，它直接对照原始计时并容许 1e−7 以内的浮点误差。

```sh
python -B analyze.py smoke
python -B verify.py
python -B present.py
```

独立复算从 758 份不同的匿名计时文件恢复配对，按 E1 原始分类及生成序号核对 420 行，改用不同的对照类别、中心化的候选数和含解释量的直接加权最小二乘拟合，核对 20 个系数及 12 个重采样区间。原分析使用控制项残差回归。

逐池表中的 b0_ns、b3_ns 为纳秒，saved、fee 为秒。fraction 开头的列为比例，空白为分母无定义。e1 开头的列来自冻结的早期分类，current_pass、known、unknown、wrong 来自配对验证中通过项与既有标签的核对。
