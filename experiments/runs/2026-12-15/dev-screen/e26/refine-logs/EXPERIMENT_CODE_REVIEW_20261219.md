# E26 部署复核

run_20261219_c9049f49。2026 年 12 月 19 日。ARIS experiment-bridge 同系列独立上下文暂定复核。范围为部署条件、隔离、执行与计费。两次审查均在服务器自检和候选实测前完成。

首轮暂缓。修正复制分段及补丁应用前的截止检查，保存自检异常记录，补记两臂之间中断并要求人工复核。准备超时使该项判据失败，未发生的检出不计入检出次数。核验扫描本身可能晚于截止时间返回，所有耗时仍保留。

第二轮通过静态检查，准许部署自检。已在本地用虚构记录检查整批核算、标签差异、保留失败和预算缺失。另用模拟检出和测试函数检查正常路径、准备超时和检出后超时均符合预期。四个项目实际隔离自检另行留存。该复核不涉及实验效果。

|程序|SHA-256|
|---|---|
|replicas.py|e78613e687f4577726a464b7ef35041bd76b76f3f321eadfc26b09234672cffa|
|check.py|2a6bfee641b36f17d2a53e248cdb26a45eeeeff31527fd5b7cb210ce83888bed|
|launch.sh|f8a2a695ba4c4504c4ef6d4fa829e32725230c58d11bda2344659b5db2531ee2|

[首轮意见](../.aris/traces/experiment-bridge/2026-12-19_run01/001-round-1-review.response.md) · [第二轮意见](../.aris/traces/experiment-bridge/2026-12-19_run01/002-round-2-review.response.md)
