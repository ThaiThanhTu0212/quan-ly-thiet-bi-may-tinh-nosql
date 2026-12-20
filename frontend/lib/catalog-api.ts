import { apiRequest, type CatalogListResponse, type ProductFacets } from '@/lib/api';

export const PAGE_SIZE = 9;
export const CATALOG_SORTS = ['relevance', 'newest', 'price_asc', 'price_desc', 'name'] as const;
export const FACET_PARAMS = {
  brand: 'brand_id',
  socket: 'socket',
  ram_type: 'ram_type',
  capacity_gb: 'capacity_gb',
} as const;
export const BOUND_PARAMS = ['min_price', 'max_price', 'vram_min', 'capacity_min', 'wattage_min'] as const;

export type FacetGroup = keyof ProductFacets;
export type CatalogSort = typeof CATALOG_SORTS[number];
export type BoundParam = typeof BOUND_PARAMS[number];
export type CatalogBounds = Record<BoundParam, string>;
export type CatalogQuery = {
  category_id: string;
  q: string;
  facets: Record<FacetGroup, string[]>;
  bounds: CatalogBounds;
  sort: CatalogSort;
  skip: number;
};

export const FACET_GROUPS = Object.keys(FACET_PARAMS) as FacetGroup[];
export const CATALOG_PARAMS = ['category_id', 'q', 'sort', 'skip', ...Object.values(FACET_PARAMS), ...BOUND_PARAMS];
const MAX_INT64 = '9223372036854775807';

function unsignedInteger(value: string): string {
  if (!/^\d+$/.test(value)) return '';
  const normalized = value.replace(/^0+(?=\d)/, '');
  return normalized.length < MAX_INT64.length ||
    (normalized.length === MAX_INT64.length && normalized <= MAX_INT64) ? normalized : '';
}

export function readCatalogQuery(params: Pick<URLSearchParams, 'get' | 'getAll'>): CatalogQuery {
  const sort = CATALOG_SORTS.find(value => value === params.get('sort')) ?? 'relevance';
  const offset = Number(unsignedInteger(params.get('skip') ?? ''));
  const skip = Number.isSafeInteger(offset) ? Math.floor(offset / PAGE_SIZE) * PAGE_SIZE : 0;

  const facets = {} as CatalogQuery['facets'];
  for (const group of FACET_GROUPS) {
    const values = params.getAll(FACET_PARAMS[group]);
    facets[group] = Array.from(new Set(values.map(value => group === 'capacity_gb' ? unsignedInteger(value) : value)
      .filter(value => value !== '' && (group !== 'capacity_gb' || value !== '0'))));
  }

  const bounds = {} as CatalogBounds;
  for (const field of BOUND_PARAMS) {
    const raw = params.get(field) ?? '';
    if (field === 'min_price' || field === 'max_price') {
      const value = Number(raw);
      bounds[field] = raw.trim() && Number.isFinite(value) && value >= 0 ? String(value) : '';
    } else {
      bounds[field] = unsignedInteger(raw);
    }
  }

  return {
    category_id: params.get('category_id') ?? '',
    q: (params.get('q') ?? '').trim().slice(0, 120),
    facets,
    bounds,
    sort,
    skip,
  };
}

export function catalogSearchParams(query: CatalogQuery): URLSearchParams {
  const params = new URLSearchParams();
  if (query.category_id) params.set('category_id', query.category_id);
  if (query.q) params.set('q', query.q);
  for (const group of FACET_GROUPS) {
    for (const value of query.facets[group]) params.append(FACET_PARAMS[group], value);
  }
  for (const field of BOUND_PARAMS) {
    if (query.bounds[field] !== '') params.set(field, query.bounds[field]);
  }
  if (query.sort !== 'relevance') params.set('sort', query.sort);
  if (query.skip) params.set('skip', String(query.skip));
  return params;
}

export function comparisonCategoryHref(params: Pick<URLSearchParams, 'get' | 'getAll'>, categoryId: string) {
  const current = readCatalogQuery(params);
  const query = {
    ...current, category_id: categoryId, skip: 0,
    facets: { brand: current.facets.brand, socket: [], ram_type: [], capacity_gb: [] },
    bounds: { min_price: current.bounds.min_price, max_price: current.bounds.max_price, vram_min: '', capacity_min: '', wattage_min: '' },
  };
  const search = catalogSearchParams(query).toString();
  return search ? '/products?' + search : '/products';
}

export async function getCatalogProducts(filters: string, signal: AbortSignal): Promise<CatalogListResponse> {
  const params = new URLSearchParams(filters);
  params.set('limit', String(PAGE_SIZE));
  const data = await apiRequest<CatalogListResponse>(`/products?${params.toString()}`, { signal });
  if (!Array.isArray(data?.items) || !Array.isArray(data.categories) || !Number.isInteger(data.total) ||
      !FACET_GROUPS.every(group => Array.isArray(data.facets?.[group]))) {
    throw new Error('Máy chủ chưa trả dữ liệu bộ lọc danh mục. Vui lòng thử lại.');
  }
  return data;
}
