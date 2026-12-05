
from uuid import UUID
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class DeletedFolderResponse(BaseModel):
    id: UUID
    name: str
    parent_id: UUID | None
    deleted_at: datetime

    model_config = ConfigDict(from_attributes=True)


class DeletedFileResponse(BaseModel):
    id: UUID
    original_filename: str
    content_type: str
    size_bytes: int
    folder_id: UUID | None
    deleted_at: datetime

    model_config = ConfigDict(from_attributes=True)


class RecycleBinResponse(BaseModel):
    folders: list[DeletedFolderResponse]
    files: list[DeletedFileResponse]


class RestoreResponse(BaseModel):
    message: str
    item_id: UUID


class PermanentDeleteResponse(BaseModel):
    message: str
    item_id: UUID
