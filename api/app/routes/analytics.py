"""Task 4 (R3): the Analytics page's data. Only builders and admins of the project (contribute rights) can read it;
end users get 403.

  GET /projects/{project_id}/analytics?days=7"""

from fastapi import APIRouter, Depends, Query

from .. import analytics
from ..access import require_project
from ..auth import User, current_user

router = APIRouter()


@router.get("/projects/{project_id}/analytics")
def project_analytics(project_id: int, days: int = Query(7, ge=1, le=90), user: User = Depends(current_user)):
    require_project(user, project_id, "contribute")
    return analytics.summary(project_id, days)
