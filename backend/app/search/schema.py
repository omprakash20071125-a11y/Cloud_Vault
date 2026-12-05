
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class SearchFileResponse(BaseModel):
    id: UUID
    original_filename: str
    content_type: str
    size_bytes: int
    status: str
    folder_id: UUID | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class SearchFolderResponse(BaseModel):
    id: UUID
    name: str
    parent_id: UUID | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class SearchResponse(BaseModel):
    query: str

    files: list[SearchFileResponse]
    files_total: int

    folders: list[SearchFolderResponse]
    folders_total: int

    limit: int
    offset: int
    files_has_more: bool
    folders_has_more: bool
