# 个人博客 · DevOps 实践

一个完整的 Flask 博客项目，配备 CI/CD 流水线、容器化部署与监控告警，用于演示 DevOps 全流程。

[![CI/CD Pipeline](https://github.com/Sun-sim/personal-blog/actions/workflows/ci-cd.yml/badge.svg)](https://github.com/Sun-sim/personal-blog/actions/workflows/ci-cd.yml)

> 仓库地址：https://github.com/Sun-sim/personal-blog

## 功能

- 文章列表、新建、详情查看
- 输入校验（标题与正文长度、空值）
- SQL 注入防护（全参数化查询）
- XSS 转义（Jinja2 自动转义）
- 健康检查端点 `/health`
- Prometheus 指标 `/metrics`

## 技术栈

| 层 | 技术 |
|---|---|
| 应用 | Python 3.11 · Flask 3.0 · gunicorn |
| 数据库 | SQLite（开发与演示） |
| 容器 | Docker 多阶段构建 · Docker Compose |
| 代理 | Nginx（反向代理 + 限流 + 静态缓存） |
| 监控 | Prometheus（指标采集 + 3 条告警规则） |
| CI/CD | GitHub Actions（测试 / 检查 / 构建 / 部署 / 通知） |
| 测试 | pytest · pytest-cov · flake8 |

## 快速开始

### 本地运行

```bash
pip install -r requirements.txt
python app.py
# 访问 http://localhost:5000
```

### 容器运行

```bash
cp .env.example .env          # 填入 SECRET_KEY
docker compose up -d
docker compose ps             # 确认三个容器状态
```

| 服务 | 地址 |
|---|---|
| 博客（经 nginx） | http://localhost:8080 |
| 健康检查 | http://localhost:8080/health |
| Prometheus | http://localhost:9090 |

### 运行测试

```bash
pytest tests/ -v --cov=. --cov-report=term-missing
flake8 app.py config.py tests/ --max-line-length=100 --extend-ignore=E203,W503
```

## 架构

![架构图](docs/images/architecture.png)

## 目录结构

```
personal-blog/
├── app.py                    应用工厂与全部路由
├── config.py                 三环境配置
├── requirements.txt
├── Dockerfile                多阶段构建
├── docker-compose.yml        web + nginx + prometheus
├── nginx.conf                反向代理 / 限流 / 静态缓存
├── templates/                base / index / new_post / view / 404
├── static/style.css
├── tests/
│   ├── conftest.py           测试夹具（临时文件库）
│   └── test_app.py           15 个用例
├── monitoring/
│   ├── prometheus.yml
│   └── alert-rules.yml       3 条告警规则
├── docs/
│   ├── EnvManagement.md      环境与配置分离
│   ├── AlertRules.md         告警阈值与理由
│   ├── BranchStrategy.md     分支模型与提交规范
│   ├── DevOpsReport.md       实施报告（含实测数据）
│   └── images/
├── .github/workflows/ci-cd.yml
└── README.md
```

## 实测数据

| 项 | 结果 |
|---|---|
| 测试用例 | 15 个全部通过 |
| 覆盖率 | 98% |
| 镜像体积 | 208 MB |
| 容器 | 3 个（web / nginx / prometheus） |
| 回滚演练 | 注入故障 → 12 次 503 → 自动回滚 → 恢复 |

详细过程见 [docs/DevOpsReport.md](docs/DevOpsReport.md)。
