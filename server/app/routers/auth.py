from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from .. import auth
from ..config import Settings, get_settings

router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginBody(BaseModel):
    password: str


class ChangeBody(BaseModel):
    old_password: str
    new_password: str


@router.get("/status")
async def status(settings: Settings = Depends(get_settings)):
    return {"configured": auth.is_configured(settings.auth_path)}


@router.post("/login")
async def login(body: LoginBody, request: Request, settings: Settings = Depends(get_settings)):
    ip = request.client.host if request.client else "?"
    auth.apply_pending_password(settings.auth_path)
    if not auth.is_configured(settings.auth_path):
        raise HTTPException(400, "尚未设置访问密码，请在应用中心重新配置")
    if not auth.login_allowed(ip):
        raise HTTPException(429, "尝试次数过多，请稍后再试")
    if not auth.verify_password(settings.auth_path, body.password):
        auth.note_failed_login(ip)
        raise HTTPException(401, "密码错误")
    auth.clear_failed_login(ip)
    token = auth.create_session()
    return {"token": token}


@router.post("/logout")
async def logout(request: Request):
    hdr = request.headers.get("authorization") or ""
    token = hdr[7:].strip() if hdr.lower().startswith("bearer ") else None
    auth.revoke_token(token)
    return {"ok": True}


@router.post("/change-password")
async def change_password(body: ChangeBody, request: Request, settings: Settings = Depends(get_settings)):
    hdr = request.headers.get("authorization") or ""
    token = hdr[7:].strip() if hdr.lower().startswith("bearer ") else None
    if not auth.check_token(token):
        raise HTTPException(401, "未登录")
    if not auth.verify_password(settings.auth_path, body.old_password):
        raise HTTPException(401, "原密码错误")
    try:
        auth.set_password(settings.auth_path, body.new_password)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    # password change revokes all sessions; return a fresh token for current tab
    return {"token": auth.create_session()}
