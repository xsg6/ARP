# G141　判定字段补充说明

在[G141 的归档结构核对](G141_SCOPE.md)后，五份档案的输入及测试记录均已对齐。可评价的 830 个候选中，编译字段为真 19 条、缺失 811 条，测试字段为真 61 条、为假 769 条，另有 10 条执行记录全缺。本文按实际测试字段记录通过和未通过，不推断空编译字段的状态。缺少执行记录的 10 项整体保留未知。未通过测试的项不计为目标。通过测试且有作者文本或语法树匹配为自动正向。此处尚未计算任何排序结果。

[首轮程序](https://github.com/ASSERT-KTH/repairllama/blob/cb0ab37b3522d92a25d0b3c9a2a9bf6bc2e1059f/src/patch_analysis/manual_patch_analysis.py#L173-L199)跳过存在自动匹配的整池。其他池先按[原定双路凭据](G141_PLAN.md)核 text、编号和判定，再取相互一致的结论。已知一个原串的六处语义位置为一个肯定和五处未解决分歧。[仲裁程序](https://github.com/ASSERT-KTH/repairllama/blob/cb0ab37b3522d92a25d0b3c9a2a9bf6bc2e1059f/src/patch_analysis/manual_patch_analysis_martin.py#L220-L244)发现正向后停止。仅在两份首轮、合并分歧、终态确定项及其直接仲裁凭据逐一相符且无相反终态时，保留这个已解决判断。其余五处未解决不增加票数。另列从严处理，若同串仍有未解决分歧则整体未知。

GitBug-Java 单方法清单中，14 项来自 jhy/jsoup，与 Defects4J 的 Jsoup 同源。训练端固定排除完整 Jsoup 项目，另按原方案核查代码重合。该基准的项目规模不均衡，需并列各缺陷等权、各项目等权和逐一去掉项目的影响。
