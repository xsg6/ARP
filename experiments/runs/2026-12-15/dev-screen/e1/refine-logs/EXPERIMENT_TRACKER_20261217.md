# E1 进度

|环节|结果|证据|
|---|---|---|
|M0|边界自检通过|run.log|
|M1|70 个缺陷，两个生成器，分数和顺序已锁定|lock.json|
|M2|11 种方法，2 档预算，主方案停用|sealed.json、summary.json|
|M3|服务器与本机分别复算 3080 行通过|verify.py、run.log|

实际运行使用 Python 3.12.3，单进程 CPU。语义分与原计时直接复用，新增 GPU 用时为 0。
