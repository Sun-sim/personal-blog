"""个人博客主程序（Flask）。

设计要点：
1. 应用工厂 create_app()，便于测试时注入独立配置与临时数据库；
2. 数据库连接挂在 g 上，请求结束由 teardown 关闭，避免连接泄漏；
3. 所有 SQL 使用参数化查询，标题与正文长度在入口校验；
4. 暴露 /health 与 /metrics 供容器健康检查与 Prometheus 抓取。
"""
import os
import sqlite3

from flask import Flask, abort, g, jsonify, redirect, render_template, request, url_for
from prometheus_flask_exporter import PrometheusMetrics

from config import load_config


def create_app(config=None, env=None):
    """应用工厂。env 取 development / testing / production，默认 development。"""
    env = env or os.environ.get("FLASK_ENV", "development")
    app = Flask(__name__)
    app.config.from_object(load_config(env))
    # 生产环境必须显式提供密钥，不允许用开发默认值顶着上
    if env == "production" and not app.config.get("SECRET_KEY"):
        raise RuntimeError("生产环境必须设置 SECRET_KEY 环境变量")
    if config:
        app.config.update(config)

    os.makedirs(app.instance_path, exist_ok=True)
    PrometheusMetrics(app)          # 自动暴露 /metrics

    # ---------- 数据库 ----------
    def get_db():
        if "db" not in g:
            g.db = sqlite3.connect(app.config["DATABASE"])
            g.db.row_factory = sqlite3.Row
        return g.db

    def close_db(_exc=None):
        db = g.pop("db", None)
        if db is not None:
            db.close()

    app.teardown_appcontext(close_db)

    def init_db():
        with app.app_context():
            get_db().executescript(
                """
                CREATE TABLE IF NOT EXISTS posts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    content TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
                """
            )
            get_db().commit()

    app.init_db = init_db

    # ---------- 校验 ----------
    def validate(title, content):
        """返回错误信息列表，空列表表示通过。"""
        errors = []
        title = (title or "").strip()
        content = (content or "").strip()
        if not title:
            errors.append("标题不能为空")
        elif len(title) > app.config["MAX_TITLE"]:
            errors.append(f"标题不得超过 {app.config['MAX_TITLE']} 字")
        if not content:
            errors.append("正文不能为空")
        elif len(content) > app.config["MAX_CONTENT"]:
            errors.append(f"正文不得超过 {app.config['MAX_CONTENT']} 字")
        return errors

    # ---------- 路由 ----------
    @app.get("/")
    def index():
        rows = get_db().execute(
            "SELECT id, title, content, created_at FROM posts ORDER BY created_at DESC, id DESC"
        ).fetchall()
        return render_template("index.html", posts=rows)

    @app.route("/post/new", methods=["GET", "POST"])
    def new_post():
        if request.method == "POST":
            title = request.form.get("title", "")
            content = request.form.get("content", "")
            errors = validate(title, content)
            if errors:
                return render_template("new_post.html", errors=errors,
                                       title=title, content=content), 400
            db = get_db()
            cur = db.execute("INSERT INTO posts (title, content) VALUES (?, ?)",
                             (title.strip(), content.strip()))
            db.commit()
            return redirect(url_for("view_post", post_id=cur.lastrowid))
        return render_template("new_post.html", errors=[], title="", content="")

    @app.get("/post/<int:post_id>")
    def view_post(post_id):
        row = get_db().execute(
            "SELECT id, title, content, created_at FROM posts WHERE id = ?", (post_id,)
        ).fetchone()
        if row is None:
            abort(404)
        return render_template("view.html", post=row)

    @app.get("/health")
    def health():
        """供容器健康检查：数据库能执行一次查询即视为健康。"""
        try:
            get_db().execute("SELECT 1").fetchone()
            db_ok = True
        except sqlite3.Error:
            db_ok = False
        code = 200 if db_ok else 503
        return jsonify(status="ok" if db_ok else "degraded", db=db_ok), code

    @app.errorhandler(404)
    def not_found(_e):
        return render_template("404.html"), 404

    # 无论用 flask run 还是 gunicorn 启动，都要确保表存在；
    # 放在工厂里而不是 __main__ 里，是因为 gunicorn 不会执行 __main__ 块。
    init_db()
    return app


app = create_app()

if __name__ == "__main__":
    # 仅本地开发使用；生产由 gunicorn 启动
    app.run(host="0.0.0.0", port=5000, debug=False)
