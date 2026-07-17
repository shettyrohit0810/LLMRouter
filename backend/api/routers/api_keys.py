"""API key management -- requires a logged-in human user (JWT); creating a
key with a key is deliberately not supported."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.api.auth import service
from backend.api.auth.dependencies import get_current_user
from backend.api.auth.exceptions import APIKeyNotFoundError
from backend.api.schemas.auth import (
    APIKeyCreatedResponse,
    APIKeyCreateRequest,
    APIKeyListResponse,
    APIKeyResponse,
)
from backend.db.models.user import User
from backend.db.session import get_db

router = APIRouter(prefix="/api-keys", tags=["api-keys"])


@router.post("", response_model=APIKeyCreatedResponse, status_code=201)
def create_api_key(
    request: APIKeyCreateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    raw_key, row = service.create_api_key(db, user=user, name=request.name)
    return APIKeyCreatedResponse(
        id=row.id,
        name=row.name,
        key_prefix=row.key_prefix,
        api_key=raw_key,
        created_at=row.created_at,
    )


@router.get("", response_model=APIKeyListResponse)
def list_api_keys(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return APIKeyListResponse(
        api_keys=[APIKeyResponse.model_validate(k) for k in service.list_api_keys(db, user=user)]
    )


@router.delete("/{key_id}", status_code=204)
def revoke_api_key(
    key_id: UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    try:
        service.revoke_api_key(db, user=user, key_id=key_id)
    except APIKeyNotFoundError:
        raise HTTPException(status_code=404, detail="API key not found")
