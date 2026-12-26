#!/bin/bash
# Build Feeders: web -> docker image -> image tar -> fpk
set -euo pipefail

# --- 工作区目录是 0700（属于运行用户），root 进不去也跑不了 node_modules 里的二进制，
#     所以即使用户用 sudo 启动，也自动降回原用户身份执行；只有 docker 需要 root。
if [ "$(id -u)" = 0 ] && [ -n "${SUDO_USER:-}" ] && [ "${SUDO_USER}" != "root" ]; then
  echo "== sudo 启动：切回 ${SUDO_USER} 身份构建（docker 步骤自动用 sudo）"
  exec su -s /bin/bash "${SUDO_USER}" -c "cd '$(pwd)' && bash ./build.sh"
fi

cd "$(dirname "$0")"

# --- 让 path 里没有 node/npm 时也能找到（fnOS 的 node 装在 /var/apps 下）
if ! command -v npm >/dev/null 2>&1; then
  for d in /var/apps/nodejs_v*/target/bin /var/apps/node*/bin /vol*/@appcenter/nodejs*/target/bin /usr/local/bin; do
    if [ -x "$d/npm" ]; then
      export PATH="$d:$PATH"
      echo "using node from $d"
      break
    fi
  done
fi

# --- docker 权限：非 root 且 docker 不可用时改用 sudo docker
DOCKER="docker"
if ! docker info >/dev/null 2>&1; then
  if sudo -n docker info >/dev/null 2>&1; then
    DOCKER="sudo -n docker"
  else
    echo "ERROR: 当前用户 ${USER:-$(id -un)} 无法访问 docker，且 sudo docker 也不可用"; exit 1
  fi
fi

VER=$(grep -E '^version' package/manifest | awk '{print $NF}')
IMAGE="feeders:${VER}"

echo "== [1/4] build web"
if command -v npm >/dev/null 2>&1; then
  echo "node: $(node -v 2>/dev/null || echo '?')  npm: $(npm -v 2>/dev/null || echo '?')"
  (cd web && npm install --no-audit --no-fund && npm run build)
  [ -f static/index.html ] || { echo "ERROR: web build produced no static/index.html"; exit 1; }
else
  if [ -f static/index.html ]; then
    echo "WARN: npm not found, reusing existing static/ build"
  else
    echo "ERROR: npm not found and no prebuilt static/index.html; install Node.js 22+ or add it to PATH"; exit 1
  fi
fi
[ -f static/index.html ] || { echo "ERROR: static/index.html missing"; exit 1; }

# --- 版本号只在 package/manifest 里改，其余文件由这里同步，避免漏改
sed -i -E "s|^([[:space:]]*image: )feeders:.*|\1feeders:${VER}|" package/app/docker/docker-compose.yaml
sed -i -E "s|^FEEDERS_VER=.*|FEEDERS_VER=\"${VER}\"|" package/cmd/ensure_image.sh
sed -i -E "s|\"version\": \"0\.[0-9.]+\"|\"version\": \"${VER}\"|g" server/app/main.py
grep -E '^[[:space:]]*image:' package/app/docker/docker-compose.yaml
grep -E '^FEEDERS_VER=' package/cmd/ensure_image.sh

echo "== [2/4] build docker image ${IMAGE}"
$DOCKER build -t "${IMAGE}" .

echo "== [3/4] save image to package"
$DOCKER save "${IMAGE}" | gzip -9 > "package/app/docker/feeders-${VER}-image.tar.gz"
# 清掉旧版本镜像 tar，否则会被一起打进 fpk（包体翻倍）
find package/app/docker -maxdepth 1 -name 'feeders-*-image.tar.gz' ! -name "feeders-${VER}-image.tar.gz" -delete

echo "== [4/4] fnpack build"
fnpack build -d package --nosign

echo "done: $(ls -1 *.fpk package/*.fpk 2>/dev/null | head -1)"
