'use client';

import { useEffect, useRef } from 'react';
import styles from './AmbientPointer.module.css';

const IDLE_DELAY_MS = 500;

export default function AmbientPointer() {
  const layerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const layer = layerRef.current;
    if (!layer) return;

    const motion = window.matchMedia('(prefers-reduced-motion: no-preference)');
    const root = document.documentElement;
    let frame: number | null = null;
    let idleTimer: number | null = null;
    let x = Number.NaN;
    let y = Number.NaN;

    function move(event: PointerEvent) {
      if (event.pointerType !== 'mouse' || !motion.matches) return;
      if (event.clientX === x && event.clientY === y) return;
      x = event.clientX;
      y = event.clientY;
      if (idleTimer !== null) window.clearTimeout(idleTimer);
      idleTimer = window.setTimeout(hide, IDLE_DELAY_MS);
      if (frame !== null) return;

      frame = window.requestAnimationFrame(() => {
        frame = null;
        const horizontal = Math.max(0, Math.min(1, x / Math.max(1, window.innerWidth)));
        const vertical = Math.max(0, Math.min(1, y / Math.max(1, window.innerHeight)));
        if (layer.dataset.visible) layer.dataset.trailing = 'true';
        layer.style.setProperty('--light-x', x + 'px');
        layer.style.setProperty('--light-y', y + 'px');
        layer.style.setProperty('--light-hue', String(Math.round(169 + horizontal * 127 + vertical * 28)));
        layer.dataset.visible = 'true';
      });
    }

    function hide() {
      if (frame !== null) window.cancelAnimationFrame(frame);
      if (idleTimer !== null) window.clearTimeout(idleTimer);
      frame = null;
      idleTimer = null;
      delete layer.dataset.visible;
      delete layer.dataset.trailing;
    }

    window.addEventListener('pointermove', move, { passive: true });
    window.addEventListener('blur', hide);
    root.addEventListener('pointerleave', hide);
    document.addEventListener('visibilitychange', hide);
    motion.addEventListener('change', hide);
    return () => {
      hide();
      window.removeEventListener('pointermove', move);
      window.removeEventListener('blur', hide);
      root.removeEventListener('pointerleave', hide);
      document.removeEventListener('visibilitychange', hide);
      motion.removeEventListener('change', hide);
    };
  }, []);

  return (
    <div ref={layerRef} aria-hidden="true" className={styles.layer}>
      <div className={styles.trail} />
      <div className={styles.light} />
    </div>
  );
}
