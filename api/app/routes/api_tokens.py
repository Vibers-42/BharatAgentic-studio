"""Personal API tokens, managed from Settings in a signed-in browser (an API token cannot create or revoke tokens).
A token is shown once, when it is created; only its digest and a short hint are kept. At most MAX_ACTIVE per person."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from ..auth import User, new_api_token, session_user
from ..db import get_conn

router = APIRouter(prefix="/auth/tokens")
MAX_ACTIVE = 10
COLUMNS = ["id", "name", "hint", "created_at", "expires_at", "last_used_at"]


class CreateRequest(BaseModel):
    name: Annotated[str, Field(min_length=1, max_length=60)]
    days: Annotated[int | None, Field(ge=1, le=365)] = 90  # None: never expires


@router.get("")
def list_tokens(user: User = Depends(session_user)):
    with get_conn() as conn:
        rows = conn.execute(f"SELECT {', '.join(COLUMNS)} FROM api_tokens WHERE user_id = %s AND revoked_at IS NULL "
                            "AND (expires_at IS NULL OR expires_at > now()) ORDER BY id DESC", (user.id,)).fetchall()
    return [dict(zip(COLUMNS, r)) for r in rows]


@router.post("", status_code=201)
def create_token(req: CreateRequest, user: User = Depends(session_user)):
    token, digest, hint = new_api_token()
    with get_conn() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (f"api_tokens|{user.id}",))
        active = conn.execute("SELECT count(*) FROM api_tokens WHERE user_id = %s AND revoked_at IS NULL "
                              "AND (expires_at IS NULL OR expires_at > now())", (user.id,)).fetchone()[0]
        if active >= MAX_ACTIVE:
            raise HTTPException(409, f"You already have {MAX_ACTIVE} active tokens. Revoke one first.")
        row = conn.execute(
            "INSERT INTO api_tokens (user_id, name, token_hash, hint, expires_at) "
            "VALUES (%s, %s, %s, %s, CASE WHEN %s::int IS NULL THEN NULL ELSE now() + make_interval(days => %s::int) END) "
            f"RETURNING {', '.join(COLUMNS)}", (user.id, req.name.strip(), digest, hint, req.days, req.days)).fetchone()
    return {**dict(zip(COLUMNS, row)), "token": token}  # the only time the token is returned


@router.delete("/{token_id}", status_code=204)
def revoke_token(token_id: int, user: User = Depends(session_user)):
    with get_conn() as conn:
        done = conn.execute("UPDATE api_tokens SET revoked_at = now() WHERE id = %s AND user_id = %s AND revoked_at IS NULL "
                            "RETURNING id", (token_id, user.id)).fetchone()
    if done is None:
        raise HTTPException(404, "No such token.")
