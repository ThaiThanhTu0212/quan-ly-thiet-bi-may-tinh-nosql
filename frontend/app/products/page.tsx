import { Suspense } from 'react';
import ProductCatalog from '@/components/ProductCatalog';

export default function ProductsPage() {
  return (
    <Suspense fallback={
      <div className="mx-auto max-w-7xl px-4 py-8">
        <h1 className="text-3xl font-bold text-white">Linh kiện PC</h1>
        <p role="status" className="mt-4 text-slate-400">Đang tải linh kiện…</p>
      </div>
    }>
      <ProductCatalog />
    </Suspense>
  );
}
