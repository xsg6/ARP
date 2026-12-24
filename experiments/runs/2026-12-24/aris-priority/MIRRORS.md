# GitBug-Java 官方镜像路径复核

2026 年 12 月 24 日。前次按原始项目地址核对，retel-io/ari-proxy 返回 404。本次检查固定版本的[基准检出逻辑](https://github.com/gitbugactions/gitbug-java/blob/fe986fb7919be62c2a6f611ee16659e849646798/gitbug/bug.py)。程序会先将原项目的所属组织改为 gitbugactions，然后使用改写后的地址检出。按相同规则复核全部 199 项，55 个目标均能解析到不同的公开仓库编号。

[ari-proxy 官方镜像](https://github.com/gitbugactions/ari-proxy)的仓库编号为 728715715。已核对[基准中的前序提交与修复](https://github.com/gitbugactions/ari-proxy/compare/f9fde350e2b08bd2ae7e40d07bd6449c434a78cd...610e9b6725e1aab80abb5866a07d50aabc4e8874)相差一个提交，且[冻结的镜像主分支快照](https://github.com/gitbugactions/ari-proxy/compare/610e9b6725e1aab80abb5866a07d50aabc4e8874...c43efe4bb28b3ca713778157052a967451e0bd9f)包含该修复。原始地址仍为 404，保留该事实与原始项目名。镜像的当前上游为 Oorahdev/ari-proxy。没有用其他同名仓库代替基准指定的镜像。

现有证据解决了该条目的源码定位问题。55 个仓库的可见性不意味着全部修复都能检出和构建。已逐提交验证上述特例，其余提交可达性、依赖与测试重现仍待验证。镜像用于复现，按原始项目归属判断训练交集，不把镜像视作新项目。没有启动容器、模型或新时间测量。

[镜像编号](mirror-ids.csv) · [特例证据](ari-revisions.json) · [复核记录](mirror-check.json) · [复核程序](mirror_check.py) · [相似修改复核](LINEAGE.md)
