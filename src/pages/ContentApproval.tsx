import clsx from 'clsx';
import { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { Check, Copy, Download, ImagePlus, KeyRound, LayoutTemplate, Loader2, Pencil, RefreshCw, ShieldCheck, Sparkles, X } from 'lucide-react';
import { PostPreview, renderCard, tone } from '../components/PostPreview';
import { api } from '../api';
import { CampaignTabs } from '../components/Layout';
import { Button, Card, PageHeader, PlatformTag, Select, SourceTag, StatusChip } from '../components/ui';
import { PLATFORMS, wordsFor, type ContentItem, type Platform } from '../data/mock';
import { useApp } from '../store/AppStore';

type Tab = 'All' | 'Awaiting' | 'Approved' | 'Rejected';

export default function ContentApproval() {
  const { content, setContentStatus, updateCaption, notify, campaign, business, accountNames } = useApp();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const [tab, setTab] = useState<Tab>('All');
  const [platform, setPlatform] = useState('All platforms');
  const [selected, setSelected] = useState<string[]>([]);
  const [activeId, setActiveId] = useState(params.get('item') ?? '');
  const [variant, setVariant] = useState<Platform>('Instagram');
  const [editing, setEditing] = useState(false);
  const [draftCaption, setDraftCaption] = useState('');
  const [regenerating, setRegenerating] = useState(false);

  const isAwaiting = (c: ContentItem) => c.status === 'Awaiting' || c.status === 'Edited' || c.status === 'Draft';
  const counts = {
    All: content.length,
    Awaiting: content.filter(isAwaiting).length,
    Approved: content.filter((c) => c.status === 'Approved').length,
    Rejected: content.filter((c) => c.status === 'Rejected').length,
  };

  const list = useMemo(
    () =>
      content
        .filter((c) => (tab === 'All' ? true : tab === 'Awaiting' ? isAwaiting(c) : c.status === tab))
        .filter((c) => platform === 'All platforms' || c.platform === platform || c.platform === 'All'),
    [content, tab, platform],
  );

  const active = content.find((c) => c.id === activeId) ?? content[0];

  useEffect(() => {
    if (active) setVariant(active.platform === 'All' ? 'Instagram' : active.platform);
    setEditing(false);
  }, [active?.id, active?.platform]);

  const toggleSel = (id: string) => setSelected((s) => (s.includes(id) ? s.filter((x) => x !== id) : [...s, id]));
  if (!active) return <><PageHeader title="Content drafts" subtitle="Your campaign has no drafts yet. Use the Draft posts tab to write document-grounded posts from your accepted strategy." /><CampaignTabs /></>;
  const unsupported = active.grounding.length === 0;

  return (
    <>
      <PageHeader eyebrow={campaign?.name ?? 'Campaign'} title="Review and approve content" subtitle="Approving does not publish. You schedule approved posts next." />
      <CampaignTabs />

      <div className="grid gap-5 lg:grid-cols-[380px_1fr]">
        <Card className="flex flex-col overflow-hidden">
          <div className="flex items-center justify-between gap-2 border-b border-slate-100 px-3 pt-3">
            <div className="flex gap-1" role="tablist">
              {(Object.keys(counts) as Tab[]).map((t) => (
                <button
                  key={t}
                  role="tab"
                  aria-selected={tab === t}
                  onClick={() => setTab(t)}
                  className={clsx('-mb-px border-b-2 px-2 pb-2 text-xs font-medium', tab === t ? 'border-brand-600 text-brand-700' : 'border-transparent text-slate-500 hover:text-slate-800')}
                >
                  {t} <span className="ml-0.5 rounded-full bg-slate-100 px-1.5 text-[10px] tabular-nums text-slate-600">{counts[t]}</span>
                </button>
              ))}
            </div>
          </div>
          <div className="border-b border-slate-100 px-3 py-2">
            <Select value={platform} onChange={setPlatform} options={['All platforms', ...PLATFORMS]} className="w-full py-1.5 text-xs" />
          </div>

          {selected.length > 0 && (
            <div className="flex items-center justify-between bg-brand-600 px-3 py-2 text-sm text-white">
              <span className="font-medium">{selected.length} selected</span>
              <div className="flex gap-2">
                <button className="text-xs text-brand-100 hover:text-white" onClick={() => setSelected([])}>
                  Clear
                </button>
                <button
                  className="rounded-md bg-white px-2.5 py-1 text-xs font-semibold text-brand-700 hover:bg-brand-50"
                  onClick={() => {
                    setContentStatus(selected, 'Approved');
                    notify(`${selected.length} posts approved`);
                    setSelected([]);
                  }}
                >
                  Approve selected
                </button>
              </div>
            </div>
          )}

          <ul className="max-h-[620px] flex-1 divide-y divide-slate-100 overflow-y-auto">
            {list.map((c) => (
              <li
                key={c.id}
                onClick={() => setActiveId(c.id)}
                className={clsx('flex cursor-pointer items-center gap-3 px-3 py-3 transition', c.id === active.id ? 'bg-brand-50/70' : 'hover:bg-slate-50')}
              >
                <input
                  type="checkbox"
                  aria-label={`Select ${c.topic}`}
                  checked={selected.includes(c.id)}
                  onClick={(e) => e.stopPropagation()}
                  onChange={() => toggleSel(c.id)}
                  className="h-4 w-4 rounded border-slate-300 text-brand-600"
                />
                <Thumb item={c} />
                <div className="min-w-0 flex-1">
                  <div className="truncate text-sm font-medium text-slate-900">{c.topic}</div>
                  <div className="mt-1 flex items-center gap-1.5">
                    <PlatformTag platform={c.platform} />
                    <span className="text-[11px] text-slate-400">Wk {c.week} · {c.format}</span>
                  </div>
                </div>
                <StatusChip status={c.status} />
              </li>
            ))}
            {list.length === 0 && <li className="p-6 text-center text-sm text-slate-500">Nothing here. Try another tab.</li>}
          </ul>
        </Card>

        <Card className="overflow-hidden">
          <div className="flex items-center justify-between border-b border-slate-100 px-5 py-3">
            <div>
              <div className="text-sm font-semibold text-slate-900">{active.topic}</div>
              <div className="text-xs text-slate-500">
                Week {active.week} · {active.phase} · {active.format}
              </div>
            </div>
            <div className="flex rounded-lg bg-slate-100 p-1" role="tablist">
              {PLATFORMS.map((p) => (
                <button
                  key={p}
                  role="tab"
                  aria-selected={variant === p}
                  onClick={() => setVariant(p)}
                  className={clsx('rounded-md px-3 py-1 text-xs font-medium', variant === p ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-500')}
                >
                  {p}
                </button>
              ))}
            </div>
          </div>

          <div className={clsx('grid gap-6 p-5 xl:grid-cols-[minmax(0,340px)_1fr]', regenerating && 'opacity-50')}>
            <PostPreview item={active} platform={variant} name={business.name || 'Your business'} location={business.location} username={accountNames.Instagram} />

            <div className="flex flex-col">
              <div className="label">Caption</div>
              {editing ? (
                <textarea className="input" rows={6} value={draftCaption} onChange={(e) => setDraftCaption(e.target.value)} />
              ) : (
                <p className="whitespace-pre-line rounded-lg border border-slate-200 bg-slate-50/60 p-3 text-sm leading-relaxed text-slate-800">{active.caption}</p>
              )}
              <div className="mt-3 text-sm text-slate-600">
                <span className="font-medium text-slate-800">Call to action:</span> {active.cta}
              </div>
              {active.hashtags?.length ? <p className="mt-2 text-sm text-brand-700">{active.hashtags.join(' ')}</p> : null}
              <ImagePanel key={active.id} item={active} name={business.name || 'Your business'} photo={wordsFor(business.industry).photo} promptStyle={business.imagePromptStyle} />

              <div className={clsx('mt-4 rounded-lg border p-3', unsupported ? 'border-dashed border-rose-300 bg-rose-50/60' : 'border-emerald-200 bg-emerald-50/50')}>
                <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-slate-600">
                  <ShieldCheck className={clsx('h-4 w-4', unsupported ? 'text-rose-600' : 'text-emerald-600')} /> Grounding
                </div>
                {unsupported ? (
                  <p className="text-sm text-rose-700">This post cites no source document. Check every claim before approving.</p>
                ) : (
                  <>
                    <div className="flex flex-wrap gap-1.5">
                      <span className="text-xs text-slate-600">Grounded in:</span>
                      {active.grounding.map((g) => (
                        <SourceTag key={g}>{g}</SourceTag>
                      ))}
                    </div>
                    {active.evidence?.map((f, i) => (
                      <blockquote key={i} className="mt-2 border-l-2 border-emerald-300 pl-2 text-xs text-slate-700">“{f.quote}” [{f.citation_id}]</blockquote>
                    ))}
                    <p className="mt-2 flex items-center gap-1 text-xs font-medium text-emerald-700">
                      <Check className="h-3.5 w-3.5" /> {active.aiDraft ? 'Prices, links, numbers and risky claims checked against your documents' : 'Cites a source document'}
                    </p>
                  </>
                )}
              </div>

              <div className="mt-auto pt-5">
                <div className="mb-3 flex items-center gap-2 text-xs text-slate-500">
                  Status: <StatusChip status={active.status} />
                </div>
                {active.status === 'Approved' && (
                  <div className="mb-3 flex flex-wrap items-center gap-2 rounded-lg bg-slate-50 p-3">
                    <span className="mr-auto text-xs text-slate-600">Ready to post by hand:</span>
                    <Button icon={<Copy className="h-4 w-4" />} onClick={async () => {
                      const tags = active.hashtags?.filter((t) => !active.caption.includes(t)).join(' ');
                      const text = tags ? `${active.caption}\n\n${tags}` : active.caption;
                      // Some browsers (and embedded views) deny the Clipboard API; the older copy command still works there.
                      const copied = await navigator.clipboard?.writeText(text).then(() => true, () => false) || (() => {
                        const box = Object.assign(document.createElement('textarea'), { value: text });
                        document.body.append(box);
                        box.select();
                        const ok = document.execCommand('copy');
                        box.remove();
                        return ok;
                      })();
                      notify(copied ? 'Caption copied' : 'Could not copy. Select the caption text and copy it instead.');
                    }}>
                      Copy caption
                    </Button>
                    {active.imageUrl ? (
                      <a href={active.imageUrl} download className="inline-flex items-center justify-center gap-2 rounded-lg border border-slate-300 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 shadow-sm transition hover:bg-slate-50">
                        <Download className="h-4 w-4" /> Download image
                      </a>
                    ) : (
                      <span className="text-xs text-slate-500">Add a photo below to download it.</span>
                    )}
                  </div>
                )}
                <div className="flex flex-wrap justify-end gap-2">
                  <Button
                    variant="danger"
                    icon={<X className="h-4 w-4" />}
                    onClick={() => {
                      setContentStatus([active.id], 'Rejected');
                      notify('Post rejected');
                    }}
                  >
                    Reject
                  </Button>
                  {editing ? (
                    <Button
                      icon={<Check className="h-4 w-4" />}
                      onClick={() => {
                        updateCaption(active.id, draftCaption);
                        setEditing(false);
                        notify('Edits saved');
                      }}
                    >
                      Save edit
                    </Button>
                  ) : (
                    <Button
                      icon={<Pencil className="h-4 w-4" />}
                      onClick={() => {
                        setDraftCaption(active.caption);
                        setEditing(true);
                      }}
                    >
                      Edit
                    </Button>
                  )}
                  <Button
                    icon={regenerating ? <Loader2 className="h-4 w-4 animate-spin" /> : <RefreshCw className="h-4 w-4" />}
                    onClick={() => {
                      setRegenerating(true);
                      navigate(`/campaigns/${campaign?.id ?? ''}/drafts`);
                    }}
                  >
                    Draft new versions
                  </Button>
                  <Button
                    variant="primary"
                    size="lg"
                    icon={<Check className="h-4 w-4" />}
                    disabled={active.status === 'Approved' || unsupported}
                    onClick={() => {
                      setContentStatus([active.id], 'Approved');
                      notify('Approved — ready to schedule');
                    }}
                  >
                    Approve
                  </Button>
                </div>
                <p className="mt-3 text-right text-xs text-slate-500">
                  Approving does not publish; you{' '}
                  <Link to="/schedule" className="font-medium text-brand-700 hover:underline">
                    schedule next
                  </Link>
                  .
                </p>
              </div>
            </div>
          </div>
        </Card>
      </div>
    </>
  );
}

function Thumb({ item }: { item: ContentItem }) {
  const g = tone(item.id);
  return <div className={clsx('h-10 w-10 shrink-0 rounded-lg bg-gradient-to-br', g)} aria-hidden />;
}


function ImageKeyForm({ onSaved }: { onSaved?: () => void }) {
  const { saveImageKey } = useApp();
  const [accountId, setAccountId] = useState('');
  const [token, setToken] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  return (
    <form className="mt-3 rounded-lg border border-brand-200 bg-brand-50/50 p-3" onSubmit={async (e) => {
      e.preventDefault();
      setBusy(true); setError('');
      try { await saveImageKey(accountId.trim(), token.trim()); setToken(''); onSaved?.(); }
      catch (err) { setError(err instanceof Error ? err.message : 'Could not save the key.'); }
      finally { setBusy(false); }
    }}>
      <p className="text-sm font-medium text-slate-800">Connect your Cloudflare account to make AI photos</p>
      <p className="mt-1 text-xs text-slate-600">
        Photos are made on your own Cloudflare account, which has a free daily allowance. In Cloudflare, open <b>Workers AI</b> → <b>Use REST API</b>: copy the Account ID and create an API token with Workers AI permission.
      </p>
      <div className="mt-2 grid gap-2">
        <label className="text-xs font-medium text-slate-700">Account ID
          <input className="input mt-1 font-mono text-xs" value={accountId} onChange={(e) => setAccountId(e.target.value)} placeholder="32 letters and numbers" autoComplete="off" spellCheck={false} required />
        </label>
        <label className="text-xs font-medium text-slate-700">API token
          <input className="input mt-1 font-mono text-xs" type="password" value={token} onChange={(e) => setToken(e.target.value)} placeholder="Paste your API token" autoComplete="off" spellCheck={false} required />
        </label>
      </div>
      <div className="mt-2 flex items-center gap-3">
        <Button type="submit" variant="primary" size="sm" disabled={busy || !accountId.trim() || !token.trim()}>
          {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <KeyRound className="h-4 w-4" />} Save key
        </Button>
        <span className="text-xs text-slate-500">Stored for your business only and never shown again.</span>
      </div>
      {error && <p role="alert" className="mt-2 text-sm text-rose-700">{error}</p>}
    </form>
  );
}

function ImagePanel({ item, name, photo, promptStyle }: { item: ContentItem; name: string; photo: string; promptStyle?: string }) {
  const { refresh, imageKeySet, removeImageKey } = useApp();
  const [changingKey, setChangingKey] = useState(false);
  const [idea, setIdea] = useState(item.imageIdea ?? '');
  const [busy, setBusy] = useState('');
  const [error, setError] = useState('');

  const run = async (label: string, work: () => Promise<unknown>) => {
    setBusy(label); setError('');
    try { await work(); await refresh(); }
    catch (e) { setError(e instanceof Error ? e.message : 'Something went wrong.'); }
    finally { setBusy(''); }
  };
  const upload = (blob: Blob, keepAi = false) => {
    const form = new FormData();
    form.append('image', blob, 'post.jpg');
    if (keepAi) form.append('keep_ai_label', '1');
    return api(`/content/${item.id}/image`, { body: form });
  };

  return (
    <div className="mt-4 rounded-lg border border-slate-200 p-3">
      <label className="label" htmlFor={`idea-${item.id}`}>Post image</label>
      <textarea id={`idea-${item.id}`} className="input text-sm" rows={3} maxLength={300} value={idea} placeholder={`Describe one simple scene, e.g. ${photo}`}
        onChange={(e) => setIdea(e.target.value)} />
      {promptStyle && idea.trim() && (
        <details className="mt-1 text-xs text-slate-600">
          <summary className="cursor-pointer font-medium text-brand-700">Full prompt sent to the image AI</summary>
          {/* Mirrors post_images.prompt_for: the scene, then the server's style text. */}
          <p className="mt-1 rounded-md bg-slate-50 p-2 leading-relaxed">{idea.trim().replace(/\.+$/, '')}, {promptStyle}</p>
        </details>
      )}
      <div className="mt-2 flex flex-wrap gap-2">
        <Button variant="primary" disabled={!!busy || !idea.trim() || !imageKeySet} title={imageKeySet ? undefined : 'Connect your Cloudflare account below first'}
          onClick={() => void run('generate', () => api(`/content/${item.id}/image/generate`, { body: { idea } }))}>
          {busy === 'generate' ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />} {item.imageUrl ? 'New AI photo' : 'Generate photo'}
        </Button>
        <label className={clsx('inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-slate-300 px-3 py-1.5 text-sm font-medium hover:bg-slate-50', busy && 'pointer-events-none opacity-50')}>
          <ImagePlus className="h-4 w-4" /> Upload photo
          <input type="file" accept="image/jpeg,image/png,image/webp" className="sr-only"
            onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ''; if (f) void run('upload', () => upload(f)); }} />
        </label>
        <Button disabled={!!busy} onClick={() => void run('card', async () =>
          upload(await renderCard({ id: item.id, topic: item.topic, cta: item.cta, name, photoUrl: item.imageUrl }), item.imageAi))}>
          {busy === 'card' ? <Loader2 className="h-4 w-4 animate-spin" /> : <LayoutTemplate className="h-4 w-4" />} {item.imageUrl ? 'Add headline to photo' : 'Make branded card'}
        </Button>
      </div>
      {!imageKeySet || changingKey ? (
        <>
          <ImageKeyForm onSaved={() => setChangingKey(false)} />
          {changingKey && <button type="button" className="mt-1 text-xs font-medium text-slate-600 hover:underline" onClick={() => setChangingKey(false)}>Keep the current key</button>}
        </>
      ) : (
        <p className="mt-2 flex flex-wrap items-center gap-2 text-xs text-slate-500">
          <KeyRound className="h-3.5 w-3.5" /> AI photos use your Cloudflare account.
          <button type="button" className="font-medium text-brand-700 hover:underline" onClick={() => setChangingKey(true)}>Change key</button>
          <button type="button" className="font-medium text-rose-700 hover:underline" onClick={() => void run('key', removeImageKey)}>Remove key</button>
        </p>
      )}
      {busy === 'generate' && <p className="mt-2 text-xs text-slate-500" role="status">Making your photo; this takes 5–20 seconds.</p>}
      {error && <p role="alert" className="mt-2 text-sm text-rose-700">{error}</p>}
      {item.imageAi && <p className="mt-2 text-xs text-slate-500">AI-generated. Turn on Instagram's “AI info” label when posting, and use real photos for your actual space, products and members.</p>}
    </div>
  );
}
