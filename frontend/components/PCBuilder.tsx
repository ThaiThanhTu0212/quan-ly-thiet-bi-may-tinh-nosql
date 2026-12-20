'use client';
import ProductImage from '@/components/ProductImage';

import { useEffect, useMemo, useRef, useState } from 'react';
import Link from 'next/link';
import { checkPCCompatibility, getBuildRecommendations, type BuildRecommendation, getProducts, getSharedBuild, savePCBuild, type CompatibilityResponse, type Product, type Selection } from '@/lib/api';
import { useCart } from '@/components/CartProvider';
import { useSession } from '@/components/SessionProvider';
import CompatibilityBanner from '@/components/CompatibilityBanner';
import AnimatedBuildTotal from '@/components/AnimatedBuildTotal';
import BuildProductPicker from '@/components/BuildProductPicker';
import BuildCasePreview from '@/components/BuildCasePreview';
import { buildStatusLabels, groupBuildOptions, visibleBuildOptions, type BuildSlot } from '@/lib/build-options';
import { buildSlots as slots } from '@/lib/build-slots';
import caseStyles from './BuildCasePreview.module.css';
import { buildSharePath } from '@/lib/build-share';
import motion from './StoreMotion.module.css';

const money = (price: number) => price.toLocaleString('vi-VN') + ' ₫';

export default function PCBuilder({ shareCode, pickSku = '' }: { shareCode: string; pickSku?: string }) {
  const { user } = useSession();
  const cart = useCart();
  const [products, setProducts] = useState<Product[]>([]);
  const [selection, setSelection] = useState<Record<string, string>>({});
  const [title, setTitle] = useState('Cấu hình PC của tôi');
  const [result, setResult] = useState<CompatibilityResponse | null>(null);
  const [checking, setChecking] = useState(false);
  const [loading, setLoading] = useState(true);
  const [ready, setReady] = useState(false);
  const [error, setError] = useState('');
  const [actionError, setActionError] = useState('');
  const [saving, setSaving] = useState(false);
  const [shareUrl, setShareUrl] = useState('');
  const [copied, setCopied] = useState(false);
  const [retry, setRetry] = useState(0);
  const locked = useRef(false);
  const appliedPick = useRef('');
  const casePreview = useRef<HTMLDivElement>(null);
  const flightId = useRef(0);
  const [flight, setFlight] = useState<{ id: number; slot: BuildSlot; path: string } | null>(null);
  const [suggestions,setSuggestions] = useState<Record<string,BuildRecommendation[]> | null>(null);
  const [suggesting,setSuggesting] = useState(false);
  const [suggestionError,setSuggestionError] = useState('');
  const [showAll,setShowAll] = useState(false);
  const catalogBySku = useMemo(() => new Map(products.map(product => [product.sku, product])), [products]);
  const groupedOptions = useMemo(() => groupBuildOptions(products, suggestions), [products, suggestions]);
  const visibleBySlot = useMemo(() => new Map(slots.map(([slot]) => [
    slot, visibleBuildOptions(groupedOptions.get(slot) ?? [], selection[slot], Boolean(suggestions?.[slot]), showAll),
  ] as const)), [groupedOptions, selection, suggestions, showAll]);

  useEffect(() => {
    const request = new AbortController();
    if (!pickSku) appliedPick.current = '';
    setLoading(true); setError(''); setReady(false);
    async function load() {
      try {
        const first = await getProducts({ limit: 100 }, request.signal);
        const all = [...first.items];
        for (let skip = 100; skip < first.total; skip += 100) {
          const page = await getProducts({ limit: 100, skip }, request.signal);
          all.push(...page.items);
        }
        let chosen: Record<string, string> = {};
        let name = 'Cấu hình PC của tôi';
        if (shareCode) {
          const shared = await getSharedBuild(shareCode, request.signal);
          chosen = Object.fromEntries(Object.entries(shared.components).map(([key, product]) => [key, product.sku]));
          name = shared.title;
        } else {
          try {
            const stored = JSON.parse(sessionStorage.getItem('pc-builder-draft') || '{}');
            chosen = Object.fromEntries(slots.map(([key]) => [key,
              typeof stored.selection?.[key] === 'string' ? stored.selection[key] : ''
            ]));
            name = typeof stored.title === 'string' ? stored.title : name;
          } catch {}
          if (pickSku && appliedPick.current !== pickSku && !request.signal.aborted) {
            const picked = all.find(product => product.sku === pickSku);
            const slot = slots.find(([, category]) => picked?.category.id === category);
            if (slot && picked) {
              chosen[slot[0]] = picked.sku;
              appliedPick.current = pickSku;
            }
          }
        }
        if (!request.signal.aborted) {
          setProducts(all); setSelection(chosen); setTitle(name); setReady(true);
        }
      } catch (err) { if (!request.signal.aborted) setError((err as Error).message); }
      finally { if (!request.signal.aborted) setLoading(false); }
    }
    void load();
    return () => request.abort();
  }, [shareCode, pickSku, retry]);

  useEffect(() => {
    if (!ready) return;
    try { sessionStorage.setItem('pc-builder-draft', JSON.stringify({ selection, title })); } catch {}
  }, [selection, title, ready]);

  useEffect(() => {
    if (!ready) return;
    const controller = new AbortController();
    setResult(null); setChecking(true); setError('');
    const payload: Selection = Object.fromEntries(Object.entries(selection).filter(([, sku]) => sku).map(([slot, sku]) => [slot + '_sku', sku]));
    checkPCCompatibility(payload, controller.signal)
      .then(data => { if (!controller.signal.aborted) setResult(data); })
      .catch(err => { if (!controller.signal.aborted) setError(err.message); })
      .finally(() => { if (!controller.signal.aborted) setChecking(false); });
    return () => controller.abort();
  }, [selection, ready]);

  useEffect(() => {
    if (!ready) return;
    const controller = new AbortController();
    setSuggestions(null); setSuggesting(true); setSuggestionError('');
    const payload: Selection = Object.fromEntries(Object.entries(selection).filter(([,sku])=>sku).map(([slot,sku])=>[slot+'_sku',sku]));
    getBuildRecommendations(payload,controller.signal).then(data=>{if(!controller.signal.aborted)setSuggestions(data.slots);})
      .catch(e=>{if(!controller.signal.aborted)setSuggestionError(e.message);})
      .finally(()=>{if(!controller.signal.aborted)setSuggesting(false);});
    return()=>controller.abort();
  },[selection,ready]);

  function sendLight(slot: BuildSlot, origin: HTMLElement) {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches ||
      !window.CSS?.supports('offset-path', 'path("M 0 0 L 1 1")')) return;
    const target = casePreview.current?.querySelector('[data-case-socket="' + slot + '"]')
      ?? casePreview.current?.querySelector('[data-build-case]');
    if (!target) return;

    const start = origin.getBoundingClientRect();
    const end = target.getBoundingClientRect();
    const x = start.left + start.width / 2;
    const y = start.top + start.height / 2;
    const endX = end.left + end.width / 2;
    const endY = end.top + end.height / 2;
    const lift = Math.min(75, Math.max(24, Math.hypot(endX - x, endY - y) * .18));
    const path = `path("M ${x} ${y} Q ${(x + endX) / 2} ${(y + endY) / 2 - lift} ${endX} ${endY}")`;
    setFlight({ id: ++flightId.current, slot, path });
  }

  function select(slot: BuildSlot, sku: string, origin: HTMLElement) {
    if (sku && sku !== selection[slot]) sendLight(slot, origin);
    setResult(null); setChecking(true); setSuggestions(null);
    setSelection(current => ({ ...current, [slot]: sku }));
    setShareUrl(''); setCopied(false); setActionError('');
  }

  async function save() {
    if (locked.current) return;
    locked.current = true; setSaving(true); setActionError('');
    try {
      setCopied(false);
      const saved = await savePCBuild({ title, components: Object.fromEntries(Object.entries(selection).filter(([, sku]) => sku)) });
      setShareUrl(window.location.origin + buildSharePath(saved.build_code));
    } catch (err) { setActionError((err as Error).message); }
    finally { locked.current = false; setSaving(false); }
  }
  async function addAll() {
    setActionError('');
    try {
      await cart.add(Object.values(selection).filter(Boolean).map(sku => ({ sku, quantity: 1 })));
    } catch (err) { setActionError((err as Error).message); }
  }

  const chosen = Object.values(selection).filter(Boolean);
  const total = Object.entries(selection).reduce((sum, [, sku]) => sum + (products.find(p => p.sku === sku)?.price ?? 0), 0);
  const outOfStock = chosen.some(sku => !products.some(p => p.sku === sku && p.stock > 0));

  return (
    <div className="mx-auto max-w-7xl space-y-5 px-4 py-8 sm:px-6">
      <div className="flex flex-wrap justify-between gap-3"><h1 className="text-3xl font-bold">Build PC</h1>
        <button onClick={() => { setResult(null); setChecking(true); setSelection({}); setShareUrl(''); }} className="text-sm text-slate-400 hover:text-white">Đặt lại cấu hình</button>
      </div>
      {ready && <a href="#build-product-picker" className="inline-block text-sm font-semibold text-sky-300 underline lg:hidden">Tìm và lọc linh kiện gợi ý</a>}
      {shareCode && <p className="text-sm text-sky-300">Đang xem cấu hình chia sẻ. Giá và tồn kho được cập nhật theo danh mục hiện tại.</p>}
      {loading && <p role="status">Đang tải linh kiện…</p>}
      {error && <p role="alert" className="text-rose-300">{error} <button onClick={() => setRetry(retry + 1)} className="underline">Thử lại</button></p>}
      {ready && (
        <>
          <div className="grid items-start gap-5 lg:grid-cols-[minmax(0,1fr)_minmax(19rem,23rem)]">
            <div className="grid min-w-0 gap-4 md:grid-cols-2">
              <div ref={casePreview} className="md:col-span-2"><BuildCasePreview selection={selection} catalog={catalogBySku} /></div>
              {slots.map(([slot, , label]) => {
                const product = catalogBySku.get(selection[slot]);
                const recommendations = suggestions?.[slot];
                const candidates = groupedOptions.get(slot) ?? [];
                const visible = visibleBySlot.get(slot) ?? [];
                const chosenRecommendation = recommendations?.find(r=>r.sku===selection[slot]);
                const slotStatus = chosenRecommendation?.status;
                const slotBorder = slotStatus === 'incompatible' || slotStatus === 'out_of_stock'
                  ? 'border-rose-800' : slotStatus === 'warning' || slotStatus === 'unknown' ? 'border-amber-800' : 'border-sky-800';
                return (
                  <div key={slot} id={'build-slot-' + slot} className="scroll-mt-24 space-y-3 rounded-xl border border-slate-800 bg-slate-900 p-4">
                    <label className="block space-y-2"><span className="font-semibold">{label}</span>
                      <select disabled={suggesting} value={selection[slot] ?? ''} onChange={e => select(slot, e.target.value, e.currentTarget)}
                        className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm">
                        <option value="">Chọn {label}</option>
                        {selection[slot] && !product && <option value={selection[slot]}>{selection[slot]} · Đã ngừng bán</option>}
                        {visible.map(({item,rec}) => <option key={item.sku} value={item.sku}>{item.name} — {money(item.price)}{rec?' — '+buildStatusLabels[rec.status]:item.stock?'':' — Hết hàng'}</option>)}
                      </select>
                    </label>
                    {!visible.length&&<p className="text-xs text-amber-300">Chưa có lựa chọn phù hợp. Bật hiển thị tất cả để xem lý do hoặc thay đổi linh kiện khác.</p>}
                    {recommendations&&candidates.length>visible.length&&<p className="text-xs text-slate-400">Đang ẩn {candidates.length-visible.length} linh kiện chưa phù hợp, thiếu thông số hoặc hết hàng.</p>}
                    {chosenRecommendation&&<ul className={'list-inside list-disc space-y-1 text-xs '+(chosenRecommendation.status==='incompatible'||chosenRecommendation.status==='out_of_stock'?'text-rose-300':chosenRecommendation.status==='unknown'||chosenRecommendation.status==='warning'?'text-amber-300':'text-emerald-300')}>{chosenRecommendation.reasons.map((reason,i)=><li key={i}>{reason}</li>)}</ul>}
                    {product && <div key={product.sku} className={motion.slotArrival + ' flex items-center gap-3 rounded-lg border bg-slate-950 p-2 ' + slotBorder}>
                      <ProductImage src={product.images?.[0]} alt="" className="h-14 w-14 shrink-0 rounded bg-white object-contain" />
                      <div className="text-xs text-slate-400">
                        <p className="mb-1 font-semibold text-slate-100">{product.name}</p>
                        <p>{[product.specs.socket, product.specs.ram_type, product.specs.capacity_gb && product.specs.capacity_gb + ' GB'].filter(Boolean).join(' · ')}</p>
                        <p>{product.stock ? 'Còn ' + product.stock + ' sản phẩm' : 'Hết hàng'}</p>
                      </div>
                    </div>}
                  </div>
                );
              })}
            </div>
            <BuildProductPicker options={Array.from(visibleBySlot.values()).flat()}
              allOptions={Array.from(groupedOptions.values()).flat()} selection={selection} suggesting={suggesting}
              suggestionError={suggestionError} showAll={showAll} onShowAll={setShowAll} onSelect={select} />
          </div>
          {flight && (
            <span key={flight.id} className={caseStyles.flight} data-slot={flight.slot} aria-hidden="true"
              style={{ offsetPath: flight.path }}
              onAnimationEnd={() => setFlight(current => current?.id === flight.id ? null : current)} />
          )}
          <CompatibilityBanner data={result} loading={checking} />
          <div className="space-y-4 rounded-xl border border-slate-800 bg-slate-900 p-5">
            <p className="text-xl font-bold">Tổng chi phí <AnimatedBuildTotal amount={total} /></p>
            {actionError && <p role="alert" className="text-rose-300">{actionError}</p>}
            {!user && <p className="text-sm"><Link href="/login" className="text-sky-300 underline">Đăng nhập</Link> để lưu cấu hình hoặc thêm vào giỏ hàng.</p>}
            <div className="flex flex-wrap gap-3">
              <button disabled={!user || !chosen.length || !result?.is_compatible || checking || cart.busy || outOfStock}
                onClick={addAll} className="rounded-lg bg-sky-600 px-4 py-3 font-semibold disabled:opacity-40">Thêm toàn bộ cấu hình vào giỏ hàng</button>
              <Link href="/cart" className="rounded-lg border border-slate-700 px-4 py-3">Xem giỏ hàng</Link>
            </div>
            {outOfStock && <p className="text-sm text-rose-300">Có linh kiện hết hàng hoặc đã ngừng bán.</p>}
            <div className="flex flex-wrap gap-3">
              <input aria-label="Tên cấu hình" value={title} onChange={e => { setTitle(e.target.value); setShareUrl(''); }} maxLength={100}
                className="min-w-0 flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2" />
              <button disabled={!user || saving || !chosen.length || !title.trim() || checking || !result}
                onClick={save} className="rounded-lg border border-sky-700 px-4 py-2 text-sky-300 disabled:opacity-40">{saving ? 'Đang lưu…' : 'Lưu và chia sẻ'}</button>
            </div>
            {shareUrl && <div className="flex flex-wrap items-center gap-3 text-sm">
              <Link href={shareUrl} className="break-all text-sky-300 underline">{shareUrl}</Link>
              <button onClick={async () => { try { await navigator.clipboard.writeText(shareUrl); setCopied(true); } catch { setActionError('Hãy sao chép liên kết phía trên.'); } }}>{copied ? 'Đã sao chép' : 'Sao chép liên kết'}</button>
            </div>}
          </div>
        </>
      )}
    </div>
  );
}
