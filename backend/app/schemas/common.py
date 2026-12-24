"""Shared schema pieces used by several endpoints."""

from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict

ItemT = TypeVar("ItemT")


class ApiModel(BaseModel):
    """
    Base for every schema.

    - `from_attributes` lets a schema be built straight from a database object.
    - `str_strip_whitespace` trims spaces, so "  Website  " is stored as "Website".
    """

    model_config = ConfigDict(from_attributes=True, str_strip_whitespace=True)


class Page(ApiModel, Generic[ItemT]):
    """A page of results plus the total count, so the UI can show 'showing 20 of 134'."""

    items: list[ItemT]
    total: int
