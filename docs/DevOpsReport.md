# DevOps 实施报告

## 1. 系统概况

个人博客，Flask 应用，容器化部署，单机三容器编排。

| 项 | 取值 | 来源 |
|---|---|---|
| 应用 | Flask 3.0.3 + gunicorn 2 worker | `app.py` / `Dockerfile` |
| 反向代理 | Nginx，80 → web:5000 | `nginx.conf` |
| 镜像体积 | 208 MB（多阶段构建） | `docker images` 实测 |
| 测试 | 15 个用例，覆盖率 98% | `pytest --cov` 实测 |
| 代码风格 | flake8 零告警 | `flake8 app.py config.py tests/` 实测 |
| 容器 | web / nginx / prometheus | `docker compose ps` 实测 |
| 访问入口 | http://localhost:8080 | 实测 HTTP 200 |

## 2. 架构

![DevOps 流水线架构](images/architecture.png)

四个阶段的职责与准入条件：

| 阶段 | 入口条件 | 执行内容 | 出口条件 |
|---|---|---|---|
| ① 代码提交 | 有改动 | push / PR | 触发流水线 |
| ② 持续集成 | 流水线触发 | 测试、检查、构建镜像 | 三项门禁全部通过 |
| ③ 持续部署 | 仅 main 分支 | 备份、部署、健康检查 | 健康检查通过 |
| ④ 监控告警 | 部署完成 | 指标采集与规则判定 | 无 critical 告警 |

## 3. CI 实施

### 3.1 三个阶段与门禁

`test` job 先跑测试再判定覆盖率。覆盖率从 `coverage.xml` 的 `line-rate` 属性读取，低于 80% 直接 `exit 1`——不是靠人工看报告。

`lint` job 用 flake8，行长上限 100，忽略 E203（切片空格）与 W503（运算符换行）：这两条与 PEP8 原文有出入，主流项目普遍关闭。

`build` job 的关键设计是**镜像自检**：镜像构建完立刻起一个容器，轮询 `/health` 直到返回 ok 才算构建成功。只 `docker build` 成功说明不了镜像能跑——本项目就踩过这个坑，见 3.2。

### 3.2 CI 实跑结果

推送到 `main` 后由 GitHub Actions 自动触发，第 2 次运行通过，总时长 59 秒。

![CI 流水线摘要](images/ci-summary.png)

五个 job 的状态：`单元测试` 24 秒、`代码检查` 17 秒、`构建镜像` 25 秒、`部署到生产` 跳过（未配生产服务器）、`结果通知` 3 秒。测试与检查并行执行，构建依赖二者通过后才启动。

**单元测试 job** 的 10 个步骤全部通过：

![单元测试 job 步骤](images/ci-unit-test.png)

其中「执行测试并统计覆盖率」耗时 2 秒，「覆盖率门禁（低于 80% 中断）」0 秒——门禁脚本读取 `coverage.xml` 后判定通过，没有中断流水线。

**构建镜像 job** 的步骤：

![构建镜像 job 步骤](images/ci-build.png)

「构建镜像」12 秒，「镜像自检（启动后健康检查通过才算构建成功）」6 秒。自检这一步是特意加的：只 `docker build` 成功说明不了镜像能跑，本项目的第一个问题和它直接相关（见 3.3）。

### 3.3 实际踩到的三个问题

**问题一：容器启动后首页 500。**

现象：镜像构建成功，容器 healthy，但 `GET /` 返回 500，日志报 `no such table: posts`。

原因：建表逻辑 `init_db()` 写在 `if __name__ == "__main__"` 块里。用 `python app.py` 启动时会执行，但 gunicorn 是 import 模块启动，不执行该块，所以表从未创建。而 `/health` 只做 `SELECT 1`，不检查业务表，因此健康检查仍返回 ok——这是个典型的「健康检查没覆盖真实路径」问题。

修复：把 `init_db()` 移进 `create_app()`，无论哪种启动方式都建表。

**问题二：覆盖率白算一份。**

最初 `config.py` 定义了三个环境的配置类，但 `app.py` 用的是 `from_mapping` 手写配置，`config.py` 根本没被加载——覆盖率显示 `config.py 0%`。这说明「写了配置分离」和「用了配置分离」是两件事。改成 `from_object(load_config(env))` 后，覆盖率升到 98%，还顺带把「生产环境缺 SECRET_KEY 必须启动失败」变成了可测的断言。

**问题三：CI 里 pytest 找不到 app 模块。**

现象：本地 15 个测试全过，推到 GitHub 后 `单元测试` job 直接失败，报 `ModuleNotFoundError: No module named 'app'`，指向 `tests/conftest.py` 的 `from app import create_app`。

原因：本地一直用 `python -m pytest`，这个写法会把当前目录加入 `sys.path`，所以能找到 `app.py`。CI 里写的是 `pytest tests/`，直接调用可执行文件，`sys.path[0]` 是 Python 的 Scripts 目录而不是项目根，于是导入失败。**同一个项目、同一批测试，换一种调用方式就挂。**

修复两处：加 `pytest.ini` 声明 `pythonpath = .`（根因），CI 命令改成 `python -m pytest`（双保险）。修复后同一份代码在本地裸 `pytest` 与 `python -m pytest` 两种方式下都是 15 个全过。

这三个问题的共同点：**本地能跑不等于 CI 能跑**。前两个是逻辑缺陷（建表时机、配置没生效），第三个是环境差异（路径解析）。所以 `build` job 里加了镜像自检——如果只信 `docker build` 的退出码，第一个问题会直接漏到线上。

## 4. CD 实施

### 4.1 部署流程

仅 `main` 分支的 push 触发。四步：

1. **备份数据库**——`docker exec` 进容器复制 `blog.db` 带时间戳，失败则中断部署。
2. **记录当前镜像**——`docker inspect -f '{{.Config.Image}}' blog-web`，这是回滚的唯一依据。只打 `latest` 标签会在回滚时找不到确切版本。
3. **部署新版本**——`docker load` + `docker tag` + `compose up -d --no-deps web`，只重启 web，不动 nginx 与 prometheus。
4. **健康检查**——`/health` 连续 12 次、间隔 5 秒，全失败则触发第 5 步。

### 4.2 回滚演练（已实测）

不是口头描述，是真的造了一个故障版本跑了一遍。

**故障注入方式**：复制项目到 `_broken/` 目录，把 `/health` 改成恒定返回 503，构建成 `personal-blog:v2-broken`。

**演练过程**：

```
[1] 记录当前线上版本
    当前镜像: personal-blog:latest
    健康检查: {"db":true,"status":"ok"}

[2] 部署故障版本 v2-broken
    Container blog-web Started

[3] 健康检查（最多 12 次，每次 5 秒）
    第 1 次: HTTP 503
    ...
    第 12 次: HTTP 503

[4] 健康检查连续失败，触发自动回滚
    回滚后健康检查: {"db":true,"status":"ok"}
    回滚后首页: HTTP 200
```

12 次检查全部 503 后才判定失败，是为了过滤「容器刚启动还没就绪」的假失败。回滚后 `/health` 恢复 ok、首页 200，说明镜像切换生效且数据卷未受影响（数据库文件挂在宿主机 `./data`）。

完整日志：仓库外 `证据/回滚演练日志.txt`。

### 4.3 部署后观察

切流后等 60 秒，查 Prometheus 的 5xx 速率。超过 0.05 次/秒视为异常，触发回滚。这个阈值比告警规则的 1% 更严，因为部署后的头一分钟是最危险的窗口。

## 5. 监控实施

### 5.1 抓取目标

![Prometheus 抓取目标](images/monitoring-targets.png)

两个目标均为 UP：`flask-blog` 抓 `web:5000/metrics`，`prometheus` 抓自身。抓取间隔 15 秒。

### 5.2 告警规则

![Prometheus 告警规则](images/monitoring-rules.png)

三条规则已加载，当前状态均为 `inactive`（未触发，属正常）。规则定义与阈值理由见 `AlertRules.md`。

### 5.3 指标端点

`prometheus_flask_exporter` 自动暴露，无需手写埋点。实测 `/metrics` 返回中包含：

- `flask_http_request_total`（按 status 分组，用于算错误率）
- `flask_http_request_duration_seconds_bucket`（用于算 P95）
- `python_gc_objects_collected_total`（观察 GC 压力）

nginx 对 `/metrics` 做了内网限制（只允许 10/8 与 172.16/12 网段），外网访问返回 403，避免指标被外部扫描。

## 6. 基础设施即代码

`docker-compose.yml` 承担 IaC 角色：三个服务的镜像、端口、卷、健康检查、依赖顺序全部声明式定义，`docker compose up -d` 一条命令拉起整套环境。相比手写 `docker run` 的脚本，好处是状态可复现——任何人 clone 仓库后跑同一条命令得到同一套环境。

未使用 Terraform：本项目只部署单机容器，Terraform 的主要价值在多云资源编排，此处收益为零，反而多一层状态文件要维护。

## 7. 实测汇总

| 检查项 | 命令或方式 | 结果 |
|---|---|---|
| 单元测试 | `pytest tests/ -v` | 15 passed |
| 覆盖率 | `pytest --cov=.` | 98% |
| 代码风格 | `flake8 app.py config.py tests/` | 零告警 |
| 镜像构建 | `docker build -t personal-blog:v1 .` | 208 MB |
| 容器健康 | `docker ps` | web / nginx / prometheus 均 running，web healthy |
| 经 nginx 访问 | `curl localhost:8080/` | 200 |
| 发文流程 | `curl -X POST /post/new` | 302 跳转，首页可见，库中 1 条记录 |
| Prometheus 抓取 | `/api/v1/targets` | 2 个目标 up |
| 告警规则 | `/api/v1/rules` | 3 条已加载 |
| 回滚演练 | 注入故障 → 自动回滚 | 12 次 503 后回滚，恢复 ok |

## 8. 未完成与已知限制

- **CD 部分未在真实服务器上执行**：`部署到生产` job 需要 SSH 到生产主机，本项目没有生产服务器，该 job 通过 `vars.ENABLE_DEPLOY` 开关跳过。部署与回滚流程在本地用 Docker 完整演练过（见 4.2），但未经真实远程主机验证。
- **Grafana 看板**：`docker-compose.yml` 未包含 Grafana 服务，指标已由 Prometheus 采集，看板可作为后续扩展。
- **多机部署**：当前是单机 compose。真实生产应分离应用与数据库主机，本项目的 SQLite 也不适合多实例共享。
