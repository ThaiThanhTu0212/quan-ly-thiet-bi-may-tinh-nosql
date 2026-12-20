'use client';

import { Check, Plus, Search, SlidersHorizontal } from 'lucide-react';
import { useState } from 'react';
import ProductImage from '@/components/ProductImage';
import { buildSlots } from '@/lib/build-slots';
import {
  buildStatusLabels, matchesBuildSearch, normalizeBuildSearch, sortBuildOptions, type BuildOption, type BuildSlot,
} from '@/lib/build-options';

const PAGE_SIZE = 6;
const currency = new Intl.NumberFormat('vi-VN', { style: 'currency', currency: 'VND' });
const fieldClass = 'w-full min-w-0 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm';
const statusColors = {
  compatible: 'text-emerald-300',
  warning: 'text-amber-300',
  unknown: 'text-amber-300',
  incompatible: 'text-rose-300',
  out_of_stock: 'text-rose-300',
};

export default function BuildProductPicker({ options, allOptions, selection, suggesting, suggestionError, showAll, onShowAll, onSelect }: {
  options: BuildOption[];
  allOptions: BuildOption[];
  selection: Record<string, string>;
  suggesting: boolean;
  suggestionError: string;
  showAll: boolean;
  onShowAll: (show: boolean) => void;
  onSelect: (slot: BuildSlot, sku: string, source: HTMLButtonElement) => void;
}) {
  const [query, setQuery] = useState('');
  const [slot, setSlot] = useState('');
  const [brand, setBrand] = useState('');
  const [sort, setSort] = useState('recommended');
  const [limit, setLimit] = useState(PAGE_SIZE);
  const bySlot = options.filter(option => !slot || option.slot === slot);
  const brands = Array.from(new Map(allOptions.flatMap(({ item, slot: itemSlot }) =>
    (!slot || itemSlot === slot) && item.brand?.id ? [[item.brand.id, item.brand.name] as const] : [],
  ))).sort((a, b) => a[1].localeCompare(b[1], 'vi'));
  const activeBrand = brands.some(([id]) => id === brand) ? brand : '';
  const words = normalizeBuildSearch(query).split(/\s+/).filter(Boolean);
  const results = bySlot.filter(({ item }) =>
    (!activeBrand || item.brand?.id === activeBrand) && (!words.length || matchesBuildSearch(item, words)),
  ).sort((a, b) => {
    if (sort === 'price-asc') return a.item.price - b.item.price || sortBuildOptions(a, b);
    if (sort === 'price-desc') return b.item.price - a.item.price || sortBuildOptions(a, b);
    return sortBuildOptions(a, b);
  });

  return (
    <aside id="build-product-picker" aria-labelledby="build-picker-heading"
      className="scroll-mt-20 rounded-2xl border border-sky-800 bg-slate-900 lg:sticky lg:top-20 lg:flex lg:max-h-[calc(100dvh-6rem)] lg:flex-col">
      <div className="space-y-3 border-b border-slate-800 p-4">
        <div className="flex items-center gap-2">
          <SlidersHorizontal size={18} className="text-sky-300" aria-hidden="true" />
          <h2 id="build-picker-heading" className="font-semibold">Gợi ý linh kiện</h2>
        </div>
        <div className="relative">
          <Search size={17} className="pointer-events-none absolute left-3 top-2.5 text-slate-400" aria-hidden="true" />
          <input type="search" aria-label="Tìm linh kiện trong Build PC" placeholder="Tên, SKU, socket, loại RAM…"
            value={query} onChange={event => { setQuery(event.target.value); setLimit(PAGE_SIZE); }}
            className={fieldClass + ' pl-9'} />
        </div>
        <div className="grid grid-cols-2 gap-2">
          <label className="min-w-0 space-y-1 text-xs text-slate-300">
            <span>Loại linh kiện</span>
            <select value={slot} onChange={event => {
              setSlot(event.target.value); setBrand(''); setLimit(PAGE_SIZE);
            }} className={fieldClass}>
              <option value="">Tất cả</option>
              {buildSlots.map(([key, , label]) => <option key={key} value={key}>{label}</option>)}
            </select>
          </label>
          <label className="min-w-0 space-y-1 text-xs text-slate-300">
            <span>Thương hiệu</span>
            <select value={activeBrand} onChange={event => { setBrand(event.target.value); setLimit(PAGE_SIZE); }} className={fieldClass}>
              <option value="">Tất cả</option>
              {brands.map(([id, name]) => <option key={id} value={id}>{name}</option>)}
            </select>
          </label>
        </div>
        <label className="block space-y-1 text-xs text-slate-300">
          <span>Sắp xếp</span>
          <select value={sort} onChange={event => { setSort(event.target.value); setLimit(PAGE_SIZE); }} className={fieldClass}>
            <option value="recommended">Ưu tiên phù hợp</option>
            <option value="price-asc">Giá thấp đến cao</option>
            <option value="price-desc">Giá cao đến thấp</option>
          </select>
        </label>
        <label className="flex items-start gap-2 text-xs leading-relaxed text-slate-300">
          <input type="checkbox" checked={showAll} className="mt-0.5" onChange={event => {
            onShowAll(event.target.checked); setLimit(PAGE_SIZE);
          }} />
          Hiện cả linh kiện xung đột, thiếu thông số hoặc hết hàng
        </label>
      </div>

      <div className="space-y-3 p-4 lg:min-h-0 lg:overflow-y-auto">
        <p role="status" className="text-xs text-slate-400">
          {suggesting ? 'Đang cập nhật độ tương thích…' : results.length + ' linh kiện'}
        </p>
        {suggestionError && <p role="alert" className="text-xs text-amber-300">Chưa kiểm tra được gợi ý. Bạn vẫn có thể tìm và chọn từ danh mục.</p>}
        {results.length === 0 && (
          <p className="rounded-lg border border-slate-800 p-3 text-sm text-slate-400">
            Không tìm thấy linh kiện. Thử đổi từ khóa hoặc nới bộ lọc.
          </p>
        )}
        <ul className="space-y-2">
          {results.slice(0, limit).map(({ item, slot: targetSlot, rec }) => {
            const selected = selection[targetSlot] === item.sku;
            const status = rec?.status ?? (item.stock <= 0 ? 'out_of_stock' : undefined);
            return (
              <li key={item.sku} className="flex items-start gap-2.5 rounded-xl border border-slate-800 bg-slate-950 p-2.5">
                <ProductImage src={item.images?.[0]} alt="" className="h-12 w-12 shrink-0 rounded-lg bg-white object-contain" />
                <div className="min-w-0 flex-1">
                  <p className="break-words text-sm font-semibold">{item.name}</p>
                  <p className="text-xs text-slate-400">{item.sku} · {item.category.name}</p>
                  <p className="mt-1 text-sm font-semibold text-sky-300">{currency.format(item.price)}</p>
                  {status && <p className={'mt-1 text-xs ' + statusColors[status]}>{buildStatusLabels[status]}</p>}
                  {rec?.reasons[0] && <p className="mt-1 text-xs text-slate-400">{rec.reasons[0]}</p>}
                </div>
                <button type="button" disabled={selected || suggesting || item.stock <= 0}
                  aria-label={selected ? item.name + ' đã chọn' : 'Chọn ' + item.name + ' vào cấu hình'}
                  title={selected ? 'Đã chọn' : 'Chọn vào cấu hình'} onClick={event => onSelect(targetSlot, item.sku, event.currentTarget)}
                  className="rounded-lg border border-sky-800 p-2 text-sky-300 hover:bg-sky-950 disabled:opacity-45">
                  {selected ? <Check size={16} aria-hidden="true" /> : <Plus size={16} aria-hidden="true" />}
                </button>
              </li>
            );
          })}
        </ul>
        {results.length > limit && <button type="button" onClick={() => setLimit(current => current + PAGE_SIZE)}
          className="w-full rounded-lg border border-slate-700 py-2 text-sm text-sky-300 hover:bg-slate-800">Xem thêm linh kiện</button>}
      </div>
    </aside>
  );
}
