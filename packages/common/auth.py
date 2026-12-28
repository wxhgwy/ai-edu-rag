"""导师端管理接口的轻量令牌校验。

- 在 `.env` 设置 `MENTOR_TOKEN=<非空字符串>` 后，管理类接口必须在请求头带
  `X-Mentor-Token: <同一个字符串>`，否则返回 401。
- 未设置（默认留空）时不做校验，对应 README 说明的“单机演示模式”。
- 只用于课程项目演示，不是完整的用户认证与权限体系。
"""
import secrets

from fastapi import Header, HTTPException

from packages.common.config import get_settings


def require_mentor_token(
    x_mentor_token: str | None = Header(default=None, alias="X-Mentor-Token"),
) -> None:
    """FastAPI 依赖：配置了 MENTOR_TOKEN 时校验请求头，未配置则放行。"""
    expected = get_settings().mentor_token.strip()
    if not expected:
        return
    if not x_mentor_token or not secrets.compare_digest(x_mentor_token, expected):
        raise HTTPException(status_code=401, detail="需要有效的导师令牌（请求头 X-Mentor-Token）")
