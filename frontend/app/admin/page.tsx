'use client';
import { useCallback, useEffect, useState, type FormEvent } from 'react';
import { apiRequest, type Product } from '@/lib/api';
import { ResponsiveContainer, BarChart, Bar, XAxis, YAxis, Tooltip, CartesianGrid, PieChart, Pie, Cell, Legend } from 'recharts';

type Overview = { total_revenue: number; new_orders: number; total_orders: number; total_products: number; total_users: number; low_stock_count: number };
type Month = { month: string; revenue: number };
type CategoryRevenue = { name: string; revenue: number };
type Top = { sku: string; name: string; total_quantity_sold: number; total_revenue: number };
type ReportState<T> = { status: 'loading' } | { status: 'ready'; data: T } | { status: 'error'; message: string };

const money = (amount: number) => amount.toLocaleString('vi-VN') + ' đ';
const displayDate = (value: string) => value.split('-').reverse().join('/');
const colors = ['#38bdf8', '#34d399', '#a78bfa', '#fbbf24', '#fb7185', '#2dd4bf', '#f97316', '#818cf8'];
const panel = 'min-w-0 space-y-4 rounded-xl border border-slate-800 bg-slate-900 p-5';
const field = 'w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2';
const tooltipStyle = { background: 'var(--background)', borderColor: 'var(--chart-grid)', color: 'var(--foreground)' };

function request<T>(path: string, signal: AbortSignal) {
  return apiRequest<T>('/admin/analytics/' + path, { signal });
}

function useReport<T>(load: (signal: AbortSignal) => Promise<T>) {
  const [state, setState] = useState<ReportState<T>>({ status: 'loading' });
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    load(controller.signal)
      .then(data => {
        if (!controller.signal.aborted) setState({ status: 'ready', data });
      })
      .catch(error => {
        if (!controller.signal.aborted) {
          const message = error instanceof Error ? error.message : 'Không thể tải báo cáo.';
          setState({ status: 'error', message });
        }
      });
    return () => controller.abort();
  }, [load, attempt]);

  function retry() {
    setState({ status: 'loading' });
    setAttempt(current => current + 1);
  }

  return { state, retry };
}

function ReportFeedback({ state, retry }: { state: ReportState<unknown>; retry: () => void }) {
  if (state.status === 'loading') return <p role="status" className="text-sm text-slate-400">Đang tải thống kê…</p>;
  if (state.status === 'error') return (
    <div className="space-y-2 text-sm text-rose-300">
      <p role="alert">{state.message}</p>
      <button type="button" className="underline" onClick={retry}>Thử lại</button>
    </div>
  );
  return null;
}

function SalesReport({ query }: { query: string }) {
  const load = useCallback((signal: AbortSignal) => {
    const topQuery = new URLSearchParams(query);
    topQuery.set('limit', '10');
    const suffix = query ? '?' + query : '';
    return Promise.all([
      request<Overview>('overview' + suffix, signal),
      request<CategoryRevenue[]>('category-revenue' + suffix, signal),
      request<Top[]>('top-selling-products?' + topQuery, signal),
    ]);
  }, [query]);
  const { state, retry } = useReport(load);

  if (state.status !== 'ready') return <ReportFeedback state={state} retry={retry} />;
  const [overview, categories, top] = state.data;

  return (
    <>
      <div className={panel}>
        <h3 className="text-sm text-slate-400">Tổng doanh thu</h3>
        <p className="text-3xl font-bold">{money(overview.total_revenue)}</p>
      </div>
      <div className="grid gap-4 xl:grid-cols-2">
        <section className={panel}>
          <h3 className="font-semibold">Doanh thu theo danh mục</h3>
          {categories.length ? (
            <div className="h-72" aria-label="Biểu đồ doanh thu theo danh mục">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie data={categories} dataKey="revenue" nameKey="name" innerRadius={45} outerRadius={85}>
                    {categories.map((category, index) => <Cell key={category.name} fill={colors[index % colors.length]} />)}
                  </Pie>
                  <Tooltip formatter={(value: number) => money(value)} contentStyle={tooltipStyle} itemStyle={{ color: 'var(--foreground)' }} />
                  <Legend />
                </PieChart>
              </ResponsiveContainer>
            </div>
          ) : <p className="text-sm text-slate-400">Chưa có doanh thu theo danh mục trong phạm vi này.</p>}
        </section>
        <section className={panel}>
          <h3 className="font-semibold">Top 10 linh kiện bán chạy</h3>
          {top.length ? (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead><tr><th className="p-3">Linh kiện</th><th>Đã bán</th><th>Doanh thu</th></tr></thead>
                <tbody>
                  {top.map(product => (
                    <tr key={product.sku} className="border-t border-slate-800">
                      <td className="p-3">{product.name}<p className="text-xs text-slate-400">{product.sku}</p></td>
                      <td>{product.total_quantity_sold}</td>
                      <td className="whitespace-nowrap">{money(product.total_revenue)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : <p className="text-sm text-slate-400">Chưa có lượt bán trong phạm vi này.</p>}
        </section>
      </div>
      <section className={panel}>
        <h3 className="font-semibold">Chỉ số toàn cửa hàng</h3>
        <dl className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-5">
          {[
            ['Tổng đơn', overview.total_orders],
            ['Đơn chờ xác nhận', overview.new_orders],
            ['Linh kiện', overview.total_products],
            ['Người dùng', overview.total_users],
            ['Linh kiện cần nhập kho hiện tại', overview.low_stock_count],
          ].map(([label, value]) => (
            <div key={label}><dt className="text-sm text-slate-400">{label}</dt><dd className="mt-1 text-xl font-bold">{value}</dd></div>
          ))}
        </dl>
      </section>
    </>
  );
}

function MonthlyChart({ year }: { year: number }) {
  const load = useCallback((signal: AbortSignal) => request<Month[]>('monthly-revenue?year=' + year, signal), [year]);
  const { state, retry } = useReport(load);
  if (state.status !== 'ready') return <ReportFeedback state={state} retry={retry} />;
  if (!state.data.some(month => month.revenue)) {
    return <p className="text-sm text-slate-400">Chưa có doanh thu trong năm {year}.</p>;
  }
  return (
    <div className="h-72" aria-label="Biểu đồ doanh thu tháng">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={state.data}>
          <CartesianGrid stroke="var(--chart-grid)" strokeDasharray="3 3" />
          <XAxis dataKey="month" tickFormatter={value => String(value).slice(-2)} stroke="var(--chart-axis)" />
          <YAxis stroke="var(--chart-axis)" tickFormatter={value => (value / 1000000) + 'tr'} />
          <Tooltip formatter={(value: number) => money(value)} contentStyle={tooltipStyle} itemStyle={{ color: 'var(--foreground)' }} />
          <Bar dataKey="revenue" name="Doanh thu" fill="#38bdf8" radius={[4, 4, 0, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

function loadLowStock(signal: AbortSignal) {
  return request<Product[]>('low-stock-alert', signal);
}

function LowStock() {
  const { state, retry } = useReport(loadLowStock);
  return (
    <section className={panel}>
      <h2 className="text-xl font-semibold">Cảnh báo tồn kho hiện tại</h2>
      {state.status !== 'ready' ? <ReportFeedback state={state} retry={retry} /> : (
        <ul>
          {state.data.map(product => (
            <li key={product.sku} className="border-t border-slate-800 py-3 text-sm">
              {product.name} · Còn <strong className="text-amber-300">{product.stock}</strong>, ngưỡng {product.min_stock_alert ?? 5}
            </li>
          ))}
          {!state.data.length && <li className="text-sm text-slate-400">Không có linh kiện ở ngưỡng cảnh báo.</li>}
        </ul>
      )}
    </section>
  );
}

export default function Dashboard() {
  const [todayYear] = useState(() => Number(new Intl.DateTimeFormat('en', { timeZone: 'Asia/Ho_Chi_Minh', year: 'numeric' }).format()));
  const [year, setYear] = useState(todayYear);
  const [start, setStart] = useState('');
  const [end, setEnd] = useState('');
  const [applied, setApplied] = useState({ start: '', end: '', revision: 0 });
  const [formError, setFormError] = useState('');

  function applyPeriod(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (Boolean(start) !== Boolean(end)) {
      setFormError('Vui lòng chọn cả ngày bắt đầu và ngày kết thúc.');
      return;
    }
    if (end < start) {
      setFormError('Ngày kết thúc phải bằng hoặc sau ngày bắt đầu.');
      return;
    }
    setFormError('');
    setApplied(current => ({ start, end, revision: current.revision + 1 }));
  }

  function clearPeriod() {
    setStart('');
    setEnd('');
    setFormError('');
    setApplied(current => ({ start: '', end: '', revision: current.revision + 1 }));
  }

  const query = applied.start ? new URLSearchParams({ start_date: applied.start, end_date: applied.end }).toString() : '';

  return (
    <div className="space-y-6">
      <h1 className="text-3xl font-bold">Tổng quan cửa hàng</h1>
      <section aria-labelledby="sales-report-title" className="space-y-4">
        <form onSubmit={applyPeriod} className={panel}>
          <h2 id="sales-report-title" className="text-xl font-semibold">Báo cáo bán hàng theo kỳ</h2>
          <p className="text-sm text-slate-400">Tính theo ngày tạo của đơn đã giao, theo giờ Việt Nam (UTC+7).</p>
          <div className="flex flex-wrap items-end gap-3">
            <label className="space-y-1 text-sm">
              <span>Ngày bắt đầu</span>
              <input type="date" value={start} onChange={event => { setStart(event.target.value); setFormError(''); }} className={field} />
            </label>
            <label className="space-y-1 text-sm">
              <span>Ngày kết thúc</span>
              <input type="date" value={end} onChange={event => { setEnd(event.target.value); setFormError(''); }} className={field} />
            </label>
            <button type="submit" className="rounded-lg bg-sky-600 px-4 py-2 text-white hover:bg-sky-500">Áp dụng</button>
            <button type="button" onClick={clearPeriod} className="rounded-lg border border-slate-700 px-4 py-2 hover:bg-slate-800">Toàn thời gian</button>
          </div>
          {formError && <p role="alert" className="text-sm text-rose-300">{formError}</p>}
          <p className="text-sm text-slate-400">
            {applied.start ? 'Đang xem từ ' + displayDate(applied.start) + ' đến ' + displayDate(applied.end) : 'Đang xem toàn thời gian.'}
          </p>
        </form>
        <SalesReport key={applied.revision} query={query} />
      </section>
      <div className="grid gap-4 lg:grid-cols-2">
        <section className={panel}>
          <h2 className="text-xl font-semibold">Doanh thu theo tháng</h2>
          <label className="inline-flex flex-wrap items-center gap-3 text-sm">
            Năm của biểu đồ tháng
            <select value={year} onChange={event => setYear(Number(event.target.value))} className="rounded-lg border border-slate-700 bg-slate-950 p-2">
              {Array.from({ length: 8 }, (_, index) => todayYear + 1 - index).map(option => <option key={option}>{option}</option>)}
            </select>
          </label>
          <MonthlyChart key={year} year={year} />
        </section>
        <LowStock />
      </div>
    </div>
  );
}
