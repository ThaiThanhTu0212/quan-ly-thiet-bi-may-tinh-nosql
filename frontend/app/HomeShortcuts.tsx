import Link from 'next/link';
import { ArrowUpRight, Cpu, Layers3, Scale } from 'lucide-react';
import styles from './home.module.css';

const shortcuts = [
  { href: '/products', label: 'Tìm linh kiện', description: 'Lọc theo danh mục và thông số', icon: Layers3 },
  { href: '/compare', label: 'So sánh linh kiện', description: 'Đặt các lựa chọn cạnh nhau', icon: Scale },
  { href: '/build-pc', label: 'Kiểm tra cấu hình', description: 'Xem độ tương thích khi Build PC', icon: Cpu },
];

export default function HomeShortcuts() {
  return (
    <nav aria-label="Lối tắt mua linh kiện" className={styles.shortcuts}>
      {shortcuts.map(({ href, label, description, icon: Icon }) => (
        <div key={href} className={styles.shortcutEntry}>
          <Link href={href} className={styles.shortcut}>
            <span className={styles.shortcutIcon}><Icon size={22} aria-hidden="true" /></span>
            <span>
              <span className={styles.shortcutLabel}>{label}</span>
              <span className={styles.shortcutDescription}>{description}</span>
            </span>
            <ArrowUpRight size={17} className={styles.shortcutArrow} aria-hidden="true" />
          </Link>
        </div>
      ))}
    </nav>
  );
}
