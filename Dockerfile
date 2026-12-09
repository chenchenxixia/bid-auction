FROM python:3.11-alpine

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TZ=Asia/Shanghai

WORKDIR /app

RUN apk add --no-cache su-exec tzdata \
    && cp /usr/share/zoneinfo/Asia/Shanghai /etc/localtime \
    && echo "Asia/Shanghai" > /etc/timezone \
    && adduser -D -u 10001 -H -s /sbin/nologin appuser

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
COPY docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh
RUN chmod +x /usr/local/bin/docker-entrypoint.sh \
    && mkdir -p /app/data \
    && chown -R appuser:appuser /app

EXPOSE 5091

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:%s/health' % os.environ.get('PORT', '5091'))"]

# 单进程 + gevent：WebSocket 广播是进程内连接表，不能多 worker
ENTRYPOINT ["docker-entrypoint.sh"]
CMD ["sh", "-c", "exec gunicorn -k gevent -w 1 --graceful-timeout 10 --access-logfile - -b 0.0.0.0:${PORT:-5091} app:app"]
