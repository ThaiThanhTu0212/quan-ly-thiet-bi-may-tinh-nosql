import Link from 'next/link';
import { ArrowRight, ChevronDown, CircleHelp, Search } from 'lucide-react';
import styles from './home.module.css';

export function HomeProductSearch() {
  return (
    <form action="/products" method="get" className={styles.discovery} role="search" aria-label="Tìm linh kiện PC">
      <label htmlFor="home-product-search" className={styles.discoveryLabel}>Tìm nhanh linh kiện</label>
      <div className={styles.discoveryControls}>
        <div className={styles.discoveryInput}>
          <Search size={20} aria-hidden="true" />
          <input id="home-product-search" name="q" type="search" maxLength={120} placeholder="Ví dụ: Ryzen 7, Corsair, RTX 3070" />
        </div>
        <button type="submit">Tìm kiếm <ArrowRight size={17} aria-hidden="true" /></button>
      </div>
    </form>
  );
}

const questions = [
  {
    title: 'Kiểm tra hai linh kiện có tương thích thế nào?',
    answer: 'Thêm linh kiện vào cấu hình để xem cảnh báo, chẳng hạn CPU và bo mạch chủ có dùng cùng socket hay không.',
    href: '/build-pc',
    action: 'Mở Build PC',
  },
  {
    title: 'Có thể so sánh bao nhiêu linh kiện?',
    answer: 'Chọn từ 2 đến 4 linh kiện cùng danh mục bằng nút So sánh trên thẻ sản phẩm. Bảng so sánh đặt thông số của chúng cạnh nhau.',
    href: '/products',
    action: 'Chọn linh kiện',
  },
  {
    title: 'Xem đơn hàng sau khi đặt ở đâu?',
    answer: 'Đăng nhập và mở Đơn hàng để xem danh sách đơn, chi tiết linh kiện đã mua và trạng thái xử lý.',
    href: '/account/orders',
    action: 'Xem đơn hàng',
  },
];

export function HomeHelp() {
  return (
    <section className={styles.help} aria-labelledby="home-help-heading">
      <div className={styles.helpIntro}>
        <CircleHelp size={28} aria-hidden="true" />
        <h2 id="home-help-heading" className={styles.sectionTitle}>Câu hỏi thường gặp</h2>
      </div>
      <div className={styles.helpItems}>
        {questions.map(({ title, answer, href, action }) => (
          <details className={styles.helpItem} key={title}>
            <summary>{title} <ChevronDown size={18} aria-hidden="true" /></summary>
            <div className={styles.helpAnswer}>
              <p>{answer}</p>
              <Link href={href}>{action} <ArrowRight size={15} aria-hidden="true" /></Link>
            </div>
          </details>
        ))}
      </div>
    </section>
  );
}
