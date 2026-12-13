"""博客功能测试。

覆盖：页面可达性、创建与查看、输入校验、SQL 注入防护、XSS 转义、健康检查。
"""
import sqlite3


# ---------- 页面可达性 ----------

def test_index_empty(client):
    rv = client.get("/")
    assert rv.status_code == 200
    assert "还没有文章" in rv.get_data(as_text=True)


def test_new_post_page(client):
    rv = client.get("/post/new")
    assert rv.status_code == 200
    assert "写文章" in rv.get_data(as_text=True)


# ---------- 创建与查看 ----------

def test_create_post_then_view(client):
    rv = client.post("/post/new",
                     data={"title": "第一篇", "content": "正文内容"},
                     follow_redirects=True)
    assert rv.status_code == 200
    assert "第一篇" in rv.get_data(as_text=True)
    assert "正文内容" in rv.get_data(as_text=True)


def test_post_appears_in_index_after_create(client):
    client.post("/post/new", data={"title": "列表可见", "content": "x" * 10})
    rv = client.get("/")
    assert "列表可见" in rv.get_data(as_text=True)


def test_missing_post_returns_404(client):
    rv = client.get("/post/9999")
    assert rv.status_code == 404
    assert "文章不存在" in rv.get_data(as_text=True)


# ---------- 输入校验 ----------

def test_blank_title_rejected(client):
    rv = client.post("/post/new", data={"title": "   ", "content": "正文"})
    assert rv.status_code == 400
    assert "标题不能为空" in rv.get_data(as_text=True)


def test_blank_content_rejected(client):
    rv = client.post("/post/new", data={"title": "标题", "content": ""})
    assert rv.status_code == 400
    assert "正文不能为空" in rv.get_data(as_text=True)


def test_overlong_title_rejected(client):
    rv = client.post("/post/new", data={"title": "a" * 121, "content": "正文"})
    assert rv.status_code == 400
    assert "不得超过 120 字" in rv.get_data(as_text=True)


# ---------- SQL 注入防护 ----------

def test_sql_injection_in_title_is_stored_as_text(app, client):
    """标题里的 SQL 片段必须当普通文本存下，表不能被破坏。"""
    payload = "'; DROP TABLE posts; --"
    rv = client.post("/post/new", data={"title": payload, "content": "注入尝试"},
                     follow_redirects=True)
    assert rv.status_code == 200

    # 表仍在，且这条记录被当作普通标题读取
    conn = sqlite3.connect(app.config["DATABASE"])
    try:
        rows = conn.execute("SELECT title FROM posts").fetchall()
    finally:
        conn.close()
    assert len(rows) == 1
    assert rows[0][0] == payload


def test_sql_injection_in_id_is_blocked_by_route(client):
    """id 声明为 int，非数字路径不会进入查询。"""
    rv = client.get("/post/1%20OR%201=1")
    assert rv.status_code == 404


# ---------- XSS 转义 ----------

def test_script_tag_is_escaped(client):
    client.post("/post/new",
                data={"title": "<script>alert(1)</script>", "content": "正文"})
    rv = client.get("/")
    body = rv.get_data(as_text=True)
    assert "<script>alert(1)</script>" not in body
    assert "&lt;script&gt;" in body


# ---------- 健康检查 ----------

def test_health_endpoint(client):
    rv = client.get("/health")
    assert rv.status_code == 200
    data = rv.get_json()
    assert data["status"] == "ok"
    assert data["db"] is True


def test_metrics_endpoint(client):
    rv = client.get("/metrics")
    assert rv.status_code == 200
    assert b"flask_http_request_total" in rv.data


# ---------- 配置加载 ----------

def test_config_selects_by_env():
    """三个环境返回不同的配置类。"""
    from config import load_config
    assert load_config("development").DEBUG is True
    assert load_config("testing").TESTING is True
    assert load_config("production").DEBUG is False


def test_production_requires_secret_key(monkeypatch):
    """生产环境缺 SECRET_KEY 必须启动失败，不能退回开发默认值。"""
    import pytest
    monkeypatch.delenv("SECRET_KEY", raising=False)
    from app import create_app
    with pytest.raises(RuntimeError, match="SECRET_KEY"):
        create_app(env="production")
