from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth.deps import require_roles
from app.database.session import get_db
from app.models import Role, User
from app.schemas.dashboard import EmployeeDashboard, EmployeeProgressRow
from app.services import dashboard as svc

router = APIRouter(prefix="/api", tags=["dashboards"])


@router.get("/employee/dashboard", response_model=EmployeeDashboard)
def employee_dashboard(user: User = Depends(require_roles(Role.EMPLOYEE)), db: Session = Depends(get_db)):
    return svc.employee_dashboard(db, user)


@router.get("/hr/onboarding", response_model=list[EmployeeProgressRow])
def hr_onboarding(_: User = Depends(require_roles(Role.HR)), db: Session = Depends(get_db)):
    return svc.onboarding_overview(db)
