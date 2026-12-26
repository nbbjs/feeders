FROM python:3.12-slim

# 国内网络默认走镜像源，可在 build.sh 里用环境变量覆盖
ARG APT_MIRROR=mirrors.aliyun.com
ARG PIP_INDEX=https://pypi.tuna.tsinghua.edu.cn/simple

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_INDEX_URL=${PIP_INDEX} \
    TZ=Asia/Shanghai

RUN sed -i "s|deb.debian.org|${APT_MIRROR}|g" /etc/apt/sources.list.d/debian.sources \
    && apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg ca-certificates tzdata \
        intel-media-va-driver i965-va-driver \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY server/requirements.txt /app/requirements.txt
RUN pip install --no-cache-dir -r /app/requirements.txt

COPY server/app /app/app
COPY server/entrypoint.py /app/entrypoint.py
COPY server/gateway_proxy.py /app/gateway_proxy.py
COPY static /app/static

# 宿主机源文件常是 600/700（工作区私有），COPY 会保留权限，
# 而 entrypoint 会降权到 TRIM_UID 运行 → 必须放开读/执行权限
RUN chmod -R a+rX /app && mkdir -p /app/target /data

EXPOSE 8388
CMD ["python", "/app/entrypoint.py"]
