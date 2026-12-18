'use client';
import Link from 'next/link';
import { Suspense, useEffect, useRef, useState, type FormEvent } from 'react';
import { useSearchParams } from 'next/navigation';
import { useSession } from '@/components/SessionProvider';
import { type Product } from '@/lib/api';
import { getInventoryHistory, getInventoryProducts, isManualOperation, movementLabels, submitInventory,
  type ManualOperation, type Movement, type MovementType } from '@/lib/inventory-api';
import AdminFeedback from '@/components/AdminFeedback';

const field = 'w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2';
const button = 'rounded-lg bg-sky-600 px-4 py-2 disabled:opacity-50';
function InventoryContent() {
  const { user } = useSession();
  const query = useSearchParams();
  const initialSku = query.get('sku') ?? '';
  const [sku, setSku] = useState(initialSku), [q, setQ] = useState(initialSku);
  const [kind, setKind] = useState<ManualOperation['kind']>('receipt'), [amount, setAmount] = useState('1'), [reason, setReason] = useState('');
  const [products, setProducts] = useState<Product[]>([]), [productsTotal, setProductsTotal] = useState(0), [productPage, setProductPage] = useState(0);
  const [selected, setSelected] = useState<Product | null>(null);
  const [historySku, setHistorySku] = useState(initialSku), [type, setType] = useState(''), [from, setFrom] = useState(''), [to, setTo] = useState('');
  const [movements, setMovements] = useState<Movement[]>([]), [total, setTotal] = useState(0), [page, setPage] = useState(0);
  const [reload, setReload] = useState(0), [loading, setLoading] = useState(true), [productsLoading, setProductsLoading] = useState(true);
  const [busy, setBusy] = useState(false), [error, setError] = useState(''), [historyError, setHistoryError] = useState(''), [productsError, setProductsError] = useState('');
  const [notice, setNotice] = useState(''), [pending, setPending] = useState<ManualOperation | null>(null), [restored, setRestored] = useState(false);
  const lock = useRef(false);
  const storageKey = user?.id ? 'inventory-pending-' + user.id : '';

  useEffect(() => {
    if (!storageKey) return;
    setRestored(false);
    try {
      const saved = sessionStorage.getItem(storageKey);
      const operation: unknown = saved ? JSON.parse(saved) : null;
      if (isManualOperation(operation)) {
        setPending(operation); setSku(operation.sku); setKind(operation.kind);
        setAmount(String(operation.amount)); setReason(operation.reason); setHistorySku(operation.sku);
      } else setPending(null);
    } catch { setError('Không đọc được yêu cầu đang lưu. Hãy đối chiếu lịch sử trước khi tạo thao tác mới.'); }
    setRestored(true);
  }, [storageKey]);

  useEffect(() => {
    const controller = new AbortController(); setProductsLoading(true); setProductsError('');
    const timer = setTimeout(() => getInventoryProducts(q, productPage * 10, controller.signal)
      .then(data => { if (!controller.signal.aborted) { setProducts(data.items); setProductsTotal(data.total); } })
      .catch(e => { if (!controller.signal.aborted) setProductsError(e.message); })
      .finally(() => { if (!controller.signal.aborted) setProductsLoading(false); }), 250);
    return () => { controller.abort(); clearTimeout(timer); };
  }, [q, productPage, reload]);

  useEffect(() => {
    const controller = new AbortController();
    setSelected(null);
    if (sku) getInventoryProducts(sku, 0, controller.signal).then(data => {
      if (!controller.signal.aborted) setSelected(data.items.find(p => p.sku === sku) ?? null);
    }).catch(() => { /* Main catalog error has its own feedback. */ });
    return () => controller.abort();
  }, [sku, reload]);

  useEffect(() => {
    const controller = new AbortController(); setLoading(true); setHistoryError('');
    const start = from ? new Date(from) : null, end = to ? new Date(to) : null;
    if ((start && Number.isNaN(start.getTime())) || (end && Number.isNaN(end.getTime())) || (start && end && start >= end)) {
      setHistoryError('Khoảng thời gian không hợp lệ.'); setLoading(false); return;
    }
    const timer = setTimeout(() => getInventoryHistory({ sku: historySku.trim(), type, from: start?.toISOString(), to: end?.toISOString(), skip: page * 20, limit: 20 }, controller.signal)
      .then(data => { if (!controller.signal.aborted) { setMovements(data.items); setTotal(data.total); } })
      .catch(e => { if (!controller.signal.aborted) setHistoryError(e.message); })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); }), 250);
    return () => { controller.abort(); clearTimeout(timer); };
  }, [historySku, type, from, to, page, reload]);

  async function send(event: FormEvent) {
    event.preventDefault();
    if (lock.current || !restored || !storageKey) return;
    const operation: ManualOperation = pending ?? { sku: sku.trim(), kind, amount: Number(amount), reason: reason.trim(), request_id: crypto.randomUUID() };
    if (!isManualOperation(operation)) { setError('Nhập SKU, số lượng nguyên khác 0 và lý do. Nhập hàng phải có số lượng dương.'); return; }
    lock.current = true; setBusy(true); setError('');
    try {
      // Persist BEFORE the request; failure to persist stops the mutation.
      sessionStorage.setItem(storageKey, JSON.stringify(operation)); setPending(operation);
      const result = await submitInventory(operation);
      sessionStorage.removeItem(storageKey); setPending(null); setReason('');
      setNotice(`${result.replayed ? 'Yêu cầu đã được xử lý trước đó' : 'Đã cập nhật kho'}. Tồn hiện tại: ${result.current_stock ?? 'SKU không còn tồn tại'}. Mã: ${result.movement.movement_id}`);
      setHistorySku(operation.sku); setPage(0); setReload(x => x + 1);
    } catch (e) { setError((e as Error).message + ' Yêu cầu được giữ để thử lại cùng mã.'); }
    finally { lock.current = false; setBusy(false); }
  }
  function newOperation() {
    if (busy) return;
    if (pending && !window.confirm('Yêu cầu cũ có thể đã thành công dù mất phản hồi. Hãy kiểm tra lịch sử và tồn kho trước. Bạn xác nhận đã đối chiếu và muốn tạo thao tác mới?')) return;
    try { if (storageKey) sessionStorage.removeItem(storageKey); }
    catch { setError('Không xóa được yêu cầu lưu. Vui lòng kiểm tra trình duyệt.'); return; }
    setPending(null); setError(''); setReason('');
  }
  return <div className="space-y-6">
    <header className="flex flex-wrap items-start justify-between gap-3">
      <div><h1 className="text-3xl font-bold">Quản lý kho</h1><p className="mt-2 text-slate-400">Nhập hàng và điều chỉnh có lý do. Lịch sử giữ nguyên sau khi ghi nhận.</p></div>
      <Link href="/admin/inventory/audit" className="rounded-lg border border-slate-700 px-4 py-2 text-sky-300 hover:bg-slate-800">Đối soát tồn kho</Link>
    </header>
    <AdminFeedback error={error} notice={notice} clear={() => setNotice('')} />
    <section className="rounded-xl border border-slate-700 bg-slate-900 p-5">
      <h2 className="mb-3 text-xl font-semibold">Chọn linh kiện</h2>
      <label>Tìm tên hoặc SKU<input className={field} value={q} onChange={e => { setQ(e.target.value); setProductPage(0); }} /></label>
      {productsError && <p role="alert" className="text-rose-300">{productsError}</p>}
      {productsLoading ? <p role="status" className="py-4">Đang tải tồn kho…</p> : <ul className="mt-3 divide-y divide-slate-800">{products.map(product => <li key={product.sku} className="flex flex-wrap items-center justify-between gap-3 py-3">
        <div><Link href={'/products/' + encodeURIComponent(product.sku)} className="font-medium text-sky-300">{product.name}</Link><p className="text-sm text-slate-400">{product.sku} · Tồn: {product.stock} · Ngưỡng: {product.min_stock_alert}</p></div>
        <button type="button" disabled={busy || !!pending} onClick={() => { setSku(product.sku); setHistorySku(product.sku); setPage(0); }} className={button}>Chọn</button>
      </li>)}{!products.length && <li className="py-4">Không tìm thấy linh kiện.</li>}</ul>}
      <div className="mt-3 flex items-center gap-4"><button disabled={productPage === 0 || productsLoading} onClick={() => setProductPage(p => p - 1)}>Trước</button><span>{productPage + 1} / {Math.max(1, Math.ceil(productsTotal / 10))}</span><button disabled={productsLoading || (productPage + 1) * 10 >= productsTotal} onClick={() => setProductPage(p => p + 1)}>Sau</button><button onClick={() => setReload(x => x + 1)} className="text-sky-300">Tải lại</button></div>
    </section>
    <form onSubmit={send} className="space-y-4 rounded-xl border border-slate-700 bg-slate-900 p-5">
      <h2 className="text-xl font-semibold">Nhập / điều chỉnh kho</h2>
      {pending && <p role="status" className="break-all rounded-lg bg-amber-950/40 p-3 text-amber-200">Đang giữ yêu cầu {pending.request_id}. Thử lại sẽ giữ nguyên nội dung và mã để tránh ghi trùng.</p>}
      <fieldset disabled={busy || !!pending || !restored} className="grid gap-4 sm:grid-cols-2">
        <label>SKU<input required pattern="[a-zA-Z0-9_-]+" maxLength={64} value={sku} onChange={e => setSku(e.target.value)} className={field} /></label>
        <label>Loại thao tác<select className={field} value={kind} onChange={e => setKind(e.target.value as ManualOperation['kind'])}><option value="receipt">Nhập hàng</option><option value="adjustment">Điều chỉnh tăng / giảm</option></select></label>
        <label>{kind === 'receipt' ? 'Số lượng nhập' : 'Độ lệch (+ tăng, − giảm)'}<input required type="number" step="1" min={kind === 'receipt' ? 1 : -2147483647} max="2147483647" className={field} value={amount} onChange={e => setAmount(e.target.value)} /></label>
        <p className="self-end py-2 text-slate-300">Tồn vừa tải: <strong>{selected?.stock ?? 'Chưa xác định'}</strong></p>
        <label className="sm:col-span-2">Lý do<textarea required maxLength={500} className={field} value={reason} onChange={e => setReason(e.target.value)} /></label>
      </fieldset>
      <div className="flex flex-wrap gap-3"><button disabled={busy || !restored} className={button}>{busy ? 'Đang gửi…' : pending ? 'Thử lại cùng yêu cầu' : 'Xác nhận cập nhật'}</button><button type="button" disabled={busy} onClick={newOperation} className="rounded-lg border border-slate-600 px-4 py-2">Thao tác mới</button></div>
    </form>
    <section className="space-y-4 rounded-xl border border-slate-700 bg-slate-900 p-5">
      <h2 className="text-xl font-semibold">Lịch sử biến động</h2>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <label>SKU<input className={field} value={historySku} onChange={e => { setHistorySku(e.target.value); setPage(0); }} /></label>
        <label>Loại<select className={field} value={type} onChange={e => { setType(e.target.value); setPage(0); }}><option value="">Tất cả</option>{Object.entries(movementLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
        <label>Từ (giờ máy)<input type="datetime-local" className={field} value={from} onChange={e => { setFrom(e.target.value); setPage(0); }} /></label>
        <label>Đến, không bao gồm<input type="datetime-local" className={field} value={to} onChange={e => { setTo(e.target.value); setPage(0); }} /></label>
      </div>
      {historyError && <p role="alert" className="text-rose-300">{historyError}</p>}
      {loading ? <div role="status" className="h-32 animate-pulse rounded-lg bg-slate-800" aria-label="Đang tải lịch sử" /> : !historyError && <div className="overflow-x-auto"><table className="w-full text-left text-sm"><thead><tr>{['Thời gian (VN)', 'SKU / Loại', 'Thay đổi', 'Lý do / Đơn', 'Người xử lý / Mã yêu cầu'].map(label => <th key={label} className="p-3">{label}</th>)}</tr></thead><tbody>{movements.map(item => <tr key={item.movement_id} className="border-t border-slate-800">
        <td className="whitespace-nowrap p-3">{new Date(item.created_at).toLocaleString('vi-VN', { timeZone: 'Asia/Ho_Chi_Minh' })}</td><td className="p-3">{item.sku}<p className="text-slate-400">{movementLabels[item.movement_type as MovementType]}</p></td>
        <td className={'p-3 font-semibold ' + (item.quantity_delta > 0 ? 'text-emerald-300' : 'text-rose-300')}>{item.quantity_delta > 0 ? '+' : ''}{item.quantity_delta}</td><td className="min-w-48 p-3">{item.reason}{item.order_code && <p className="text-sky-300">{item.order_code}</p>}</td><td className="max-w-xs break-all p-3 text-xs">{item.actor_id}<p className="text-slate-400">{item.request_id}</p></td>
      </tr>)}</tbody></table>{!movements.length && <p className="p-4">Chưa có biến động theo bộ lọc.</p>}</div>}
      <div className="flex items-center gap-4"><button disabled={loading || page === 0} onClick={() => setPage(p => p - 1)}>Trước</button><span>{total} bản ghi · Trang {page + 1} / {Math.max(1, Math.ceil(total / 20))}</span><button disabled={loading || (page + 1) * 20 >= total} onClick={() => setPage(p => p + 1)}>Sau</button><button onClick={() => setReload(x => x + 1)} className="text-sky-300">Tải lại</button></div>
    </section>
  </div>;
}

export default function InventoryPage() { return <Suspense fallback={<p role="status">Đang tải quản lý kho…</p>}><InventoryContent /></Suspense>; }
