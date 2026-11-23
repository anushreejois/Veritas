from pydantic import BaseModel, ConfigDict


class HealthResponse(BaseModel):
    status: str
    version: str
    database_connected: bool

    model_config = ConfigDict(
        from_attributes=True,
        populate_by_name=True,
    )
