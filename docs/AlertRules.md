# 告警规则

## 三条规则

规则定义在 `monitoring/alert-rules.yml`，由 Prometheus 加载，已实测加载成功（`/api/v1/rules` 返回 `blog-alerts` 组，3 条规则）。

| 规则名 | 条件 | 持续时间 | 级别 | 为什么这么定 |
|---|---|---|---|---|
| `HighErrorRate` | 5xx 请求占比 > 1% | 2 分钟 | critical | 1% 是行业常用阈值；持续 2 分钟是为了过滤单次偶发失败（比如客户端断连导致的 499） |
| `SlowResponses` | P95 响应时间 > 2 秒 | 5 分钟 | warning | 用 P95 不用平均值：平均值会被大量快速请求拉低，掩盖长尾。博客页面主要是数据库查询，2 秒已明显异常 |
| `InstanceDown` | `up{job="flask-blog"} == 0` | 1 分钟 | critical | Prometheus 每 15 秒抓一次，连续 4 次失败即触发，避免网络抖动误报 |

## 分级与响应

| 级别 | 响应时限 | 处理方式 |
|---|---|---|
| critical | 15 分钟内 | 立即查看 `docker ps` 与容器日志，必要时先重启再定位 |
| warning | 2 小时内 | 查看 Prometheus 图表确认趋势，判断是否需要介入 |

## 指标来源

`prometheus_flask_exporter` 自动暴露以下指标，无需手写埋点：

| 指标 | 类型 | 用途 |
|---|---|---|
| `flask_http_request_total` | Counter | 按 status 分组算错误率 |
| `flask_http_request_duration_seconds_bucket` | Histogram | 算分位数（P50/P95/P99） |
| `flask_http_request_exceptions_total` | Counter | 未捕获异常次数 |
| `python_gc_objects_collected_total` | Counter | 观察 GC 压力，排查内存泄漏 |

## 实测数据

容器运行后抓取 `web:5000/metrics`，返回中包含 `flask_http_request_total` 与 `python_gc_objects_collected_total` 等指标。Prometheus 侧 `flask-blog/blog-web` 目标状态为 `up`。

## 未纳入告警的项目及原因

- **磁盘使用率**：单机博客数据量小，加一条规则需要额外部署 node_exporter，收益不抵成本。
- **数据库连接数**：SQLite 没有连接池概念，这个指标不存在。
- **业务指标（文章数、访问量）**：属于运营数据，不是运行故障，放 Grafana 看板而不做告警。
