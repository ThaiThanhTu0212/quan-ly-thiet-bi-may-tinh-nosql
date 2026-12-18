from typing import Dict, Any, List, Optional
from pydantic import BaseModel, Field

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
    price: float
    stock: int = 0
    min_stock_alert: int = 5
    images: List[str] = []
    description: Optional[str] = ""
    specs: Dict[str, Any] = Field(default_factory=dict)

class ProductResponse(ProductBase):
    id: Optional[str] = None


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
