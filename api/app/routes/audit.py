"""Task 5 (R4): the audit log, for workspace owners and admins only (everyone else gets 403).

  GET /orgs/{org_id}/audit?action=document.&user_id=12&limit=50&offset=0"""

from fastapi import APIRouter, Depends, Query

from .. import audit
from ..access import require_org
from ..auth import User, current_user

router = APIRouter()


@router.get("/orgs/{org_id}/audit")
def org_audit(org_id: int, action: str | None = Query(None, max_length=60), user_id: int | None = None,
              limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0), user: User = Depends(current_user)):
    require_org(user, org_id, "admin")
    return audit.entries(org_id, action, user_id, limit, offset)
