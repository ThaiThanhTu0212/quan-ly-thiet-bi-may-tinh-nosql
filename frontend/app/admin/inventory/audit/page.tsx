'use client';

import Link from 'next/link';
import { useEffect, useState } from 'react';
import { getInventoryAudit, type InventoryAuditResult, type InventoryAuditStatus } from '@/lib/inventory-api';

const pageSize = 20;
const statusLabels: Record<InventoryAuditStatus, string> = {
  matched: 'Khớp tồn',
  mismatch: 'Lệch tồn',
  untracked: 'Chưa có mốc theo dõi',
  invalid: 'Dữ liệu lỗi',
};
const statusColors: Record<InventoryAuditStatus, string> = {
  matched: 'text-emerald-300', mismatch: 'text-rose-300',
  untracked: 'text-amber-300', invalid: 'text-orange-300',
};
const statuses = Object.keys(statusLabels) as InventoryAuditStatus[];
const field = 'w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2';
const button = 'rounded-lg border border-slate-700 px-3 py-2 disabled:opacity-50';
const formatQuantity = (quantity: number | null) => quantity?.toLocaleString('vi-VN') ?? '—';

export default function InventoryAuditPage() {
  const [sku, setSku] = useState('');
  const [status, setStatus] = useState<InventoryAuditStatus | ''>('');
  const [filters, setFilters] = useState({ sku: '', status: '' as InventoryAuditStatus | '', skip: 0, limit: pageSize });
  const [result, setResult] = useState<InventoryAuditResult | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError('');
    getInventoryAudit(filters, controller.signal)
      .then(data => { if (!controller.signal.aborted) setResult(data); })
      .catch((failure: unknown) => {
        if (!controller.signal.aborted) {
          setError(failure instanceof Error ? failure.message : 'Không tải được kết quả đối soát.');
        }
      })
      .finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [filters]);

  return <div className="space-y-5">
    <Link href="/admin/inventory" className="text-sm text-sky-300 underline">Quản lý kho</Link>
    <header>
      <h1 className="text-3xl font-bold">Đối soát tồn kho</h1>
      <p className="mt-2 text-slate-400">So sánh tồn hệ thống với tổng biến động tính từ mốc theo dõi của từng SKU.</p>
    </header>
    <form className="grid items-end gap-3 rounded-xl border border-slate-700 bg-slate-900 p-4 sm:grid-cols-3" onSubmit={event => {
      event.preventDefault();
      setFilters({ sku: sku.trim(), status, skip: 0, limit: pageSize });
    }}>
      <label className="space-y-1">
        <span>Mã SKU</span>
        <input className={field} value={sku} maxLength={64} onChange={event => setSku(event.target.value)} />
      </label>
      <label className="space-y-1">
        <span>Trạng thái</span>
        <select className={field} value={status} onChange={event => setStatus(event.target.value as InventoryAuditStatus | '')}>
          <option value="">Tất cả</option>
          {statuses.map(value => <option key={value} value={value}>{statusLabels[value]}</option>)}
        </select>
      </label>
      <button className="rounded-lg bg-sky-600 px-4 py-2 font-medium hover:bg-sky-500">Đối soát</button>
    </form>
    {loading && <p role="status">Đang đối soát…</p>}
    {error && <div role="alert" className="rounded-lg border border-rose-800 p-3 text-rose-300">{error}</div>}
    {!loading && !error && result && <>
      <dl className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {statuses.map(value => <div key={value} className="rounded-lg border border-slate-700 bg-slate-900 p-4">
          <dt className="text-sm text-slate-400">{statusLabels[value]}</dt>
          <dd className={`mt-1 text-xl font-semibold ${statusColors[value]}`}>{formatQuantity(result.summary[value])}</dd>
        </div>)}
      </dl>
      <p className="text-sm text-slate-400">Chênh lệch = tồn hệ thống − tồn tính từ sổ kho.</p>
      {result.items.length === 0 ? <p>Không có SKU phù hợp.</p> :
        <div className="overflow-x-auto rounded-xl border border-slate-700 bg-slate-900">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-800 text-slate-300">
              <tr>{['Linh kiện', 'Tồn hệ thống', 'Tồn tính từ sổ', 'Chênh lệch', 'Mốc theo dõi', 'Trạng thái'].map(label =>
                <th key={label} scope="col" className="whitespace-nowrap px-4 py-3">{label}</th>)}</tr>
            </thead>
            <tbody>{result.items.map(item => <tr key={item.sku} className="border-t border-slate-800">
              <td className="min-w-44 px-4 py-3">
                <Link href={'/admin/inventory?sku=' + encodeURIComponent(item.sku)} className="text-sky-300 underline">{item.sku}</Link>
                <p className="text-slate-300">{item.name}</p>
              </td>
              <td className="px-4 py-3">{formatQuantity(item.current_stock)}</td>
              <td className="px-4 py-3">{formatQuantity(item.expected_stock)}</td>
              <td className={`px-4 py-3 ${statusColors[item.status]}`}>{formatQuantity(item.difference)}</td>
              <td className="whitespace-nowrap px-4 py-3">{item.baseline_at ? new Date(item.baseline_at).toLocaleString('vi-VN') : '—'}</td>
              <td className={`whitespace-nowrap px-4 py-3 ${statusColors[item.status]}`}>{statusLabels[item.status]}</td>
            </tr>)}</tbody>
          </table>
        </div>}
      <div className="flex flex-wrap items-center gap-3">
        <button className={button} disabled={filters.skip === 0} onClick={() => setFilters({ ...filters, skip: filters.skip - pageSize })}>Trước</button>
        <span>Trang {Math.floor(filters.skip / pageSize) + 1} / {Math.max(1, Math.ceil(result.total / pageSize))}</span>
        <button className={button} disabled={filters.skip + pageSize >= result.total} onClick={() => setFilters({ ...filters, skip: filters.skip + pageSize })}>Sau</button>
      </div>
    </>}
  </div>;
}
