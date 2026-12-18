'use client';

import { useEffect, useMemo, useRef, useState, type FormEvent } from 'react';
import { useSearchParams } from 'next/navigation';
import { ChevronLeft, ChevronRight, Search, SlidersHorizontal, X } from 'lucide-react';
import ProductCard from '@/components/ProductCard';
import ProductCardSkeleton from '@/components/ProductCardSkeleton';
import type { CatalogListResponse } from '@/lib/api';
import {
  BOUND_PARAMS, CATALOG_PARAMS, CATALOG_SORTS, FACET_GROUPS, PAGE_SIZE,
  catalogSearchParams, getCatalogProducts, readCatalogQuery,
  type BoundParam, type CatalogBounds, type CatalogQuery, type FacetGroup,
} from '@/lib/catalog-api';

const SEARCH_DELAY = 350;
const fieldClass = 'w-full min-w-0 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white';
const actionClass = 'min-h-11 rounded-lg border border-slate-700 px-3 py-2 hover:bg-slate-800 disabled:opacity-50';
const facetLabels: Record<FacetGroup, string> = {
  brand: 'Thương hiệu', socket: 'Socket', ram_type: 'Chuẩn RAM', capacity_gb: 'Dung lượng',
};
const sortLabels = {
  relevance: 'Phù hợp nhất', newest: 'Mới nhất', price_asc: 'Giá tăng dần',
  price_desc: 'Giá giảm dần', name: 'Theo tên',
};
const boundLabels: Record<BoundParam, string> = {
  min_price: 'Giá từ', max_price: 'Giá đến', vram_min: 'VRAM tối thiểu (GB)',
  capacity_min: 'Dung lượng tối thiểu (GB)', wattage_min: 'Công suất tối thiểu (W)',
};

function browserQuery() {
  return readCatalogQuery(new URLSearchParams(window.location.search));
}

function navigate(update: (current: CatalogQuery) => CatalogQuery) {
  const current = browserQuery();
  const next = catalogSearchParams(update(current));
  if (next.toString() === catalogSearchParams(current).toString()) return;

  const url = new URL(window.location.href);
  CATALOG_PARAMS.forEach(param => url.searchParams.delete(param));
  next.forEach((value, param) => url.searchParams.append(param, value));
  window.history.pushState(null, '', url);
}

function changeFilters(update: (current: CatalogQuery) => CatalogQuery) {
  navigate(current => ({ ...update(current), skip: 0 }));
}

function boundKey(bounds: CatalogBounds) {
  return BOUND_PARAMS.map(field => bounds[field]).join('|');
}

type RequestState =
  | { key: string; attempt: number; data: CatalogListResponse }
  | { key: string; attempt: number; error: string };

export default function ProductCatalog() {
  const searchParams = useSearchParams();
  const query = useMemo(() => readCatalogQuery(searchParams), [searchParams]);
  const requestKey = catalogSearchParams(query).toString();

  const [searchDraft, setSearchDraft] = useState(query.q);
  const searchTimer = useRef<ReturnType<typeof setTimeout>>();
  const composing = useRef(false);
  const [boundsEdit, setBoundsEdit] = useState<{ base: string; values: CatalogBounds }>();
  const [formError, setFormError] = useState('');
  const [showFilters, setShowFilters] = useState(false);
  const [retry, setRetry] = useState(0);
  const [response, setResponse] = useState<RequestState>();
  const [lastData, setLastData] = useState<CatalogListResponse>();

  useEffect(() => {
    clearTimeout(searchTimer.current);
    setSearchDraft(query.q);
  }, [query.q]);

  useEffect(() => {
    function restoreDrafts() {
      clearTimeout(searchTimer.current);
      setSearchDraft(browserQuery().q);
      setBoundsEdit(undefined);
      setFormError('');
    }
    window.addEventListener('popstate', restoreDrafts);
    return () => {
      clearTimeout(searchTimer.current);
      window.removeEventListener('popstate', restoreDrafts);
    };
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    const isCurrent = () => !controller.signal.aborted &&
      catalogSearchParams(browserQuery()).toString() === requestKey;

    getCatalogProducts(requestKey, controller.signal).then(data => {
      if (!isCurrent()) return;
      setLastData(data);
      setResponse({ key: requestKey, attempt: retry, data });
    }).catch(error => {
      if (!isCurrent()) return;
      const message = error instanceof Error && !(error instanceof TypeError)
        ? error.message : 'Không thể kết nối để tải linh kiện. Vui lòng thử lại.';
      setResponse({ key: requestKey, attempt: retry, error: message });
    });
    return () => controller.abort();
  }, [requestKey, retry]);

  const currentResponse = response?.key === requestKey && response.attempt === retry ? response : undefined;
  const result = currentResponse && 'data' in currentResponse ? currentResponse.data : undefined;
  const error = currentResponse && 'error' in currentResponse ? currentResponse.error : '';
  const loading = !currentResponse;
  const available = result ?? lastData;
  const pages = Math.ceil((result?.total ?? 0) / PAGE_SIZE);
  const page = query.skip / PAGE_SIZE;
  const currentBoundsKey = boundKey(query.bounds);
  const bounds = boundsEdit?.base === currentBoundsKey ? boundsEdit.values : query.bounds;

  function applySearch(value: string) {
    clearTimeout(searchTimer.current);
    const q = value.trim();
    if (q === browserQuery().q) {
      setSearchDraft(q);
      return;
    }
    changeFilters(current => ({ ...current, q }));
  }

  function queueSearch(value: string) {
    setSearchDraft(value);
    clearTimeout(searchTimer.current);
    if (!composing.current) {
      searchTimer.current = setTimeout(() => applySearch(value), SEARCH_DELAY);
    }
  }

  function toggleFacet(group: FacetGroup, value: string) {
    changeFilters(current => {
      const values = current.facets[group];
      const next = values.includes(value) ? values.filter(selected => selected !== value) : [...values, value];
      return { ...current, facets: { ...current.facets, [group]: next } };
    });
  }

  function applyBounds(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const next = readCatalogQuery(new URLSearchParams(bounds)).bounds;
    if (BOUND_PARAMS.some(field => bounds[field] && !next[field])) {
      setFormError('Vui lòng nhập giá trị giới hạn hợp lệ.');
      return;
    }
    if (next.min_price && next.max_price && Number(next.min_price) > Number(next.max_price)) {
      setFormError('Giá từ phải nhỏ hơn hoặc bằng giá đến.');
      return;
    }
    setFormError('');
    setBoundsEdit(undefined);
    if (boundKey(next) !== boundKey(browserQuery().bounds)) {
      changeFilters(current => ({ ...current, bounds: next }));
    }
  }

  function resetFilters() {
    clearTimeout(searchTimer.current);
    setSearchDraft('');
    setBoundsEdit(undefined);
    setFormError('');
    const empty = readCatalogQuery(new URLSearchParams());
    navigate(current => ({ ...empty, sort: current.sort }));
  }

  const category = available?.categories.find(item => item.id === query.category_id);
  const chips: { key: string; label: string; remove: () => void }[] = [];
  if (query.q) chips.push({ key: 'q', label: query.q, remove: () => applySearch('') });
  if (query.category_id) {
    chips.push({
      key: 'category', label: category?.name ?? query.category_id,
      remove: () => changeFilters(current => ({ ...current, category_id: '' })),
    });
  }

  const choices = FACET_GROUPS.map(group => {
    const buckets = new Map((available?.facets[group] ?? []).map(bucket => [String(bucket.value), bucket]));
    for (const value of query.facets[group]) {
      const bucket = buckets.get(value);
      const label = bucket?.label ?? (group === 'capacity_gb' ? `${value} GB` : value);
      if (!bucket) buckets.set(value, { value, label, count: 0 });
      chips.push({ key: `${group}:${value}`, label, remove: () => toggleFacet(group, value) });
    }
    return { group, buckets: Array.from(buckets.values()) };
  });

  for (const field of BOUND_PARAMS) {
    if (!query.bounds[field]) continue;
    const label = `${boundLabels[field]} ${query.bounds[field]}`;
    chips.push({
      key: field, label,
      remove: () => changeFilters(current => ({ ...current, bounds: { ...current.bounds, [field]: '' } })),
    });
  }

  function boundInput(field: BoundParam, step: string) {
    return (
      <label className="block min-w-0 space-y-1 text-sm">
        <span>{boundLabels[field]}</span>
        <input type="number" min={0} step={step} inputMode={step === 'any' ? 'decimal' : 'numeric'}
          className={fieldClass} value={bounds[field]} onChange={event => {
            setFormError('');
            setBoundsEdit({ base: currentBoundsKey, values: { ...bounds, [field]: event.target.value } });
          }} />
      </label>
    );
  }

  return (
    <div className="mx-auto max-w-7xl space-y-5 px-4 py-8 sm:px-6 lg:px-8">
      <header className="flex flex-wrap items-center justify-between gap-4">
        <h1 className="text-3xl font-bold text-white">Linh kiện PC</h1>
        <form className="flex w-full gap-2 sm:max-w-sm" role="search" onSubmit={event => {
          event.preventDefault();
          applySearch(searchDraft);
        }}>
          <input aria-label="Tìm linh kiện" placeholder="Tìm theo tên hoặc hãng" type="search"
            value={searchDraft} maxLength={120} className={fieldClass}
            onCompositionStart={() => { composing.current = true; clearTimeout(searchTimer.current); }}
            onCompositionEnd={event => { composing.current = false; queueSearch(event.currentTarget.value); }}
            onChange={event => queueSearch(event.target.value)} />
          <button type="submit" aria-label="Tìm kiếm" className={actionClass}><Search size={18} /></button>
        </form>
      </header>

      <div className="grid gap-4 lg:grid-cols-[16.5rem_minmax(0,1fr)] lg:gap-6">
        <button type="button" className={`${actionClass} flex items-center justify-center gap-2 lg:hidden`}
          aria-expanded={showFilters} aria-controls="catalog-filters" onClick={() => setShowFilters(value => !value)}>
          <SlidersHorizontal size={18} /> Bộ lọc{chips.length > 0 ? ` (${chips.length})` : ''}
        </button>
        <aside id="catalog-filters" aria-label="Danh mục và bộ lọc"
          className={`${showFilters ? 'block' : 'hidden'} h-fit space-y-4 rounded-xl border border-slate-800 bg-slate-900 p-4 lg:block`}>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="flex items-center gap-2 font-semibold"><SlidersHorizontal size={16} /> Bộ lọc</h2>
            <button type="button" onClick={resetFilters} className="min-h-11 text-sm text-sky-300 hover:underline">Xóa tất cả</button>
          </div>
          <div className="space-y-1 text-sm">
            <label htmlFor="catalog-category">Danh mục</label>
            <select id="catalog-category" value={query.category_id} className={fieldClass} onChange={event => {
              const category_id = event.target.value;
              changeFilters(current => ({ ...current, category_id }));
            }}>
              <option value="">Tất cả danh mục</option>
              {query.category_id && !category && <option value={query.category_id}>{query.category_id}</option>}
              {available?.categories.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
            </select>
          </div>

          {choices.map(({ group, buckets }) => buckets.length > 0 && (
            <fieldset key={group} className="min-w-0 border-t border-slate-800 pt-1">
              <legend className="text-sm font-semibold">{facetLabels[group]}</legend>
              <div className="max-h-60 overflow-y-auto">
                {buckets.map(bucket => {
                  const value = String(bucket.value);
                  return (
                    <label key={value} className="flex min-h-11 items-center gap-2 rounded-lg px-2 text-sm hover:bg-slate-800">
                      <input type="checkbox" checked={query.facets[group].includes(value)}
                        className="h-4 w-4 shrink-0 accent-sky-400" onChange={() => toggleFacet(group, value)} />
                      <span className="min-w-0 flex-1 break-words">{bucket.label}</span>
                      <span className="text-xs tabular-nums text-slate-400">{result ? bucket.count : '…'}</span>
                    </label>
                  );
                })}
              </div>
            </fieldset>
          ))}

          <form onSubmit={applyBounds} className="space-y-3 border-t border-slate-800 pt-4">
            <fieldset className="grid min-w-0 grid-cols-2 gap-2">
              <legend className="mb-1 text-sm font-semibold">Khoảng giá (₫)</legend>
              {boundInput('min_price', 'any')}
              {boundInput('max_price', 'any')}
            </fieldset>
            {boundInput('vram_min', '1')}
            {boundInput('capacity_min', '1')}
            {boundInput('wattage_min', '1')}
            {formError && <p role="alert" className="text-sm text-rose-300">{formError}</p>}
            <button type="submit" className="min-h-11 w-full rounded-lg bg-sky-600 px-3 py-2 text-sm font-semibold hover:bg-sky-500">
              Áp dụng giới hạn
            </button>
          </form>
        </aside>

        <section aria-label="Kết quả tìm kiếm" className="min-w-0 space-y-4">
          {chips.length > 0 && (
            <ul aria-label="Bộ lọc đang chọn" className="flex flex-wrap gap-2">
              {chips.map(chip => (
                <li key={chip.key} className="max-w-full">
                  <button type="button" onClick={chip.remove} aria-label={`Xóa bộ lọc ${chip.label}`}
                    className="inline-flex min-h-11 max-w-full items-center gap-2 rounded-full border border-sky-800 bg-sky-950 px-3 text-sm text-sky-100 hover:bg-sky-900">
                    <span className="min-w-0 break-words">{chip.label}</span><X aria-hidden="true" className="shrink-0" size={15} />
                  </button>
                </li>
              ))}
            </ul>
          )}
          <div className="flex flex-wrap items-center justify-between gap-3 text-sm">
            <p role="status" className="text-slate-400">
              {loading ? 'Đang tải linh kiện…' : result ? `${result.total} linh kiện` : ''}
            </p>
            <div className="flex items-center gap-2">
              <label htmlFor="catalog-sort" className="whitespace-nowrap">Sắp xếp</label>
              <select id="catalog-sort" value={query.sort} className={fieldClass} onChange={event => {
                const sort = CATALOG_SORTS.find(value => value === event.target.value);
                if (sort) navigate(current => ({ ...current, sort, skip: 0 }));
              }}>
                {CATALOG_SORTS.map(value => <option key={value} value={value}>{sortLabels[value]}</option>)}
              </select>
            </div>
          </div>

          {error ? (
            <div className="rounded-xl border border-slate-800 p-5">
              <p role="alert" className="mb-3 text-rose-300">{error}</p>
              <button type="button" className={actionClass} onClick={() => setRetry(attempt => attempt + 1)}>Thử lại</button>
            </div>
          ) : loading ? (
            <div aria-hidden="true" className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
              {Array.from({ length: 6 }, (_, index) => <ProductCardSkeleton key={index} />)}
            </div>
          ) : result?.items.length ? (
            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
              {result.items.map(product => <ProductCard key={product.sku} product={product} />)}
            </div>
          ) : (
            <p className="rounded-xl border border-slate-800 p-8 text-center text-slate-400">Không tìm thấy linh kiện phù hợp.</p>
          )}

          {result && (pages > 1 || page > 0) && (
            <nav aria-label="Phân trang linh kiện" className="flex flex-wrap items-center justify-center gap-3">
              <button type="button" aria-label="Trang trước" disabled={page === 0} className={actionClass}
                onClick={() => navigate(current => ({
                  ...current, skip: Math.max(0, Math.min(current.skip - PAGE_SIZE, (pages - 1) * PAGE_SIZE)),
                }))}><ChevronLeft size={18} /></button>
              <span className="text-sm">{page < pages ? `Trang ${page + 1} / ${pages}` : `Trang ${page + 1}`}</span>
              <button type="button" aria-label="Trang sau" disabled={page >= pages - 1} className={actionClass}
                onClick={() => navigate(current => ({ ...current, skip: current.skip + PAGE_SIZE }))}><ChevronRight size={18} /></button>
            </nav>
          )}
        </section>
      </div>
    </div>
  );
}
