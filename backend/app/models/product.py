from datetime import datetime
from typing import Annotated, Dict, Any, List, Optional

from bson.decimal128 import Decimal128
from pydantic import BaseModel, BeforeValidator, Field


def decode_catalog_price(value):
    return float(value.to_decimal()) if isinstance(value, Decimal128) else value


CatalogPrice = Annotated[float, BeforeValidator(decode_catalog_price)]

class CategoryEmbedded(BaseModel):
    id: str
    name: str

class BrandEmbedded(BaseModel):
    id: str
    name: str

class ProductBase(BaseModel):
    sku: str
    name: str
    category: CategoryEmbedded
    brand: BrandEmbedded
    price: CatalogPrice
    stock: int = 0
    min_stock_alert: int = 5
    images: List[str] = []
    description: Optional[str] = ""
    specs: Dict[str, Any] = Field(default_factory=dict)

class ProductResponse(ProductBase):
    id: Optional[str] = None


class ProductPriceChange(BaseModel):
    id: str
    sku: str
    old_price: CatalogPrice
    new_price: CatalogPrice
    changed_at: datetime


class FacetBucket(BaseModel):
    value: str | int
    label: str
    count: int = Field(ge=0)


class ProductFacets(BaseModel):
    brand: list[FacetBucket] = Field(default_factory=list)
    socket: list[FacetBucket] = Field(default_factory=list)
    ram_type: list[FacetBucket] = Field(default_factory=list)
    capacity_gb: list[FacetBucket] = Field(default_factory=list)


class ProductListResponse(BaseModel):
    total: int
    items: List[ProductResponse]
    categories: Optional[List[CategoryEmbedded]] = []
    brands: Optional[List[BrandEmbedded]] = []
    spec_options: Dict[str, List[str | int]] = Field(default_factory=dict)
    facets: ProductFacets = Field(default_factory=ProductFacets)
