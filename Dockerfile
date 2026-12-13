# ============================================================
# 多阶段构建：builder 阶段只负责把依赖编译成 wheel，
# 运行阶段不装编译工具链，镜像体积明显更小。
# ============================================================
FROM python:3.11-slim AS builder

WORKDIR /build
COPY requirements.txt .
RUN pip wheel --no-cache-dir --wheel-dir /wheels -r requirements.txt


FROM python:3.11-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    FLASK_ENV=production \
    BLOG_DB=/app/data/blog.db

WORKDIR /app

# 只复制 wheel，不复制编译产物与 pip 缓存
COPY --from=builder /wheels /wheels
RUN pip install --no-cache-dir --no-index --find-links=/wheels /wheels/*.whl \
    && rm -rf /wheels

COPY app.py config.py ./
COPY templates ./templates
COPY static ./static

# 非 root 运行：容器被攻破时降低影响面
RUN useradd --create-home --shell /usr/sbin/nologin appuser \
    && mkdir -p /app/data \
    && chown -R appuser:appuser /app
USER appuser

EXPOSE 5000

# 健康检查不依赖 curl（slim 镜像未安装），直接用 python 发起请求
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request,sys; \
sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:5000/health', timeout=3).status == 200 else 1)"

# 2 个 worker：单机小博客足够；worker 数与 CPU 核数的经验关系是 2×核数+1
CMD ["gunicorn", "-w", "2", "-b", "0.0.0.0:5000", "--access-logfile", "-", "--error-logfile", "-", "app:app"]
