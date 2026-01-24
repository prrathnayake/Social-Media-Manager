"""
Context Management
Uses contextvars to manage request-scoped state (user_id, project_dir)
across sync/async boundaries without plumbing arguments everywhere.
"""
import contextvars
from typing import Optional, Tuple

_user_id_ctx = contextvars.ContextVar("user_id", default="local_user")
_project_dir_ctx = contextvars.ContextVar("project_dir", default=None)

def set_user_id(user_id: str):
    _user_id_ctx.set(user_id)

def get_user_id() -> str:
    return _user_id_ctx.get()

def set_project_dir(path: str):
    _project_dir_ctx.set(path)

def get_project_dir() -> Optional[str]:
    return _project_dir_ctx.get()
