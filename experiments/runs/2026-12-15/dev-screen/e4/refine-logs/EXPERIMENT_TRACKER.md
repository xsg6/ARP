# E4 进度

|环节|结果|记录|
|---|---|---|
|M0|合成触发、超时、通过和空池自检通过|run-public.log|
|M1|64 份拟合结果，封存全部条件分支|lock.json、sealed.json|
|M2|四种方法、两档预算，按预登记停用|run.json、summary.json|
|M3|修复复算程序变量重名后，服务器和本机均通过 1 120 行回放复算|verify.py、run-public.log|

运行使用单进程标准库，未占用 GPU。
