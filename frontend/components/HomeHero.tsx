'use client';

import Link from 'next/link';
import { ArrowRight, Cpu } from 'lucide-react';
import type { PointerEvent } from 'react';
import styles from './HomeHero.module.css';

function tiltScene(event: PointerEvent<HTMLElement>) {
  if (event.pointerType !== 'mouse' || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;

  const hero = event.currentTarget;
  const bounds = hero.getBoundingClientRect();
  const x = (event.clientX - bounds.left) / bounds.width - 0.5;
  const y = (event.clientY - bounds.top) / bounds.height - 0.5;

  hero.style.setProperty('--tilt-x', `${-y * 16}deg`);
  hero.style.setProperty('--tilt-y', `${x * 22}deg`);
}

function resetScene(event: PointerEvent<HTMLElement>) {
  event.currentTarget.style.removeProperty('--tilt-x');
  event.currentTarget.style.removeProperty('--tilt-y');
}

export default function HomeHero() {
  return (
    <section className={styles.hero} aria-labelledby="home-heading" onPointerMove={tiltScene} onPointerLeave={resetScene}>
      <div className={styles.copy}>
        <h1 id="home-heading" className={styles.title}>
          Build PC<br /> <span>theo cách của bạn.</span>
        </h1>
        <p className={styles.description}>Khám phá linh kiện, so sánh thông số và kiểm tra độ tương thích khi lên cấu hình.</p>
        <div className={styles.actions}>
          <Link href="/build-pc" className={styles.primary}>
            <Cpu size={19} aria-hidden="true" /> Bắt đầu Build PC
          </Link>
          <Link href="/products" className={styles.secondary}>
            Xem linh kiện <ArrowRight size={17} aria-hidden="true" />
          </Link>
        </div>
      </div>

      <div className={styles.visual} aria-hidden="true">
        <div className={styles.halo} />
        <div className={styles.orbits} />
        <div className={styles.camera}>
          <div className={styles.motion}>
            <div className={styles.chip}>
              <div className={styles.edges}><i /><i /><i /><i /></div>
              <div className={styles.board}>
                <div className={styles.contacts} />
              </div>
              <div className={styles.substrate} />
              <div className={styles.socket} />
              <div className={styles.cap}>
                <div className={styles.core}>
                  <Cpu size={55} strokeWidth={1.15} />
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
