'use client';

import { Flashlight } from 'lucide-react';
import { useCallback, useEffect, useId, useRef, useState, type CSSProperties, type PointerEvent } from 'react';
import styles from './AuthExperience.module.css';

const BEAM_RADIUS = 25;
const segmenter = typeof Intl.Segmenter === 'function' ? new Intl.Segmenter(undefined, { granularity: 'grapheme' }) : null;

type Preview = {
  x: number | null;
  offset: number;
  characters: string[];
};

export default function PasswordInput({ name, label, minLength, maxLength, autoComplete, hint }: {
  name: string;
  label: string;
  minLength?: number;
  maxLength?: number;
  autoComplete: 'new-password' | 'current-password';
  hint?: string;
}) {
  const id = useId();
  const fieldRef = useRef<HTMLDivElement>(null);
  const trackRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const cellRef = useRef<HTMLSpanElement>(null);
  const pointerId = useRef<number | null>(null);
  const heldKey = useRef<string | null>(null);
  const [preview, setPreview] = useState<Preview | null>(null);
  const revealing = preview !== null;

  const closeBeam = useCallback(() => {
    pointerId.current = null;
    heldKey.current = null;
    setPreview(null);
  }, []);

  useEffect(() => {
    if (!revealing) return;
    window.addEventListener('blur', closeBeam);
    document.addEventListener('visibilitychange', closeBeam);
    return () => {
      window.removeEventListener('blur', closeBeam);
      document.removeEventListener('visibilitychange', closeBeam);
    };
  }, [revealing, closeBeam]);

  function showBeam(x: number | null) {
    const input = inputRef.current;
    const field = fieldRef.current;
    const track = trackRef.current;
    const cell = cellRef.current;
    if (!input || !field || !track || !cell) return;

    const origin = track.getBoundingClientRect().left - field.getBoundingClientRect().left;
    const width = cell.getBoundingClientRect().width;
    const value = input.value;
    const characters = segmenter ? Array.from(segmenter.segment(value), item => item.segment) : Array.from(value);
    const offset = input.scrollLeft;

    setPreview({
      x,
      offset,
      characters: characters.map((character, index) => {
        const center = origin + (index + .5) * width - offset;
        return x === null || Math.abs(x - center) < BEAM_RADIUS ? character : '•';
      }),
    });
  }

  function moveBeam(event: PointerEvent<HTMLButtonElement>) {
    if (pointerId.current !== event.pointerId || !fieldRef.current) return;
    const bounds = fieldRef.current.getBoundingClientRect();
    if (event.clientY < bounds.top - 20 || event.clientY > bounds.bottom + 20
      || event.clientX < bounds.left - 12 || event.clientX > bounds.right + 12) {
      setPreview(null);
      return;
    }
    showBeam(Math.max(0, Math.min(bounds.width, event.clientX - bounds.left)));
  }

  const beamStyle = preview?.x == null ? undefined : {
    '--beam-x': `${preview.x}px`,
    '--beam-radius': `${BEAM_RADIUS}px`,
  } as CSSProperties;

  return (
    <div className={styles.field}>
      <label htmlFor={id}>{label}</label>
      <div ref={fieldRef} className={styles.password} data-revealing={revealing}
        data-dragging={preview?.x != null} style={beamStyle}>
        <input ref={inputRef} id={id} className={styles.input} name={name} type="password"
          autoComplete={autoComplete} minLength={minLength} maxLength={maxLength} required
          aria-describedby={hint ? id + '-hint' : undefined} onInput={revealing ? closeBeam : undefined} />
        <div className={styles.beamGlow} aria-hidden="true" />
        <div ref={trackRef} className={styles.passwordTrack} aria-hidden="true">
          <span ref={cellRef} className={styles.passwordMeasure}>0</span>
          {preview && (
            <div className={styles.passwordCharacters} style={{ transform: `translateX(-${preview.offset}px)` }}>
              {preview.characters.map((character, index) => <span key={index}>{character}</span>)}
            </div>
          )}
        </div>
        <button type="button" className={styles.flashlight} aria-label={'Đèn pin cho ô ' + label.toLowerCase()}
          aria-controls={id} aria-describedby={id + '-flashlight-help'} title="Giữ và kéo đèn pin để soi mật khẩu"
          onPointerDown={event => {
            if (event.button !== 0 || pointerId.current !== null || heldKey.current !== null) return;
            event.preventDefault();
            event.currentTarget.setPointerCapture(event.pointerId);
            pointerId.current = event.pointerId;
            moveBeam(event);
          }}
          onPointerMove={moveBeam}
          onPointerUp={event => { if (pointerId.current === event.pointerId) closeBeam(); }}
          onPointerCancel={event => { if (pointerId.current === event.pointerId) closeBeam(); }}
          onLostPointerCapture={event => { if (pointerId.current === event.pointerId) closeBeam(); }}
          onKeyDown={event => {
            if (event.key === 'Escape') closeBeam();
            if (event.key !== ' ' && event.key !== 'Enter') return;
            event.preventDefault();
            if (event.repeat || pointerId.current !== null || heldKey.current !== null) return;
            heldKey.current = event.key;
            showBeam(null);
          }}
          onKeyUp={event => {
            if (heldKey.current !== event.key) return;
            event.preventDefault();
            closeBeam();
          }}
          onBlur={closeBeam}>
          <Flashlight size={19} aria-hidden="true" strokeWidth={1.75} />
        </button>
      </div>
      <span id={id + '-flashlight-help'} className="sr-only">
        Giữ và kéo đèn pin để xem từng phần. Dùng bàn phím, giữ phím cách hoặc Enter để xem, thả phím để che lại.
      </span>
      {hint && <p id={id + '-hint'} className={styles.hint}>{hint}</p>}
    </div>
  );
}
