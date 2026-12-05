
from uuid import UUID
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from sqlalchemy import delete

from pwdlib import PasswordHash

from app.auth.models import User, RefreshToken
from app.files.models import File
from app.folders.models import Folder

from app.auth.schema import (
    UserRegister,
    UserLogin,
    RefreshTokenRequest,
    UserProfileUpdate,
    ChangePasswordRequest,
    DeleteAccountRequest,
)

from app.auth.security import (
    decode_token,
    create_access_token,
    create_refresh_token,
    hash_refresh_token,
)

from app.config import settings
from app.s3_client import s3_client, BUCKET_NAME


password_hash = PasswordHash.recommended()


# -------------------------
# Password utilities
# -------------------------

def hash_password(password: str) -> str:
    return password_hash.hash(password)


def verify_password(password: str, hashed_password: str) -> bool:
    return password_hash.verify(password, hashed_password)


# -------------------------
# User registration
# -------------------------

def register_user(body: UserRegister, db: Session):

    email = str(body.email).strip().lower()
    username = body.username.strip()

    if len(username) < 3:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Username must contain at least 3 characters",
        )

    existing_user = db.query(User).filter(
        (User.email == email) |
        (User.username == username)
    ).first()

    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email or username already exists",
        )

    new_user = User(
        email=email,
        username=username,
        hashed_password=hash_password(body.password),
    )

    try:
        db.add(new_user)
        db.commit()
        db.refresh(new_user)
        return new_user

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email or username already exists",
        )

    except Exception:
        db.rollback()
        raise


# -------------------------
# User login
# -------------------------

def login_user(body: UserLogin, db: Session):

    email = str(body.email).strip().lower()

    user = db.query(User).filter(
        User.email == email
    ).first()

    if not user or not verify_password(
        body.password,
        user.hashed_password,
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is inactive",
        )

    access_token = create_access_token(str(user.id))
    refresh_token = create_refresh_token(str(user.id))

    now = datetime.now(timezone.utc)

    token_record = RefreshToken(
        user_id=user.id,
        token_hash=hash_refresh_token(refresh_token),
        expires_at=now + timedelta(
            days=settings.REFRESH_TOKEN_EXPIRE_DAYS
        ),
    )

    try:
        db.add(token_record)
        db.commit()

    except Exception:
        db.rollback()
        raise

    return {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "token_type": "bearer",
    }


# -------------------------
# Refresh access token
# -------------------------

def refresh_access_token(
    body: RefreshTokenRequest,
    db: Session,
):

    payload = decode_token(body.refresh_token)

    if not payload or payload.get("type") != "refresh":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token",
        )

    try:
        user_id = UUID(payload.get("sub"))
    except (ValueError, TypeError, AttributeError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token",
        )

    token_hash = hash_refresh_token(body.refresh_token)
    now = datetime.now(timezone.utc)

    try:
        token_record = (
            db.query(RefreshToken)
            .filter(
                RefreshToken.token_hash == token_hash,
                RefreshToken.user_id == user_id,
            )
            .with_for_update()
            .first()
        )

        if (
            not token_record
            or token_record.revoked_at is not None
            or token_record.expires_at <= now
        ):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Refresh token is invalid, expired, or revoked",
            )

        user = db.query(User).filter(
            User.id == user_id
        ).first()

        if not user or not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User not found or inactive",
            )

        new_access_token = create_access_token(str(user.id))
        new_refresh_token = create_refresh_token(str(user.id))

        new_token_record = RefreshToken(
            user_id=user.id,
            token_hash=hash_refresh_token(new_refresh_token),
            expires_at=now + timedelta(
                days=settings.REFRESH_TOKEN_EXPIRE_DAYS
            ),
        )

        token_record.revoked_at = now

        db.add(new_token_record)
        db.commit()

        return {
            "access_token": new_access_token,
            "refresh_token": new_refresh_token,
            "token_type": "bearer",
        }

    except HTTPException:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        raise


# -------------------------
# User logout
# -------------------------

def logout_user(
    body: RefreshTokenRequest,
    db: Session,
):

    payload = decode_token(body.refresh_token)

    if not payload or payload.get("type") != "refresh":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token",
        )

    try:
        user_id = UUID(payload.get("sub"))
    except (ValueError, TypeError, AttributeError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token",
        )

    token_hash = hash_refresh_token(body.refresh_token)
    now = datetime.now(timezone.utc)

    try:
        token_record = (
            db.query(RefreshToken)
            .filter(
                RefreshToken.token_hash == token_hash,
                RefreshToken.user_id == user_id,
            )
            .with_for_update()
            .first()
        )

        if (
            not token_record
            or token_record.revoked_at is not None
            or token_record.expires_at <= now
        ):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Refresh token is invalid, expired, or revoked",
            )

        token_record.revoked_at = now
        db.commit()

        return {
            "message": "Successfully logged out"
        }

    except HTTPException:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        raise


# -------------------------
# Update user profile
# -------------------------

def update_user_profile(
    body: UserProfileUpdate,
    current_user: User,
    db: Session,
):

    update_data = body.model_dump(exclude_unset=True)

    if not update_data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="At least one profile field must be provided",
        )

    if "email" in update_data:
        if update_data["email"] is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Email cannot be null",
            )

        update_data["email"] = (
            str(update_data["email"]).strip().lower()
        )

    if "username" in update_data:
        if update_data["username"] is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Username cannot be null",
            )

        update_data["username"] = update_data["username"].strip()

        if len(update_data["username"]) < 3:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Username must contain at least 3 characters",
            )

    try:
        user = (
            db.query(User)
            .filter(User.id == current_user.id)
            .with_for_update()
            .first()
        )

        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found",
            )

        if "email" in update_data:
            existing_email = db.query(User).filter(
                User.email == update_data["email"],
                User.id != user.id,
            ).first()

            if existing_email:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Email is already in use",
                )

        if "username" in update_data:
            existing_username = db.query(User).filter(
                User.username == update_data["username"],
                User.id != user.id,
            ).first()

            if existing_username:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Username is already in use",
                )

        for field, value in update_data.items():
            setattr(user, field, value)

        db.commit()
        db.refresh(user)

        return user

    except HTTPException:
        db.rollback()
        raise

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email or username already exists",
        )

    except Exception:
        db.rollback()
        raise


# -------------------------
# Change password
# -------------------------

def change_user_password(
    body: ChangePasswordRequest,
    current_user: User,
    db: Session,
):

    try:
        user = (
            db.query(User)
            .filter(User.id == current_user.id)
            .with_for_update()
            .first()
        )

        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found",
            )

        if not verify_password(
            body.current_password,
            user.hashed_password,
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Current password is incorrect",
            )

        if body.current_password == body.new_password:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="New password must be different from current password",
            )

        user.hashed_password = hash_password(body.new_password)

        now = datetime.now(timezone.utc)

        db.query(RefreshToken).filter(
            RefreshToken.user_id == user.id,
            RefreshToken.revoked_at.is_(None),
        ).update(
            {RefreshToken.revoked_at: now},
            synchronize_session=False,
        )

        db.commit()

        return {
            "message": "Password changed successfully. Please log in again."
        }

    except HTTPException:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        raise


# -------------------------
# S3 account-object cleanup
# -------------------------

def delete_user_s3_objects(user_id: UUID) -> int:
    """
    Delete every object belonging to a user.

    Objects are stored under:
        users/{user_id}/

    Uses paginated listing and batches of at most 1000 objects.
    Raises an exception if any deletion fails.
    """

    prefix = f"users/{user_id}/"
    continuation_token = None
    deleted_count = 0

    while True:
        params = {
            "Bucket": BUCKET_NAME,
            "Prefix": prefix,
            "MaxKeys": 1000,
        }

        if continuation_token:
            params["ContinuationToken"] = continuation_token

        response = s3_client.list_objects_v2(**params)

        objects = [
            {"Key": item["Key"]}
            for item in response.get("Contents", [])
        ]

        if objects:
            delete_response = s3_client.delete_objects(
                Bucket=BUCKET_NAME,
                Delete={
                    "Objects": objects,
                    "Quiet": True,
                },
            )

            errors = delete_response.get("Errors", [])

            if errors:
                raise RuntimeError(
                    f"Failed to delete {len(errors)} S3 objects"
                )

            deleted_count += len(objects)

        if not response.get("IsTruncated"):
            break

        continuation_token = response.get("NextContinuationToken")

        if not continuation_token:
            raise RuntimeError(
                "S3 pagination returned no continuation token"
            )

    return deleted_count


# -------------------------
# Delete user account
# -------------------------

def delete_user_account(
    body: DeleteAccountRequest,
    current_user: User,
    db: Session,
):

    try:
        # Lock the account row while the deletion is in progress.
        user = (
            db.query(User)
            .filter(User.id == current_user.id)
            .with_for_update()
            .first()
        )

        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found",
            )

        if not verify_password(
            body.password,
            user.hashed_password,
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Incorrect password",
            )

        user_id = user.id

        # Delete S3 objects before deleting database records.
        try:
            deleted_objects = delete_user_s3_objects(user_id)

        except Exception as exc:
            db.rollback()

            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=(
                    "Account deletion could not finish because "
                    "object storage cleanup failed. Your account "
                    "and database records have been retained. "
                    "You can retry the operation."
                ),
            ) from exc

        # Delete dependent records explicitly.
        # This avoids ORM relationship-loading surprises.
        db.execute(
            delete(File).where(
                File.owner_id == user_id
            )
        )

        db.execute(
            delete(Folder).where(
                Folder.owner_id == user_id
            )
        )

        db.execute(
            delete(RefreshToken).where(
                RefreshToken.user_id == user_id
            )
        )

        db.execute(
            delete(User).where(
                User.id == user_id
            )
        )

        db.commit()

        return {
            "message": "Account deleted successfully",
            "deleted_objects": deleted_objects,
        }

    except HTTPException:
        db.rollback()
        raise

    except Exception:
        db.rollback()
        raise
