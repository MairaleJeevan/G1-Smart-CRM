"""HTTP response envelopes (LLD 3.3.2): ``data`` always, ``meta`` on paged lists, ``warnings``."""

from pydantic import BaseModel, ConfigDict, Field


class Warning(BaseModel):  # the LLD 3.3.4 shape name
    code: str
    message: str


class PageMeta(BaseModel):
    page: int
    page_size: int
    total_items: int
    total_pages: int


class DataEnvelope[T](BaseModel):
    model_config = ConfigDict(frozen=True)
    data: T
    warnings: list[Warning] = Field(default_factory=list)


class PagedEnvelope[T](BaseModel):
    model_config = ConfigDict(frozen=True)
    data: list[T]
    meta: PageMeta
    warnings: list[Warning] = Field(default_factory=list)
