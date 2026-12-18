'use client';

import Link from 'next/link';
import { ArrowRight, Cpu, Package } from 'lucide-react';
import type { PointerEvent } from 'react';
import styles from './HomeHero.module.css';

const heroActions = [
  { href: '/build-pc', label: 'Start Build Your PC', lang: 'en', icon: Cpu },
  { href: '/products', label: 'Xem linh kiện', lang: 'vi', icon: Package },
];

function pointerPosition(event: PointerEvent<HTMLElement>) {
  if (event.pointerType !== 'mouse' || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return null;

  const element = event.currentTarget;
  const bounds = element.getBoundingClientRect();
  if (!bounds.width || !bounds.height) return null;
  return {
    x: Math.max(0, Math.min(1, (event.clientX - bounds.left) / bounds.width)),
    y: Math.max(0, Math.min(1, (event.clientY - bounds.top) / bounds.height)),
  };
}

function tiltScene(event: PointerEvent<HTMLElement>) {
  const position = pointerPosition(event);
  if (!position) return;
  const { x, y } = position;
  const hero = event.currentTarget;

  hero.style.setProperty('--tilt-x', `${-(y - 0.5) * 16}deg`);
  hero.style.setProperty('--tilt-y', `${(x - 0.5) * 22}deg`);
}

function resetScene(event: PointerEvent<HTMLElement>) {
  event.currentTarget.style.removeProperty('--tilt-x');
  event.currentTarget.style.removeProperty('--tilt-y');
}

function moveButtonLight(event: PointerEvent<HTMLAnchorElement>) {
  const position = pointerPosition(event);
  if (!position) return;
  const button = event.currentTarget;
  button.style.setProperty('--button-x', `${position.x * 100}%`);
  button.style.setProperty('--button-y', `${position.y * 100}%`);
  button.style.setProperty('--button-hue', String(Math.round(185 + position.x * 120)));
  if (!button.dataset.pointerLight) button.dataset.pointerLight = 'true';
}

function resetButtonLight(event: PointerEvent<HTMLAnchorElement>) {
  delete event.currentTarget.dataset.pointerLight;
}

export default function HomeHero() {
  return (
    <section className={styles.hero} aria-labelledby="home-heading"
      onPointerEnter={tiltScene} onPointerMove={tiltScene} onPointerLeave={resetScene} onPointerCancel={resetScene}>
      <div className={styles.copy}>
        <h1 id="home-heading" className={styles.title}>
          Build PC<br /> <span>theo cách của bạn.</span>
        </h1>
        <p className={styles.description}>Khám phá linh kiện, so sánh thông số và kiểm tra độ tương thích khi lên cấu hình.</p>
        <div className={styles.actions}>
          {heroActions.map(({ href, label, lang, icon: Icon }) => (
            <Link key={href} href={href} className={styles.primary} lang={lang}
              onPointerEnter={moveButtonLight} onPointerMove={moveButtonLight}
              onPointerLeave={resetButtonLight} onPointerCancel={resetButtonLight}>
              <span className={styles.primaryLabel}><Icon size={19} aria-hidden="true" /> {label}</span>
              <span className={styles.primaryArrow} aria-hidden="true"><ArrowRight size={17} /></span>
            </Link>
          ))}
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
