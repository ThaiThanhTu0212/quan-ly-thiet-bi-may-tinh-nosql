'use client';

import { useEffect, useState } from 'react';
import { getProductPriceHistory, type ProductPriceChange } from '@/lib/api';

const money = new Intl.NumberFormat('vi-VN', { style: 'currency', currency: 'VND', maximumFractionDigits: 20 });
const timestamp = new Intl.DateTimeFormat('vi-VN', { timeZone: 'Asia/Ho_Chi_Minh', dateStyle: 'short', timeStyle: 'medium' });

export default function ProductPriceHistory({ sku }: { sku: string }) {
  const [history, setHistory] = useState<ProductPriceChange[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    getProductPriceHistory(sku, controller.signal)
      .then(rows => { if (!controller.signal.aborted) setHistory(rows); })
      .catch(() => { if (!controller.signal.aborted) setFailed(true); });
    return () => controller.abort();
  }, [sku, attempt]);

  function retry() {
    setFailed(false);
    setAttempt(current => current + 1);
  }

  return (
    <section aria-labelledby="price-history-title" className="space-y-4 rounded-xl border border-slate-800 bg-slate-900 p-5">
      <h2 id="price-history-title" className="text-xl font-semibold">Lịch sử giá</h2>
      {failed ? (
        <div className="space-y-2 text-sm text-rose-300">
          <p role="alert">Không thể tải lịch sử giá.</p>
          <button type="button" onClick={retry} className="underline">Thử lại</button>
        </div>
      ) : history === null ? (
        <p role="status" className="text-sm text-slate-400">Đang tải lịch sử giá…</p>
      ) : history.length === 0 ? (
        <p className="text-sm text-slate-400">Chưa có lần đổi giá nào được ghi nhận.</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <caption className="pb-3 text-left text-slate-400">Tối đa 20 lần đổi giá gần nhất</caption>
            <thead>
              <tr>
                <th scope="col" className="pb-2 pr-4">Thời điểm (giờ Việt Nam)</th>
                <th scope="col" className="pb-2 pr-4 text-right">Giá trước</th>
                <th scope="col" className="pb-2 text-right">Giá sau</th>
              </tr>
            </thead>
            <tbody>
              {history.map(change => (
                <tr key={change.id} className="border-t border-slate-800">
                  <td className="whitespace-nowrap py-3 pr-4">
                    <time dateTime={change.changed_at}>{timestamp.format(new Date(change.changed_at))}</time>
                  </td>
                  <td className="whitespace-nowrap py-3 pr-4 text-right tabular-nums">{money.format(change.old_price)}</td>
                  <td className="whitespace-nowrap py-3 text-right tabular-nums">{money.format(change.new_price)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
