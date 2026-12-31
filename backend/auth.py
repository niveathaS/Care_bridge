from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from database import get_db
from models import User

from security import (
    verify_password,
    create_access_token,
    decode_access_token
)

router = APIRouter()

oauth2_scheme = OAuth2PasswordBearer(
    tokenUrl="/login"
)


# --------------------------------
# LOGIN ENDPOINT
# --------------------------------

@router.post("/login")
def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db)
):

    user = db.query(User).filter(
        User.email == form_data.username
    ).first()

    if not user or not verify_password(
        form_data.password,
        user.password_hash
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid username or password"
        )

    token = create_access_token(
        user.id,
        user.role
    )

    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "name": user.name,
            "username": user.email,
            "role": user.role
        }
    }


# --------------------------------
# CURRENT USER AUTHENTICATION
# --------------------------------

def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db)
):

    try:
        payload = decode_access_token(token)
        user_id = int(payload["sub"])

    except Exception:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired token"
        )

    user = db.query(User).filter(
        User.id == user_id
    ).first()

    if not user or user.role != payload.get("role"):
        raise HTTPException(
            status_code=401,
            detail="Invalid user session"
        )

    return user

def require_nurse(current_user: User = Depends(get_current_user)):
    if current_user.role != "nurse":
        raise HTTPException(status_code=403, detail="Nurse access is required")
    return current_user

@router.get("/me")
def current_session(user: User = Depends(get_current_user)):
    return {"id": user.id, "name": user.name, "username": user.email, "role": user.role}