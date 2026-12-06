import clsx from 'clsx';
import { useEffect, useState } from 'react';
import { Bookmark, Heart, MessageCircle, MoreHorizontal, Send, ThumbsUp } from 'lucide-react';
import type { ContentItem, Platform } from '../data/mock';

const gradients = ['from-amber-400 to-rose-500', 'from-sky-400 to-indigo-600', 'from-emerald-400 to-teal-600', 'from-fuchsia-400 to-purple-600', 'from-slate-500 to-slate-800'];

// Stable colour per post id (works for demo ids like "c3" and real hex ids).
export const tone = (id: string) => gradients[[...id].reduce((h, ch) => (h * 31 + ch.charCodeAt(0)) >>> 0, 7) % gradients.length];

// Instagram's feed cuts captions near 125 characters behind "… more", so the hook must land before it.
export const IG_FOLD = 125;

type PreviewItem = Pick<ContentItem, 'id' | 'topic' | 'cta' | 'caption' | 'hashtags' | 'format' | 'imageUrl' | 'imageAi'>;

function Caption({ text }: { text: string }) {
  return <>{text.split(/(#\w+)/g).map((part, i) => (part.startsWith('#') ? <span key={i} className="text-[#00376b]">{part}</span> : part))}</>;
}

export function PostPreview({ item, platform, name, location, username }: {
  item: PreviewItem; platform: Platform; name: string; location: string; username?: string;
}) {
  const [open, setOpen] = useState(false);
  useEffect(() => setOpen(false), [item.id]);
  const g = tone(item.id);
  const tags = platform === 'Instagram' && item.hashtags?.length ? '\n\n' + item.hashtags.join(' ') : '';
  const caption = (platform === 'LinkedIn' ? item.caption.replace(/#\w+/g, '').trim() : item.caption) + tags;
  const handle = username || name.toLowerCase().replace(/[^a-z0-9_.]/g, '').replace(/^\.+|\.+$/g, ''); // IG names can't start/end with '.'
  const initials = name.split(/\s+/).slice(0, 2).map((w) => w[0] ?? '').join('').toUpperCase();
  const folded = platform === 'Instagram' && !open && caption.length > IG_FOLD;
  return (
    <div className="mx-auto w-full max-w-[340px] overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
      <div className="flex items-center gap-2 px-3 py-2.5">
        <span className={clsx('flex h-8 w-8 items-center justify-center rounded-full text-[10px] font-bold text-white',
          platform === 'Instagram' ? 'bg-slate-900 ring-2 ring-pink-500 ring-offset-2' : 'bg-slate-900')}>{initials}</span>
        <div className="flex-1 leading-tight">
          <div className="text-xs font-semibold">{platform === 'Instagram' ? handle : name}</div>
          <div className="text-[10px] text-slate-500">{location || 'Preview'}</div>
        </div>
        {platform === 'Instagram' && <MoreHorizontal className="h-4 w-4 text-slate-700" aria-hidden />}
      </div>
      {platform !== 'Instagram' && <p className="whitespace-pre-line px-3 pb-2 text-xs leading-relaxed text-slate-800">{caption}</p>}
      {item.imageUrl ? (
        <div className={clsx('relative bg-slate-100', platform === 'Instagram' ? 'aspect-[4/5]' : 'aspect-[1.91/1]')}>
          <img src={item.imageUrl} alt={item.topic} className="h-full w-full object-cover" />
          {item.imageAi && <span className="absolute right-2 top-2 rounded bg-black/55 px-1.5 py-0.5 text-[10px] text-white">AI info</span>}
        </div>
      ) : (
        <div className={clsx('relative flex items-end bg-gradient-to-br p-4 text-white', g, platform === 'Instagram' ? 'aspect-[4/5]' : 'aspect-[1.91/1]')}>
          <div>
            <div className="text-lg font-bold leading-tight drop-shadow">{item.topic}</div>
            <div className="mt-1 text-xs opacity-90">{item.cta} →</div>
          </div>
          {item.format === 'Carousel' && <span className="absolute right-3 top-3 rounded-full bg-black/40 px-2 py-0.5 text-[10px]">1/5</span>}
          {item.format === 'Reel' && <span className="absolute right-3 top-3 rounded-full bg-black/40 px-2 py-0.5 text-[10px]">▶ Reel</span>}
        </div>
      )}
      {platform === 'Instagram' ? (
        <div className="px-3 py-2.5">
          <div className="mb-2 flex gap-3 text-slate-800">
            <Heart className="h-5 w-5" />
            <MessageCircle className="h-5 w-5" />
            <Send className="h-5 w-5" />
            <Bookmark className="ml-auto h-5 w-5" />
          </div>
          <p className="whitespace-pre-line text-xs leading-relaxed text-slate-900">
            <span className="font-semibold">{handle}</span>{' '}
            <Caption text={folded ? caption.slice(0, IG_FOLD).trimEnd() : caption} />
            {folded && <>… <button type="button" className="text-slate-500" onClick={() => setOpen(true)}>more</button></>}
          </p>
          <p className="mt-1 text-[10px] uppercase tracking-wide text-slate-400">Just now · preview</p>
        </div>
      ) : (
        <div className="flex items-center justify-around border-t border-slate-100 px-3 py-2 text-xs text-slate-500">
          <span className="flex items-center gap-1"><ThumbsUp className="h-3.5 w-3.5" /> Like</span>
          <span className="flex items-center gap-1"><MessageCircle className="h-3.5 w-3.5" /> Comment</span>
          <span className="flex items-center gap-1"><Send className="h-3.5 w-3.5" /> Share</span>
        </div>
      )}
    </div>
  );
}

const CARD_COLORS = [['#fbbf24', '#f43f5e'], ['#38bdf8', '#4f46e5'], ['#34d399', '#0d9488'], ['#e879f9', '#9333ea'], ['#64748b', '#1e293b']];

function wrap(ctx: CanvasRenderingContext2D, text: string, width: number) {
  const lines: string[] = [];
  for (const word of text.split(/\s+/)) {
    const last = lines[lines.length - 1];
    if (last && ctx.measureText(`${last} ${word}`).width <= width) lines[lines.length - 1] = `${last} ${word}`;
    else lines.push(word);
  }
  return lines;
}

/** Draw a 1080x1350 branded card: the post photo (or a brand gradient), headline, call to action and business name. */
export async function renderCard({ id, topic, cta, name, photoUrl }: { id: string; topic: string; cta: string; name: string; photoUrl?: string }): Promise<Blob> {
  const W = 1080, H = 1350, pad = 84;
  const canvas = document.createElement('canvas');
  canvas.width = W; canvas.height = H;
  const ctx = canvas.getContext('2d')!;
  if (photoUrl) {
    const img = new Image();
    img.src = photoUrl;
    await img.decode();
    const scale = Math.max(W / img.width, H / img.height);
    ctx.drawImage(img, (W - img.width * scale) / 2, (H - img.height * scale) / 2, img.width * scale, img.height * scale);
  } else {
    const [a, b] = CARD_COLORS[gradients.indexOf(tone(id))];
    const bg = ctx.createLinearGradient(0, 0, W, H);
    bg.addColorStop(0, a); bg.addColorStop(1, b);
    ctx.fillStyle = bg; ctx.fillRect(0, 0, W, H);
  }
  const shade = ctx.createLinearGradient(0, H * 0.4, 0, H);
  shade.addColorStop(0, 'rgba(0,0,0,0)'); shade.addColorStop(1, 'rgba(0,0,0,0.75)');
  ctx.fillStyle = shade; ctx.fillRect(0, 0, W, H);

  ctx.fillStyle = '#fff';
  ctx.font = '600 34px Inter, system-ui, sans-serif';
  const tag = name.toUpperCase();
  const tagW = ctx.measureText(tag).width + 48;
  ctx.fillStyle = 'rgba(0,0,0,0.35)';
  ctx.beginPath(); ctx.roundRect(pad, pad, tagW, 64, 32); ctx.fill();
  ctx.fillStyle = '#fff'; ctx.fillText(tag, pad + 24, pad + 44);

  ctx.font = '800 92px Inter, system-ui, sans-serif';
  const lines = wrap(ctx, topic, W - pad * 2).slice(0, 4);
  let y = H - pad - 70 - (lines.length - 1) * 104;
  for (const line of lines) { ctx.fillText(line, pad, y); y += 104; }
  ctx.font = '500 40px Inter, system-ui, sans-serif';
  ctx.fillStyle = 'rgba(255,255,255,0.9)';
  ctx.fillText(`${cta} →`, pad, H - pad);
  return new Promise((ok, fail) => canvas.toBlob((b) => (b ? ok(b) : fail(new Error('Could not draw the card.'))), 'image/jpeg', 0.9));
}
