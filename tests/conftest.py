"""pytest 公共夹具。

数据库用临时文件而非 :memory:：sqlite3 的内存库是「每连接独立」，
而应用在每个请求里新建连接，用内存库会导致建表后查不到数据。
"""
import pytest

from app import create_app


@pytest.fixture
def app(tmp_path):
    db_path = str(tmp_path / "test.db")
    application = create_app({
        "DATABASE": db_path,
        "TESTING": True,
        "SECRET_KEY": "test",
    })
    application.init_db()
    yield application


@pytest.fixture
def client(app):
    return app.test_client()
