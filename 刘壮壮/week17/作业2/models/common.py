"""Base classes shared by all project data models."""
from pydantic import BaseModel, ConfigDict


class FlexibleModel(BaseModel):
    """Allow provider metadata to evolve without dropping unknown fields."""
    model_config = ConfigDict(extra="allow")
