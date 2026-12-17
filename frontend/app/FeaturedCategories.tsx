'use client';

import Link from 'next/link';
import { ArrowRight } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import ProductImage from '@/components/ProductImage';
import ProductCardSkeleton from '@/components/ProductCardSkeleton';
import { getProducts, type Category, type Product } from '@/lib/api';
import styles from './home.module.css';

const currency = new Intl.NumberFormat('vi-VN', { style: 'currency', currency: 'VND' });

function CategorySkeleton() {
  return (
    <div className={styles.pickGrid} aria-hidden="true">
      {Array.from({ length: 4 }, (_, index) => <ProductCardSkeleton key={index} compact />)}
    </div>
  );
}

function CategoryPicks({ category }: { category: Category }) {
  const [products, setProducts] = useState<Product[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const categoryId = category.id;

  useEffect(() => {
    const controller = new AbortController();
    getProducts({ category_id: categoryId, limit: 4, sort: 'newest' }, controller.signal)
      .then(({ items }) => {
        if (!controller.signal.aborted) setProducts(items);
      })
      .catch(() => {
        if (!controller.signal.aborted) setFailed(true);
      });
    return () => controller.abort();
  }, [categoryId, attempt]);

  if (failed) {
    return (
      <div className={styles.pickStatus}>
        <p role="status">Không thể tải sản phẩm gợi ý.</p>
        <button type="button" onClick={() => {
          setFailed(false);
          setAttempt(current => current + 1);
        }} className="text-sm text-sky-300 hover:underline">Thử lại</button>
      </div>
    );
  }

  if (!products) return <><p role="status" className="sr-only">Đang tải sản phẩm gợi ý.</p><CategorySkeleton /></>;
  if (products.length === 0) return <p role="status" className={styles.pickStatus}>Danh mục này chưa có sản phẩm.</p>;

  return (
    <ul className={styles.pickGrid}>
      {products.map(product => (
        <li key={product.sku} className="min-w-0">
          <Link href={'/products/' + encodeURIComponent(product.sku)} className={styles.pickCard}>
            <div className={styles.pickMedia}>
              <ProductImage src={product.images?.[0]} alt="" className={styles.pickImage} />
            </div>
            <div className={styles.pickDetails}>
              <p className={styles.pickName}>{product.name}</p>
              <span className={styles.pickPrice}>{currency.format(product.price)}</span>
            </div>
          </Link>
        </li>
      ))}
    </ul>
  );
}

function CategoryShelf({ category, id }: { category: Category; id: string }) {
  const panelRef = useRef<HTMLElement>(null);
  const [entered, setEntered] = useState(false);

  useEffect(() => {
    const panel = panelRef.current;
    if (!panel || entered) return;
    if (!('IntersectionObserver' in window)) {
      setEntered(true);
      return;
    }

    const observer = new IntersectionObserver(([entry]) => {
      if (!entry.isIntersecting) return;
      setEntered(true);
      observer.disconnect();
    }, { rootMargin: '420px 0px' });
    observer.observe(panel);
    return () => observer.disconnect();
  }, [entered]);

  return (
    <article id={id} ref={panelRef} className={styles.categoryShelf} onFocus={() => setEntered(true)}>
      <div className={styles.pickHeading}>
        <h3>{category.name}</h3>
        <Link href={'/products?category_id=' + encodeURIComponent(category.id)} className={styles.pickAll}>
          Xem cả danh mục <ArrowRight size={16} aria-hidden="true" />
        </Link>
      </div>
      {entered ? <CategoryPicks category={category} /> : <CategorySkeleton />}
    </article>
  );
}

export default function FeaturedCategories({ categories }: { categories: Category[] }) {
  return (
    <>
      <nav aria-label="Đến nhóm linh kiện" className={styles.categoryIndex}>
        {categories.map((category, index) => (
          <a key={category.id} href={'#featured-category-' + index}>{category.name}</a>
        ))}
      </nav>
      <div className={styles.categoryGallery}>
        {categories.map((category, index) => (
          <CategoryShelf key={category.id} category={category} id={'featured-category-' + index} />
        ))}
      </div>
    </>
  );
}
