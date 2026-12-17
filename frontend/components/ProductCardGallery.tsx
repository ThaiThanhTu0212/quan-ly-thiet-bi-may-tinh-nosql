'use client';

import Link from 'next/link';
import { Images } from 'lucide-react';
import { useState } from 'react';
import ProductImage from '@/components/ProductImage';
import motion from './StoreMotion.module.css';

export default function ProductCardGallery({ sku, name, images }: { sku: string; name: string; images?: string[] }) {
  const [index, setIndex] = useState(0);
  const photos = Array.from(new Set((images ?? []).map(image => image.trim()).filter(Boolean)));
  const active = Math.min(index, Math.max(0, photos.length - 1));

  return (
    <>
      <Link href={'/products/' + encodeURIComponent(sku)} className="flex h-full w-full items-center justify-center">
        <span key={photos[active]} className={motion.noticeArrival + ' flex h-full w-full items-center justify-center'}>
          <ProductImage src={photos[active]} alt={photos.length > 1 ? name + ' · ảnh ' + (active + 1) : name}
            className="max-h-full max-w-full object-contain motion-safe:transition-transform motion-safe:group-hover:scale-105" />
        </span>
      </Link>
      {photos.length > 1 && (
        <button type="button" aria-label={'Xem ảnh tiếp theo của ' + name} title="Xem ảnh tiếp theo"
          onClick={() => setIndex((active + 1) % photos.length)}
          className="absolute bottom-2 right-2 inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs font-semibold text-slate-300 hover:border-sky-500 hover:text-sky-300">
          <Images size={15} aria-hidden="true" />
          <span aria-live="polite">{active + 1}/{photos.length}</span>
        </button>
      )}
    </>
  );
}
