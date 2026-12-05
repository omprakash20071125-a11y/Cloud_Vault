
from uuid import UUID
from datetime import datetime

from pydantic import BaseModel, Field


class FileUploadInit(BaseModel):
    filename: str = Field(min_length=1, max_length=255)
    content_type: str = Field(min_length=1, max_length=100)
    size_bytes: int = Field(gt=0)
    folder_id: UUID | None = None
    checksum_sha256: str | None = Field(
        default=None,
        pattern=r"^[a-fA-F0-9]{64}$",
    )


class FileUploadInitResponse(BaseModel):
    file_id: UUID
    upload_url: str
    object_key: str
    expires_in: int


class FileUploadComplete(BaseModel):
    file_id: UUID


class FileRenameRequest(BaseModel):
    filename: str = Field(min_length=1, max_length=255)


class FileResponse(BaseModel):
    id: UUID
    original_filename: str
    content_type: str
    size_bytes: int
    status: str
    created_at: datetime

    model_config = {"from_attributes": True}


class FileMoveRequest(BaseModel):
    folder_id: UUID | None = None

class FileListResponse(BaseModel):
    items: list[FileResponse]
    total: int
    limit: int
    offset: int
    has_more: bool