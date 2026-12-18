'use client';

import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from 'react';
import Link from 'next/link';
import { CheckCircle2, ShoppingBag, X } from 'lucide-react';
import ProductImage from '@/components/ProductImage';
import { useSession } from '@/components/SessionProvider';
import { getCart, addCartItems, setCartQuantity, removeCartItem, clearCart, type Cart, type Product } from '@/lib/api';
import motion from './StoreMotion.module.css';

const empty: Cart = { items: [], total_amount: 0 };
interface CartContextValue {
  cart: Cart; loading: boolean; busy: boolean; error: string; notice: string; addVersion: number;
  reload: () => Promise<void>;
  add: (items: { sku: string; quantity: number }[]) => Promise<void>;
  update: (sku: string, quantity: number) => Promise<void>;
  remove: (sku: string) => Promise<void>; clear: () => Promise<void>;
}
const Context = createContext<CartContextValue | null>(null);
type CartNotice = { message: string; added?: { product: Product | null; count: number } };

export function CartProvider({ children }: { children: ReactNode }) {
  const { user, pending } = useSession();
  const [cart, setCart] = useState<Cart>(empty);
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState<CartNotice | null>(null);
  const [addVersion, setAddVersion] = useState(0);
  const owner = useRef(user?.id);
  owner.current = user?.id;
  const locked = useRef(false);

  async function reload() {
    const identity = user?.id;
    if (!identity) return;
    setLoading(true);
    try {
      const result = await getCart();
      if (owner.current === identity) { setCart(result); setError(''); }
    } catch (err) {
      if (owner.current === identity) setError((err as Error).message);
      throw err;
    } finally { if (owner.current === identity) setLoading(false); }
  }

  useEffect(() => {
    const request = new AbortController();
    setCart(empty); setError(''); setNotice(null); setAddVersion(0);
    if (pending || !user) { setLoading(false); return; }
    setLoading(true);
    getCart(request.signal).then(data => { if (!request.signal.aborted) setCart(data); })
      .catch(err => { if (!request.signal.aborted) setError(err.message); })
      .finally(() => { if (!request.signal.aborted) setLoading(false); });
    return () => request.abort();
  }, [user?.id, pending]);

  useEffect(() => {
    if (!notice) return;
    const timer = setTimeout(() => setNotice(null), notice.added ? 6500 : 4000);
    return () => clearTimeout(timer);
  }, [notice]);

  async function mutate(action: () => Promise<Cart>, message: string, addedItems?: { sku: string; quantity: number }[]) {
    if (!user) throw new Error('Vui lòng đăng nhập để sử dụng giỏ hàng.');
    if (locked.current) throw new Error('Giỏ hàng đang cập nhật. Vui lòng chờ.');
    locked.current = true; setBusy(true); setError('');
    const identity = user.id;
    try {
      const result = await action();
      if (owner.current === identity) {
        setCart(result);
        const added = addedItems?.length ? {
          product: result.items.find(item => item.sku === addedItems[0].sku)?.product ?? null,
          count: addedItems.reduce((sum, item) => sum + item.quantity, 0),
        } : undefined;
        setNotice({ message, added });
        if (added) setAddVersion(current => current + 1);
      }
    } catch (err) {
      if (owner.current === identity) setError((err as Error).message);
      throw err;
    } finally { locked.current = false; setBusy(false); }
  }

  return (
    <Context.Provider value={{ cart, loading, busy, error, notice: notice?.message || '', addVersion, reload,
      add: items => mutate(() => addCartItems(items), 'Đã thêm linh kiện vào giỏ hàng.', items),
      update: (sku, qty) => mutate(() => setCartQuantity(sku, qty), 'Đã cập nhật số lượng.'),
      remove: sku => mutate(() => removeCartItem(sku), 'Đã xóa linh kiện.'),
      clear: () => mutate(clearCart, 'Đã xóa giỏ hàng.') }}>
      {children}
      {notice && (
        <aside key={notice.added ? addVersion : notice.message}
          className={motion.noticeArrival + ' fixed right-3 top-20 z-50 flex w-[calc(100%-1.5rem)] max-w-sm items-start gap-3 rounded-xl border border-emerald-700 bg-slate-900 p-3 text-sm shadow-2xl sm:right-5'}>
          {notice.added && (
            <div className="grid h-12 w-12 shrink-0 place-items-center rounded-lg border border-slate-800 bg-slate-950 text-emerald-300">
              {notice.added.product?.images?.[0]
                ? <ProductImage src={notice.added.product.images[0]} alt="" className="h-full w-full rounded-lg bg-white object-contain" />
                : <ShoppingBag size={21} aria-hidden="true" />}
            </div>
          )}
          <div className="min-w-0 flex-1">
            <p role="status" className="flex items-start gap-1.5 font-semibold text-emerald-300">
              <CheckCircle2 size={16} className="mt-0.5 shrink-0" aria-hidden="true" />{notice.message}
            </p>
            {notice.added && <>
              <p className="mt-1 truncate text-slate-300">
                {notice.added.count > 1 ? notice.added.count + ' linh kiện' : notice.added.product?.name}
              </p>
              <Link href="/cart" onClick={() => setNotice(null)} className="mt-1.5 inline-block font-semibold text-sky-300 hover:underline">Xem giỏ hàng</Link>
            </>}
          </div>
          <button type="button" aria-label="Đóng thông báo giỏ hàng" onClick={() => setNotice(null)} className="rounded p-1 text-slate-300 hover:bg-slate-800">
            <X size={17} aria-hidden="true" />
          </button>
        </aside>
      )}
    </Context.Provider>
  );
}

export function useCart() {
  const context = useContext(Context);
  if (!context) throw new Error('Giỏ hàng chưa được khởi tạo.');
  return context;
}
