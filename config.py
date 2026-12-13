"""按环境加载配置。生产环境全部从环境变量读取，不落盘。"""
import os


class BaseConfig:
    MAX_TITLE = 120
    MAX_CONTENT = 5000
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-only-key")


class DevelopmentConfig(BaseConfig):
    DEBUG = True
    DATABASE = os.environ.get("BLOG_DB", "blog_dev.db")


class TestingConfig(BaseConfig):
    TESTING = True
    DATABASE = ":memory:"          # 测试用内存库，结束即销毁


class ProductionConfig(BaseConfig):
    DEBUG = False
    DATABASE = os.environ.get("BLOG_DB", "/app/data/blog.db")
    SECRET_KEY = os.environ.get("SECRET_KEY")   # 缺失由 create_app 启动时校验


CONFIG_MAP = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
}


def load_config(env: str = "development"):
    return CONFIG_MAP.get(env, DevelopmentConfig)
