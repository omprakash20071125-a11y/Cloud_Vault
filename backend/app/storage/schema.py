from pydantic import BaseModel


class StorageUsageResponse(BaseModel):
    storage_quota_bytes: int
    storage_used_bytes: int
    storage_available_bytes: int
    usage_percentage: float