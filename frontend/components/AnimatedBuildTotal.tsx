'use client';

import { useEffect, useRef, useState } from 'react';

const currency = new Intl.NumberFormat('vi-VN', { style: 'currency', currency: 'VND' });

export default function AnimatedBuildTotal({ amount }: { amount: number }) {
  const [shown, setShown] = useState(amount);
  const current = useRef(amount);

  useEffect(() => {
    const start = current.current;
    if (start === amount) return;
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      current.current = amount;
      setShown(amount);
      return;
    }
    const started = performance.now();
    let frame = requestAnimationFrame(function tick(now) {
      const progress = Math.min(1, Math.max(0, (now - started) / 360));
      current.current = Math.round(start + (amount - start) * (1 - (1 - progress) ** 3));
      setShown(current.current);
      if (progress < 1) frame = requestAnimationFrame(tick);
    });
    return () => cancelAnimationFrame(frame);
  }, [amount]);

  return (
    <span className="tabular-nums text-sky-300">
      <span aria-hidden="true">{currency.format(shown)}</span>
      <span className="sr-only">{currency.format(amount)}</span>
    </span>
  );
}
