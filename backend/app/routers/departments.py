"""Department management and workload status endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.app.auth import require_roles
from backend.app.database import get_db
from backend.app.models import AuditLog, Department, QueueEntry, UserAccount
from backend.app.schemas import DepartmentCreateRequest, DepartmentUpdateRequest

router = APIRouter(prefix="/api/departments", tags=["Departments"])


@router.get("")
def list_departments(db: Session = Depends(get_db)):
    depts = db.query(Department).order_by(Department.name).all()
    queues = db.query(QueueEntry).all()

    items = []
    for d in depts:
        dept_q = [q for q in queues if (q.confirmed_department or q.recommended_department) == d.name]
        awaiting_review = sum(1 for q in dept_q if q.status == "awaiting_review")
        waiting = sum(1 for q in dept_q if q.status == "waiting")
        under_consult = sum(1 for q in dept_q if q.status == "under_consultation")
        completed = sum(1 for q in dept_q if q.status == "completed")
        referred = sum(1 for q in dept_q if q.status == "referred_emergency")
        active_load = awaiting_review + waiting + under_consult
        capacity_per_hour = round((d.active_doctors * 60.0) / max(d.avg_consult_minutes, 1.0), 1)
        est_clearance_min = round((active_load * d.avg_consult_minutes) / max(d.active_doctors, 1), 1)

        items.append({
            "id": d.id,
            "name": d.name,
            "code": d.code,
            "active_doctors": d.active_doctors,
            "avg_consult_minutes": d.avg_consult_minutes,
            "description": d.description,
            "is_active": d.is_active,
            "queue_stats": {
                "awaiting_review": awaiting_review,
                "waiting": waiting,
                "under_consultation": under_consult,
                "completed": completed,
                "referred_emergency": referred,
                "active_total": active_load,
                "hourly_capacity": capacity_per_hour,
                "estimated_clearance_minutes": est_clearance_min,
            },
        })
    return {"items": items, "total": len(items)}


@router.post("", status_code=status.HTTP_201_CREATED)
def create_department(
    payload: DepartmentCreateRequest,
    db: Session = Depends(get_db),
    user: UserAccount = Depends(require_roles(["admin"])),
):
    if db.query(Department).filter((Department.name == payload.name) | (Department.code == payload.code.upper())).first():
        raise HTTPException(status_code=409, detail="Department name or code already exists.")
    dept = Department(
        name=payload.name.strip(),
        code=payload.code.strip().upper(),
        active_doctors=payload.active_doctors,
        avg_consult_minutes=payload.avg_consult_minutes,
        description=payload.description.strip(),
        is_active=True,
    )
    db.add(dept)
    db.flush()
    db.add(
        AuditLog(
            actor_username=user.username,
            actor_role=user.role,
            action="department_created",
            entity_type="department",
            entity_id=str(dept.id),
            after_state={"name": dept.name, "code": dept.code, "active_doctors": dept.active_doctors},
            details=f"Added department {dept.name} ({dept.code}).",
        )
    )
    db.commit()
    return {"id": dept.id, "name": dept.name, "code": dept.code}


@router.patch("/{department_id}")
def update_department(
    department_id: int,
    payload: DepartmentUpdateRequest,
    db: Session = Depends(get_db),
    user: UserAccount = Depends(require_roles(["admin"])),
):
    dept = db.query(Department).filter(Department.id == department_id).first()
    if not dept:
        raise HTTPException(status_code=404, detail=f"Department #{department_id} not found.")

    before = {
        "active_doctors": dept.active_doctors,
        "avg_consult_minutes": dept.avg_consult_minutes,
        "is_active": dept.is_active,
    }
    if payload.active_doctors is not None:
        dept.active_doctors = payload.active_doctors
    if payload.avg_consult_minutes is not None:
        dept.avg_consult_minutes = payload.avg_consult_minutes
    if payload.is_active is not None:
        dept.is_active = payload.is_active
    if payload.description is not None:
        dept.description = payload.description.strip()

    db.add(
        AuditLog(
            actor_username=user.username,
            actor_role=user.role,
            action="department_updated",
            entity_type="department",
            entity_id=str(dept.id),
            before_state=before,
            after_state={
                "active_doctors": dept.active_doctors,
                "avg_consult_minutes": dept.avg_consult_minutes,
                "is_active": dept.is_active,
            },
            details=f"Updated configuration for {dept.name}.",
        )
    )
    db.commit()
    return {"id": dept.id, "name": dept.name, "active_doctors": dept.active_doctors, "avg_consult_minutes": dept.avg_consult_minutes, "is_active": dept.is_active}
