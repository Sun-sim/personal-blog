# 环境管理

## 三个环境

| 环境 | 数据库 | 运行方式 | 配置来源 | 用途 |
|---|---|---|---|---|
| 开发 | `blog_dev.db`（文件） | `python app.py`，Flask 内置服务器 | `DevelopmentConfig` | 本机改代码、看效果 |
| 测试 | 每个测试一个临时文件库 | `pytest`，临时目录 | fixture 覆盖为 `tmp_path/test.db` | 自动化测试，互不污染 |
| 生产 | `/app/data/blog.db`（挂载卷） | gunicorn 2 worker | `ProductionConfig` | 容器运行 |

测试环境为什么不用 `:memory:`：sqlite3 的内存库是「每连接独立」的。应用在每个请求里新建连接，用内存库会出现「建表成功但查询报 no such table」。所以测试夹具用临时文件库，每个测试函数一个独立文件。

## 环境变量

| 变量 | 必填 | 说明 |
|---|---|---|
| `FLASK_ENV` | 否 | `development` / `testing` / `production`，默认 development |
| `SECRET_KEY` | 生产必填 | 缺失时 `create_app("production")` 直接抛 `RuntimeError`，不会退回开发默认值 |
| `BLOG_DB` | 否 | 数据库路径，生产默认 `/app/data/blog.db` |

本机用 `.env` 文件（已在 `.gitignore` 排除），生产用服务器环境变量或密钥管理服务。**密钥不进代码仓库**，这是第 4 章安全要点里列的第一条。

## 配置分离的实现

`config.py` 三个类继承同一个 `BaseConfig`，只在数据库与调试开关上不同。`create_app(config=None, env=None)` 通过 `from_object` 加载，第二参数的 `config` 可覆盖任意项——测试正是靠这个把数据库指向临时文件。

生产环境的密钥校验放在 `create_app` 里而不是类定义处：类属性在 import 时就求值，若写成 `os.environ["SECRET_KEY"]`，密钥缺失会在导入阶段抛 `KeyError`，报错信息指向 config.py 而不是启动流程，排查时会绕远。

## 依赖管理

`requirements.txt` 固定版本，不用 `>=`。原因有两个：CI 与生产环境必须装同一套版本，浮动版本会在某次发布时悄悄引入不兼容；Docker 构建时 wheel 缓存以版本号为 key，固定版本才能命中缓存。

## 部署时的环境差异

预发与生产用同一个镜像，只有三处不同：

1. `SECRET_KEY` 的值（预发与生产各一套）
2. 数据库挂载路径（预发挂 `/opt/staging/data`）
3. nginx 的上游端口（预发 8081，生产 8080）

镜像相同这一点很重要：如果预发测试通过、生产出问题，可以排除「代码不一样」这个变量，直奔配置和环境。
