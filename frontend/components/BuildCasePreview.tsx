'use client';

import { Cpu, Layers3, MemoryStick, Monitor } from 'lucide-react';
import { useState } from 'react';
import type { Product } from '@/lib/api';
import styles from './BuildCasePreview.module.css';

const positions = [
  { slot: 'cpu', label: 'CPU', icon: Cpu },
  { slot: 'ram', label: 'RAM', icon: MemoryStick },
  { slot: 'gpu', label: 'VGA', icon: Monitor },
] as const;

export default function BuildCasePreview({ selection, catalog }: {
  selection: Readonly<Record<string, string>>;
  catalog: ReadonlyMap<string, Product>;
}) {
  const [exploded, setExploded] = useState(false);
  const parts = positions.map(position => {
    const sku = selection[position.slot];
    return { ...position, sku, product: sku ? catalog.get(sku) : undefined };
  });
  const installed = parts.filter(part => part.product).length;

  return (
    <section className={styles.preview} aria-labelledby="build-case-preview-heading">
      <div className={styles.header}>
        <div>
          <h2 id="build-case-preview-heading" className={styles.title}>Xem trước bộ PC</h2>
          <p className={styles.subtitle}>Mô hình minh họa vị trí CPU, RAM và VGA.</p>
        </div>
        <div className={styles.previewActions}>
          <span className={styles.counter} aria-live="polite">{installed}/3 vị trí đã chọn</span>
          <button type="button" className={styles.explodeButton} aria-pressed={exploded}
            aria-controls="build-case-scene" onClick={() => setExploded(current => !current)}>
            <Layers3 size={15} aria-hidden="true" /> {exploded ? 'Ráp lại' : 'Xem cách lắp'}
          </button>
        </div>
      </div>
      <div className={styles.body}>
        <div id="build-case-scene" className={styles.scene} aria-hidden="true">
          <div className={styles.case} data-build-case data-exploded={exploded}>
            <div className={styles.back} />
            <div className={styles.roof} />
            <div className={styles.front}><i /><i /><i /></div>
            <div className={styles.board} />
            <div className={styles.rails} />
            {parts.map(({ slot, label, product }) => (
              <div key={slot} className={styles.socket} data-case-socket={slot} data-slot={slot} data-filled={Boolean(product)}>
                {product ? (
                  <div key={product.sku} className={styles.part}>
                    <span>{label}</span>
                  </div>
                ) : <span>{label}</span>}
              </div>
            ))}
            <div className={styles.glass} />
          </div>
        </div>
        <ul className={styles.legend} aria-label="Linh kiện trong mô hình">
          {parts.map(({ slot, label, icon: Icon, sku, product }) => (
            <li key={slot}>
              <a href={'#build-slot-' + slot} className={styles.legendLink} data-slot={slot} data-filled={Boolean(product)}>
                <span className={styles.legendIcon}><Icon size={19} aria-hidden="true" /></span>
                <span className={styles.legendText}>
                  <strong>{label}</strong>
                  <span>{product?.name ?? (sku ? 'Không tìm thấy SKU ' + sku : 'Chưa chọn')}</span>
                </span>
              </a>
            </li>
          ))}
        </ul>
      </div>
      {exploded && <p className={styles.subtitle} role="status">
        CPU nằm trên đế cắm của mainboard, RAM gắn vào các khe bên cạnh và VGA nối vào khe PCIe.
      </p>}
    </section>
  );
}
