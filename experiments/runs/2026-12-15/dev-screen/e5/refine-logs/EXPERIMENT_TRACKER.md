# E5 进度

|环节|结果|记录|
|---|---|---|
|M0|失败、通过、超时、预算边界自检通过|run.log|
|M1|锁定 2 773 个候选和所有分组|lock.json、sealed.json|
|M2|九种方法，两档预算和不限时档|run.json、summary.json|
|M3|3 780 行回放核对通过，另核验匿名输入分组|verify.py、input-check.log|

服务器单进程低优先级，未使用 GPU。
