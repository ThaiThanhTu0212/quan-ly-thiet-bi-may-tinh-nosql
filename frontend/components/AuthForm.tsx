'use client';

import { ArrowRight, CircleAlert, CircleCheck, LoaderCircle } from 'lucide-react';
import { useRouter } from 'next/navigation';
import { useState, type FormEvent } from 'react';
import { useSession } from '@/components/SessionProvider';
import { authRequest, type User } from '@/lib/api';

import AuthExperience from './AuthExperience';
import PasswordInput from './PasswordInput';
import styles from './AuthExperience.module.css';

export default function AuthForm({ register = false, registered = false }: { register?: boolean; registered?: boolean }) {
  const router = useRouter();
  const session = useSession();
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const username = String(data.get('username')).trim();
    const password = String(data.get('password'));
    setError('');

    if (register && password !== data.get('confirmation')) {
      setError('Mật khẩu xác nhận chưa khớp.');
      return;
    }
    if (new TextEncoder().encode(password).length > 72) {
      setError('Mật khẩu tối đa 72 byte.');
      return;
    }
    setSubmitting(true);
    try {
      if (register) {
        await authRequest<User>('register', {
          username, password,
          full_name: String(data.get('full_name')).trim(),
          email: String(data.get('email')).trim(),
        });
        router.push('/login?registered=1');
      } else {
        const user = await session.login(username, password);
        router.replace(user.role === 'admin' ? '/admin' : '/products');
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Không thể gửi yêu cầu.');
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <AuthExperience register={register}>
      <form onSubmit={submit} className={styles.form} aria-busy={submitting}>
        {registered && (
          <p role="status" className={styles.success}><CircleCheck size={18} aria-hidden="true" /> Đăng ký thành công. Bạn có thể đăng nhập.</p>
        )}
        {register && (
          <div className={styles.identityFields}>
            <label className={styles.field}><span>Họ và tên</span>
              <input className={styles.input} name="full_name" autoComplete="name" maxLength={100} required />
            </label>
            <label className={styles.field}><span>Email</span>
              <input className={styles.input} name="email" type="email" autoComplete="email" maxLength={254} required />
            </label>
          </div>
        )}
        <label className={styles.field}><span>{register ? 'Tên đăng nhập' : 'Tên đăng nhập hoặc email'}</span>
          <input className={styles.input} name="username" autoComplete="username" autoCapitalize="none" spellCheck={false} required
            minLength={register ? 3 : 1} maxLength={register ? 32 : 254}
            pattern={register ? '[a-zA-Z0-9_.\\-]+' : undefined}
            title={register ? 'Dùng chữ cái không dấu, số, dấu gạch dưới, dấu chấm hoặc gạch ngang' : undefined} />
        </label>
        <PasswordInput name="password" label="Mật khẩu" minLength={register ? 8 : 1} maxLength={72}
          autoComplete={register ? 'new-password' : 'current-password'}
          hint={register ? 'Dùng ít nhất 8 ký tự.' : undefined} />
        {register && <PasswordInput name="confirmation" label="Nhập lại mật khẩu" autoComplete="new-password" />}
        {error && <p role="alert" className={styles.failure}><CircleAlert size={18} aria-hidden="true" /> {error}</p>}
        <button disabled={submitting || (!register && session.pending)} className={styles.submit}>
          {submitting ? 'Đang gửi…' : register ? 'Đăng ký' : 'Đăng nhập'}
          {submitting ? <LoaderCircle size={18} className={styles.spinner} aria-hidden="true" /> : <ArrowRight size={18} aria-hidden="true" />}
        </button>
      </form>
    </AuthExperience>
  );
}
