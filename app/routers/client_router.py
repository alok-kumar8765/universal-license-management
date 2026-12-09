from __future__ import annotations

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session
from app.database import get_db
from app.models import AuditLog, User
from app.security import get_current_user, hash_password

router = APIRouter(prefix="/api/v1/clients", tags=["Developer Clients"])


class DeveloperCreateClientRequest(BaseModel):
    username: str = Field(min_length=2, max_length=80)
    email: EmailStr
    password: str = Field(min_length=6, max_length=128)
    full_name: str = Field(min_length=2, max_length=120)
    phone: str = Field(default="", max_length=32)
    address: str = Field(default="", max_length=500)
    location: str = Field(default="", max_length=120)
    region: str = Field(default="IN-UP", min_length=2, max_length=64)


class ClientFullProfileResponse(BaseModel):
    id: int
    username: str
    email: str
    full_name: str
    phone: str
    address: str
    location: str
    region: str
    role: str
    verification_status: str
    is_active: bool
    created_by_user_id: Optional[int]


def _require_developer_or_owner(user: User) -> None:
    if user.role not in ("developer", "owner"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Developer or owner access required",
        )


@router.post("", response_model=ClientFullProfileResponse, status_code=status.HTTP_201_CREATED)
def dev_create_client(
    payload: DeveloperCreateClientRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_developer_or_owner(current_user)
    clean_email = payload.email.lower().strip()
    clean_username = payload.username.strip().lower()

    existing = db.scalar(
        select(User).where(or_(User.email == clean_email, User.username == clean_username))
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Client email or username already exists",
        )

    clean_region = payload.region.strip().upper() or current_user.region or "IN-UP"
    clean_address = payload.address.strip()
    clean_location = payload.location.strip() or clean_address or clean_region

    client_user = User(
        username=clean_username,
        email=clean_email,
        full_name=payload.full_name.strip(),
        phone=payload.phone.strip(),
        address=clean_address,
        location=clean_location,
        region=clean_region,
        password_hash=hash_password(payload.password),
        role="client",
        created_by_user_id=current_user.id,
        verification_status="pending_review",
        is_active=True,
    )
    db.add(client_user)
    db.commit()
    db.refresh(client_user)

    ip = request.client.host if request.client else "unknown"
    db.add(
        AuditLog(
            actor_user_id=current_user.id,
            action="CLIENT_CREATED_BY_DEV",
            detail=(
                f"ClientID={client_user.id} Email={clean_email} "
                f"Region={clean_region} Address={clean_address}"
            ),
            ip_address=ip,
        )
    )
    db.commit()
    return client_user


@router.get("", response_model=list[ClientFullProfileResponse])
def list_my_clients(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_developer_or_owner(current_user)
    if current_user.role == "owner":
        rows = db.scalars(select(User).where(User.role == "client").order_by(User.id.desc())).all()
    else:
        rows = db.scalars(
            select(User)
            .where(User.role == "client", User.created_by_user_id == current_user.id)
            .order_by(User.id.desc())
        ).all()
    return list(rows)


@router.get("/{client_id}", response_model=ClientFullProfileResponse)
def get_client_full_profile(
    client_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_developer_or_owner(current_user)
    client_user = db.get(User, client_id)
    if not client_user or client_user.role != "client":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Client not found")
    if current_user.role == "developer" and client_user.created_by_user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Client does not belong to you")
    return client_user