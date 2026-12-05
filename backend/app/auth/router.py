
from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.database import get_db

from app.auth.schema import (
    UserResponse,
    UserLogin,
    UserRegister,
    TokenResponse,
    RefreshTokenRequest,
    UserProfileUpdate,
    ChangePasswordRequest,
    DeleteAccountRequest,
)

from app.auth.models import User
from app.auth.dependencies import get_current_user

from app.auth.controller import (
    register_user,
    login_user,
    refresh_access_token,
    logout_user,
    update_user_profile,
    change_user_password,
    delete_user_account,
)


router = APIRouter(
    prefix="/auth",
    tags=["Authentication"],
)


@router.get("/")
def auth_route():
    return {
        "message": "Authentication route is working!"
    }


# -------------------------
# Get current user
# -------------------------

@router.get(
    "/me",
    response_model=UserResponse,
    status_code=status.HTTP_200_OK,
)
def get_me(
    current_user: User = Depends(get_current_user),
):
    return current_user


# -------------------------
# Update profile
# -------------------------

@router.patch(
    "/me",
    response_model=UserResponse,
    status_code=status.HTTP_200_OK,
)
def update_profile_route(
    body: UserProfileUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return update_user_profile(body, current_user, db)


# -------------------------
# Change password
# -------------------------

@router.patch(
    "/change-password",
    status_code=status.HTTP_200_OK,
)
def change_password_route(
    body: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return change_user_password(body, current_user, db)


# -------------------------
# Delete account
# -------------------------

@router.delete(
    "/me",
    status_code=status.HTTP_200_OK,
)
def delete_account_route(
    body: DeleteAccountRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return delete_user_account(body, current_user, db)


# -------------------------
# Register
# -------------------------

@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
def register_route(
    body: UserRegister,
    db: Session = Depends(get_db),
):
    return register_user(body, db)


# -------------------------
# Login
# -------------------------

@router.post(
    "/login",
    response_model=TokenResponse,
    status_code=status.HTTP_200_OK,
)
def login_route(
    body: UserLogin,
    db: Session = Depends(get_db),
):
    return login_user(body, db)


# -------------------------
# Refresh token
# -------------------------

@router.post(
    "/refresh",
    response_model=TokenResponse,
    status_code=status.HTTP_200_OK,
)
def refresh_route(
    body: RefreshTokenRequest,
    db: Session = Depends(get_db),
):
    return refresh_access_token(body, db)


# -------------------------
# Logout
# -------------------------

@router.post(
    "/logout",
    status_code=status.HTTP_200_OK,
)
def logout_route(
    body: RefreshTokenRequest,
    db: Session = Depends(get_db),
):
    return logout_user(body, db)
