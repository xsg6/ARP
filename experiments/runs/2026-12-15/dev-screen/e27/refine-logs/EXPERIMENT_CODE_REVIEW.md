# E27 部署复核

run_20261219_143ae849。ARIS experiment-bridge。2026 年 12 月 19 日。Codex 同系列独立上下文静态复核，暂定通过。范围为部署和验证判据，未评价方法效果。

首轮要求补齐两处记录。失败证据缺失或测试身份、数量不符时，退回全测并记录原因，相应主张不能通过异常检查。结束时重新核对原始触发及相关测试清单摘要，发生变化时标记受影响的比较。

第二轮通过。另在本地执行 [smoke.py](../smoke.py)，合成检查覆盖项目内轮转、九种执行路径、过期失败证据、测试身份、回退与预算损失判定。服务器还需核对四个开发项目的原版触发与相关测试。

|程序|SHA-256|
|---|---|
|trial.py|03d8b42e00998eecfdc6e0b042f033e4561dcccfefb3e145c886a9a763ed6fa5|
|check.py|ea5fd758ec408de84e1a87f5b51327b1eacd6867d4ffaca1d38b9d2ece791362|
|launch.sh|69e0689a347fef4a00e9027a3bb2214a583cbe6831b4c1714aa152ce98195abd|
|smoke.py|5f2135af1bdf762a69cd05dfc5fe1c5bf082abf306912592578ef0390abe90f4|

[首轮意见](../.aris/traces/experiment-bridge/2026-12-19_run01/001-round-1-review.response.md) · [次轮意见](../.aris/traces/experiment-bridge/2026-12-19_run01/002-round-2-review.response.md)
