#!/bin/bash
# 离线自包含镜像加载（幂等，可重复调用）。容器由 fnOS 按 docker-project 资源统一拉起，
# 本脚本只负责把内嵌镜像 load 到本机 docker，不主动 compose up/down。
#
# 两个入口：
#   load_image_from_tgz()  安装/升级早期钩子用：此时 TRIM_APPDEST 尚未解压，直接从
#                          脚本同目录（或同级）的 app.tgz 抽出镜像 tar 再 load。
#   load_image_from_dest()  已解压后的兜底：从 TRIM_APPDEST/docker 目录 load。
FEEDERS_VER="0.1.7"
FEEDERS_IMG="feeders:${FEEDERS_VER}"
FEEDERS_TAR_MEMBER="docker/feeders-${FEEDERS_VER}-image.tar.gz"

_feeders_log() {
    local DATA="${TRIM_PKGVAR:-/vol1/@appdata/feeders}"
    mkdir -p "$DATA" 2>/dev/null
    echo "[$(date '+%F %T')] $*" >>"$DATA/install.log" 2>/dev/null
}

_feeders_image_present() {
    docker image inspect "$FEEDERS_IMG" >/dev/null 2>&1
}

# 早期钩子：从安装包 app.tgz 内抽出镜像 tar 再 load（install_init / upgrade_init）
load_image_from_tgz() {
    local HERE="$(cd "$(dirname "$0")" && pwd 2>/dev/null || echo .)"
    local TGZ="" c
    for c in "$HERE/app.tgz" "$HERE/../app.tgz" "$HERE/../cmd/app.tgz"; do
        [ -f "$c" ] && { TGZ="$c"; break; }
    done

    if ! command -v docker >/dev/null 2>&1; then
        _feeders_log "init-image: docker CLI 不可用"; return 1
    fi
    if _feeders_image_present; then
        _feeders_log "init-image: $FEEDERS_IMG 已存在"; return 0
    fi
    if [ -z "$TGZ" ]; then
        _feeders_log "init-image: 未找到 app.tgz（$HERE）"; return 1
    fi

    local TMP TAR
    TMP="$(mktemp -d)"
    tar -xzf "$TGZ" -C "$TMP" "$FEEDERS_TAR_MEMBER" 2>/dev/null || {
        _feeders_log "init-image: $TGZ 内未找到 $FEEDERS_TAR_MEMBER"; rm -rf "$TMP"; return 1
    }
    TAR="$TMP/${FEEDERS_TAR_MEMBER}"
    _feeders_log "init-image: docker load $TGZ"
    local DATA="${TRIM_PKGVAR:-/vol1/@appdata/feeders}"
    docker load -i "$TAR" >>"$DATA/install.log" 2>&1
    rm -rf "$TMP"
    if _feeders_image_present; then
        _feeders_log "init-image: 加载完成 $FEEDERS_IMG"; return 0
    fi
    _feeders_log "init-image: docker load 后镜像仍缺失"; return 1
}

# 解压后兜底：从已安装目录的 docker 目录 load（install_callback / cmd/main）
load_image_from_dest() {
    local APP_DEST="${TRIM_APPDEST:-/var/apps/feeders}"
    local TAR="$APP_DEST/${FEEDERS_TAR_MEMBER}"
    if ! command -v docker >/dev/null 2>&1; then
        _feeders_log "ensure-image: docker CLI 不可用"; return 1
    fi
    if _feeders_image_present; then
        _feeders_log "ensure-image: $FEEDERS_IMG 已存在"; return 0
    fi
    if [ ! -f "$TAR" ]; then
        _feeders_log "ensure-image: 缺少离线镜像包 $TAR"; return 1
    fi
    _feeders_log "ensure-image: docker load $TAR"
    local DATA="${TRIM_PKGVAR:-/vol1/@appdata/feeders}"
    docker load -i "$TAR" >>"$DATA/install.log" 2>&1
    if _feeders_image_present; then
        _feeders_log "ensure-image: 加载完成 $FEEDERS_IMG"; return 0
    fi
    _feeders_log "ensure-image: docker load 后镜像仍缺失"; return 1
}
