
from uuid import UUID
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class FolderCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    parent_id: UUID | None = None


class FolderRename(BaseModel):
    name: str = Field(min_length=1, max_length=255)


class FolderMove(BaseModel):
    parent_id: UUID | None = None


class FolderResponse(BaseModel):
    id: UUID
    owner_id: UUID
    parent_id: UUID | None
    name: str
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class FileInFolderResponse(BaseModel):
    id: UUID
    original_filename: str
    content_type: str
    size_bytes: int
    status: str
    folder_id: UUID | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class FolderDetailResponse(FolderResponse):
    children: list[FolderResponse]
    files: list[FileInFolderResponse]


class FolderActionResponse(BaseModel):
    message: str
    folder_id: UUID

class FolderListResponse(BaseModel):
    items: list[FolderResponse]
    total: int
    limit: int
    offset: int
    has_more: bool