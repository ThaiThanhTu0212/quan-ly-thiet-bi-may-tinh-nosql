'use client';
import Link from 'next/link';
import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from 'react';
import { addToComparison, type CompareEntry } from '@/lib/comparison';
import type { Product } from '@/lib/api';
import { Scale, X } from 'lucide-react';
import ProductImage from '@/components/ProductImage';
import motion from './StoreMotion.module.css';

function ComparisonDock({ items, remove, clear }: { items: CompareEntry[]; remove: (sku: string) => void; clear: () => void }) {
  return (
    <aside aria-label="Danh sách so sánh"
      className={motion.noticeArrival + ' fixed inset-x-3 bottom-3 z-40 mx-auto flex max-w-xl flex-wrap items-center gap-2 rounded-2xl border border-sky-800 bg-slate-900 p-3 text-sm shadow-2xl sm:bottom-5 sm:gap-3'}>
      <ul className="flex gap-2" aria-label="Linh kiện đã chọn">
        {items.map(item => (
          <li key={item.sku} className={motion.itemArrival}>
            <button type="button" onClick={() => remove(item.sku)} aria-label={'Bỏ ' + (item.name || item.sku)}
              title={item.name || item.sku}
              className="relative flex h-10 w-10 items-center justify-center rounded-lg border border-slate-700 bg-slate-950 text-sky-300 hover:border-sky-500">
              {item.image ? <ProductImage src={item.image} alt="" className="h-full w-full rounded-lg bg-white object-contain" />
                : <Scale size={17} aria-hidden="true" />}
              <X size={13} aria-hidden="true" className="absolute -right-1 -top-1 rounded-full bg-slate-900 text-slate-300" />
            </button>
          </li>
        ))}
      </ul>
      <span className="text-slate-300" aria-live="polite">Đã chọn {items.length}/4</span>
      <div className="ml-auto flex items-center gap-2">
        <button type="button" onClick={clear} className="px-1 py-2 text-slate-300 hover:underline">Bỏ tất cả</button>
        {items.length >= 2
          ? <Link href={'/compare?skus=' + encodeURIComponent(items.map(item => item.sku).join(','))}
              className="rounded-lg bg-sky-600 px-3 py-2 font-semibold text-white">So sánh ngay</Link>
          : <span className="rounded-lg bg-slate-800 px-3 py-2 text-slate-400">Cần 2 linh kiện</span>}
      </div>
    </aside>
  );
}
interface CompareContext { items:CompareEntry[]; ready:boolean; toggle:(p:Product)=>void; remove:(sku:string)=>void; clear:()=>void }
const Context=createContext<CompareContext|null>(null);
export function ComparisonProvider({children}:{children:ReactNode}) {
  const [items,setItems]=useState<CompareEntry[]>([]),[ready,setReady]=useState(false),[message,setMessage]=useState('');
  const current=useRef(items);
  function update(next:CompareEntry[]){current.current=next;setItems(next);}
  useEffect(() => {
    try {
      const stored = JSON.parse(localStorage.getItem('pc-compare-skus') || '[]');
      if (Array.isArray(stored) && stored.length <= 4) {
        let clean: CompareEntry[] = [];
        for (const entry of stored) {
          if (typeof entry?.sku !== 'string' || !entry.sku || entry.sku.length > 64 || typeof entry.category_id !== 'string') throw new Error();
          const result = addToComparison(clean, {
            sku: entry.sku, category_id: entry.category_id,
            name: typeof entry.name === 'string' ? entry.name : undefined,
            image: typeof entry.image === 'string' ? entry.image : undefined,
          });
          if (result.error) throw new Error();
          clean = result.items;
        }
        update(clean);
      }
    } catch {}
    setReady(true);
  }, []);
  useEffect(()=>{if(ready)try{localStorage.setItem('pc-compare-skus',JSON.stringify(items));}catch{}},[items,ready]);
  useEffect(()=>{if(!message)return;const timer=setTimeout(()=>setMessage(''),5000);return()=>clearTimeout(timer);},[message]);
  function toggle(product: Product) {
    const result = addToComparison(current.current, {
      sku: product.sku, category_id: product.category.id, name: product.name, image: product.images?.[0],
    });
    if (result.error) {
      setMessage(result.error);
      return;
    }
    update(result.items);
    setMessage('');
  }
  const remove = (sku: string) => update(current.current.filter(item => item.sku !== sku));
  const clear = () => update([]);
  return <Context.Provider value={{items, ready, toggle, remove, clear}}>{children}
    {message && <p role="status" className="fixed bottom-32 left-3 z-50 max-w-[calc(100%-1.5rem)] rounded-xl border border-sky-800 bg-slate-900 p-4 text-sm text-sky-200 shadow-xl sm:max-w-sm">{message}</p>}
    {ready && items.length > 0 && <ComparisonDock items={items} remove={remove} clear={clear} />}
  </Context.Provider>;
}
export function useComparison(){const context=useContext(Context);if(!context)throw new Error('So sánh chưa được khởi tạo.');return context;}
export function CompareToggle({product}:{product:Product}){const {items,ready,toggle}=useComparison();const selected=items.some(i=>i.sku===product.sku);return <button type="button" disabled={!ready} aria-pressed={selected} onClick={()=>toggle(product)} className={'rounded-lg border px-3 py-2 text-sm '+(selected?'border-sky-500 text-sky-300':'border-slate-700 text-slate-300')}>{selected?'✓ Đã chọn so sánh':'+ So sánh'}</button>;}
