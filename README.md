# Feeders

飞牛 fnOS 单用户本地短视频刷播应用（v0.1.7）。

## 目录

```
feeders/
├─ server/          后端 Python 3.12 (FastAPI + uvicorn + aiosqlite)
│  ├─ app/          路由 / 服务 / 认证 / 扫描 / 缩略图
│  ├─ entrypoint.py 容器入口：root 起 UDS 代理 → 降权到应用用户 → uvicorn
│  └─ gateway_proxy.py  统一网关 UDS → 127.0.0.1:8388
├─ web/             前端 Vue3 + Vite（构建产物输出到 ../static）
├─ static/          前端构建产物（Dockerfile 打进镜像 /app/static）
├─ package/         fnpack 套件目录（manifest / wizard / cmd / config / app）
├─ tools/make_icons.py
├─ Dockerfile
└─ build.sh         一键：web build → docker build → docker save → fnpack build
```

## 构建

在 NAS 上用 root 跑（需要 docker 权限）：

```bash
./build.sh
```

产物：`feeders.fpk`（镜像已打成 tar.gz 打进包内，`pull_policy: never`）。

## 开发调试

```bash
cd feeders/server
uv venv .venv && .venv/bin/pip install -r requirements.txt
FEEDERS_DATA_DIR=/tmp/feeders_dev FEEDERS_ALLOW_LOCAL_PATHS=true FEEDERS_PORT=18388 .venv/bin/python run.py
cd ../web && npm install && npm run dev
```

## 关键约定

- 端口 8388；网关入口 `/app/feeders`（socket `/app/target/app.sock`）；直连入口 `noDisplay: true`。
- 密码：安装向导设置（≥6 位），PBKDF2-SHA256 哈希存 `/data/auth.json`；token 仅前端内存，刷新/重开需重新输密码。
- 挂载：`/vol1..3 -> /media/vol1..3:ro`，后端 `/volN/...` → `/media/volN/...`；目录需经飞牛授权（`trim.file.sharedAccess`）+ 白名单校验。
- 媒体流：Range 206 直出，带 `X-Accel-Buffering: no`。
- 转码/HLS 在 v0.1 只保留设置开关字段（M3 实现）。

## 安装包下载

飞牛 FPK 安装包、离线 Docker 镜像（`.tar.gz`）和独立部署 `docker-compose.yml` 都在 [Releases](https://github.com/nbbjs/feeders/releases/latest) 下载，仓库内只保留源码。

- FPK：在飞牛「应用中心 → 手动安装」选择 `.fpk` 文件。
- 独立 Docker：先 `docker load -i feeders-0.1.7-image.tar.gz`，再用 `Feeders-docker-compose.yml` 启动，默认端口 `8388`。

## 隐私政策

本应用的隐私政策见 [PRIVACY.md](./PRIVACY.md)。
