'use client';

import Link from 'next/link';
import { useEffect, useState } from 'react';
import { useSession } from '@/components/SessionProvider';
import { getSavedBuilds, type SavedBuild } from '@/lib/api';
import { buildSharePath } from '@/lib/build-share';

function SavedBuildCard({ build }: { build: SavedBuild }) {
  const [copy, setCopy] = useState<'idle' | 'copying' | 'copied' | 'error'>('idle');
  const sharePath = buildSharePath(build.build_code);
  const components = Object.values(build.components);
  const savedTotal = components.reduce((total, component) => total + component.price, 0);

  async function copyLink() {
    setCopy('copying');
    try {
      await navigator.clipboard.writeText(window.location.origin + sharePath);
      setCopy('copied');
    } catch {
      setCopy('error');
    }
  }

  return (
    <article className="space-y-3 rounded-xl border border-slate-800 bg-slate-900 p-5">
      <h2 className="break-words text-lg font-semibold">{build.title}</h2>
      <p className="text-sm text-slate-400">{components.length} linh kiện</p>
      <p className="text-sm">Tổng giá lúc lưu <strong>{savedTotal.toLocaleString('vi-VN')} ₫</strong></p>
      <div className="flex flex-wrap gap-3">
        <Link href={sharePath} className="rounded-lg bg-sky-600 px-4 py-2 text-sm text-white hover:bg-sky-500">
          Mở trong Build PC
        </Link>
        <button
          type="button"
          onClick={copyLink}
          disabled={copy === 'copying'}
          className="rounded-lg border border-sky-700 px-4 py-2 text-sm text-sky-300 hover:bg-sky-950 disabled:opacity-50"
        >
          Sao chép liên kết
        </button>
      </div>
      {copy === 'copied' && <p role="status" className="text-sm text-emerald-300">Đã sao chép liên kết.</p>}
      {copy === 'error' && <p role="alert" className="text-sm text-rose-300">Không thể sao chép liên kết. Vui lòng thử lại.</p>}
    </article>
  );
}

function SavedBuildList() {
  const [builds, setBuilds] = useState<SavedBuild[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const request = new AbortController();
    getSavedBuilds(request.signal)
      .then(items => { if (!request.signal.aborted) setBuilds(items); })
      .catch(() => { if (!request.signal.aborted) setFailed(true); });
    return () => request.abort();
  }, [attempt]);

  function retry() {
    setFailed(false);
    setAttempt(current => current + 1);
  }

  return (
    <div className="mx-auto max-w-5xl space-y-6 px-4 py-8">
      <h1 className="text-3xl font-bold">Cấu hình của tôi</h1>
      {failed ? (
        <div className="rounded-lg border border-rose-900 p-4 text-sm text-rose-300">
          <p role="alert">Không thể tải cấu hình đã lưu.</p>
          <button type="button" onClick={retry} className="mt-2 underline">Tải lại</button>
        </div>
      ) : builds === null ? (
        <p role="status" className="text-sm text-slate-400">Đang tải cấu hình đã lưu…</p>
      ) : builds.length === 0 ? (
        <p className="text-sm text-slate-400">Bạn chưa lưu cấu hình nào.</p>
      ) : (
        <ul className="grid gap-4 sm:grid-cols-2">
          {builds.map(build => (
            <li key={build.build_code}><SavedBuildCard build={build} /></li>
          ))}
        </ul>
      )}
    </div>
  );
}

export default function AccountBuildsPage() {
  const { user } = useSession();
  return user && <SavedBuildList key={user.id} />;
}
