'use client';

import Link from 'next/link';
import { useEffect, useState } from 'react';
import { ArrowRight } from 'lucide-react';
import HomeHero from '@/components/HomeHero';
import ProductCard from '@/components/ProductCard';
import ProductCardSkeleton from '@/components/ProductCardSkeleton';
import { getBestSellers, getCategories, type Category, type Product } from '@/lib/api';
import FeaturedCategories from './FeaturedCategories';
import HomeShortcuts from './HomeShortcuts';
import { HomeHelp, HomeProductSearch } from './HomeDiscovery';
import styles from './home.module.css';

export default function HomePage() {
  const [categories, setCategories] = useState<Category[] | null>(null);
  const [products, setProducts] = useState<Product[] | null>(null);
  const [failed, setFailed] = useState<string[]>([]);
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setFailed([]);
    getCategories(controller.signal).then(setCategories).catch(() => {
      if (!controller.signal.aborted) setFailed(current => [...current, 'danh mục']);
    });
    getBestSellers(controller.signal).then(setProducts).catch(() => {
      if (!controller.signal.aborted) setFailed(current => [...current, 'linh kiện bán chạy']);
    });
    return () => controller.abort();
  }, [retry]);

  return (
    <div className={styles.home}>
      <div className="mx-auto max-w-7xl space-y-12 px-4 pb-16 pt-5 sm:px-6 lg:space-y-14 lg:px-8 lg:pt-7">
        <HomeHero />
        <HomeProductSearch />
        <HomeShortcuts />

        {!!failed.length && (
          <div className="flex flex-wrap items-center gap-4 rounded-lg border border-slate-800 p-4 text-sm">
            <p role="alert" className="text-rose-300">Không thể tải {failed.join(' và ')}.</p>
            <button type="button" onClick={() => setRetry(retry + 1)} className="text-sky-300 hover:underline">Thử lại</button>
          </div>
        )}

        <section aria-labelledby="categories-heading" className="space-y-4">
          <h2 id="categories-heading" className={styles.sectionTitle}>Danh mục nổi bật</h2>
          {!categories && !failed.includes('danh mục') && <p role="status" className="text-sm text-slate-400">Đang tải danh mục…</p>}
          {categories?.length === 0 && <p className="text-sm text-slate-400">Chưa có danh mục.</p>}
          {!!categories?.length && <FeaturedCategories categories={categories} />}
        </section>

        <section aria-labelledby="bestsellers-heading" className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 id="bestsellers-heading" className={styles.sectionTitle}>Linh kiện bán chạy</h2>
            <Link href="/products" className="flex items-center gap-2 text-sm text-sky-300 hover:underline">
              Xem tất cả linh kiện <ArrowRight size={16} />
            </Link>
          </div>
          {!products && !failed.includes('linh kiện bán chạy') && <p role="status" className="text-sm text-slate-400">Đang tải linh kiện bán chạy…</p>}
          {products?.length === 0 && <p className="text-sm text-slate-400">Chưa có dữ liệu bán chạy.</p>}
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {!products && !failed.includes('linh kiện bán chạy') &&
              Array.from({ length: 4 }, (_, index) => <ProductCardSkeleton key={index} />)}
            {products?.map(product => (
              <div key={product.sku} className={styles.bestItem}><ProductCard product={product} /></div>
            ))}
          </div>
        </section>

        <Link href="/products" className={styles.promotion} aria-label="Xem ưu đãi linh kiện PC">
          <img src="/images/images_slide/slide1.jpg" alt="Banner khuyến mãi linh kiện PC" className="h-auto w-full" loading="lazy" />
        </Link>
        <HomeHelp />
      </div>
    </div>
  );
}
