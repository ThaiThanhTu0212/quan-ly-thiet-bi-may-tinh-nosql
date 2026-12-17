import Link from 'next/link';
import { ArrowLeft, CircuitBoard, Cpu, PackageCheck, ShoppingBag } from 'lucide-react';
import type { ReactNode } from 'react';
import styles from './AuthExperience.module.css';

export default function AuthExperience({ register, children }: { register: boolean; children: ReactNode }) {
  return (
    <section className={styles.page} aria-labelledby="auth-heading">
      <div className={styles.layout}>
        <aside className={styles.story}>
          <div className={styles.art} aria-hidden="true">
            <div className={styles.orbit} />
            <div className={styles.orbitCross} />
            <div className={styles.chip}><Cpu size={56} strokeWidth={1.2} /></div>
          </div>
          <div className={styles.storyCopy}>
            <p className={styles.storyTitle}>{register ? 'Bắt đầu xây dựng PC của bạn' : 'Tiếp tục với PC Builder'}</p>
            <ul className={styles.benefits}>
              <li><ShoppingBag size={18} aria-hidden="true" /> Lưu linh kiện trong giỏ hàng của bạn</li>
              <li><PackageCheck size={18} aria-hidden="true" /> Theo dõi trạng thái đơn hàng</li>
            </ul>
          </div>
        </aside>
        <div className={styles.panel}>
          <Link href="/" className={styles.back}><ArrowLeft size={16} aria-hidden="true" /> Trang chủ</Link>
          <nav aria-label="Tài khoản" className={styles.switcher}>
            <Link href="/login" aria-current={register ? undefined : 'page'}>Đăng nhập</Link>
            <Link href="/register" aria-current={register ? 'page' : undefined}>Đăng ký</Link>
          </nav>
          <div className={styles.heading}>
            <CircuitBoard size={22} aria-hidden="true" />
            <h1 id="auth-heading">{register ? 'Tạo tài khoản' : 'Đăng nhập tài khoản'}</h1>
          </div>
          {children}
        </div>
      </div>
    </section>
  );
}
