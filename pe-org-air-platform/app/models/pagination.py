from pydantic import BaseModel
from typing import Generic, TypeVar

T = TypeVar("T")

class Page(BaseModel, Generic[T]):
    page: int
    page_size: int
    total: int
    total_pages: int
    items: list[T]