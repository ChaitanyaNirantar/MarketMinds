import { useEffect, useState } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import { api } from '../api';
import { CampaignTabs } from '../components/Layout';
import { Button, Card, PageHeader, PlatformTag } from '../components/ui';
import type { AIJob, DraftPost } from '../rag';
import { useApp, type Workspace } from '../store/AppStore';

interface Choice { selected: boolean; caption: string; cta: string }

function DraftCard({ post, index, job, choice, onChange, disabled }: {
  post: DraftPost; index: number; job: AIJob; choice: Choice; onChange: (c: Choice) => void; disabled: boolean;
}) {
  return (
    <Card className="mb-5 p-5">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
        <label className="flex items-center gap-3">
          <input type="checkbox" className="h-5 w-5" checked={choice.selected} disabled={disabled}
            onChange={(e) => onChange({ ...choice, selected: e.target.checked })} aria-label={`Select draft ${index + 1}`} />
          <span className="text-lg font-semibold">Draft {index + 1}: {post.topic}</span>
        </label>
        <PlatformTag platform={post.platform} full />
      </div>

      <label className="label" htmlFor={`caption-${index}`}>Caption (edit before adding; your edits are checked again)</label>
      <textarea id={`caption-${index}`} className="input" rows={6} value={choice.caption} disabled={disabled}
        onChange={(e) => onChange({ ...choice, caption: e.target.value })} />
      <p className="mt-1 text-right text-xs text-slate-500">{choice.caption.length} characters</p>

      <label className="label mt-3" htmlFor={`cta-${index}`}>Call to action</label>
      <input id={`cta-${index}`} className="input" maxLength={120} value={choice.cta} disabled={disabled}
        onChange={(e) => onChange({ ...choice, cta: e.target.value })} />

      {post.hashtags.length > 0 && <p className="mt-3 text-sm text-brand-700">{post.hashtags.join(' ')}</p>}
      <p className="mt-3 text-sm"><b>Image idea:</b> {post.image_idea}</p>

      <h3 className="mt-4 font-semibold">Grounded in your documents — verify before adding</h3>
      {post.supporting_facts.map((fact, i) => {
        const source = job.evidence.find((s) => s.citation_id === fact.citation_id);
        return (
          <div key={i} className="my-3 rounded-lg bg-slate-50 p-3 text-sm">
            <p>{fact.claim}</p>
            <blockquote className="my-2 border-l-2 border-brand-300 pl-3">“{fact.quote}”</blockquote>
            {source && <details><summary className="cursor-pointer text-brand-700">{source.source} · {source.location} [{source.citation_id}]</summary>
              <p className="mt-2 whitespace-pre-wrap">{source.text}</p></details>}
          </div>
        );
      })}
    </Card>
  );
}

export default function PostDrafts() {
  const { campaignId } = useParams();
  const [params, setParams] = useSearchParams();
  const generationId = params.get('generation');
  const { refresh, notify } = useApp();
  const navigate = useNavigate();
  const [job, setJob] = useState<AIJob | null>(null);
  const [choices, setChoices] = useState<Choice[]>([]);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let alive = true;
    let timer: ReturnType<typeof setTimeout>;
    setJob(null); setError('');
    const poll = async () => {
      try {
        let id = generationId;
        if (!id) {
          const jobs = await api<AIJob[]>(`/ai/generations?campaign_id=${encodeURIComponent(campaignId ?? '')}&kind=content`);
          id = jobs[0]?.id ?? null;
        }
        if (!id) return;
        const next = await api<AIJob>(`/ai/generations/${id}`);
        if (!alive) return;
        if (next.kind !== 'content' || next.campaign_id !== campaignId) { setError('These drafts belong to a different campaign.'); return; }
        setJob(next);
        setChoices((next.output.posts ?? []).map((p) => ({ selected: true, caption: p.caption, cta: p.call_to_action })));
        if (next.status === 'queued' || next.status === 'running') timer = setTimeout(() => void poll(), 2000);
      } catch (e) { if (alive) setError(e instanceof Error ? e.message : 'Could not read the drafts.'); }
    };
    void poll();
    return () => { alive = false; clearTimeout(timer); };
  }, [generationId, campaignId]);

  const generate = async () => {
    setBusy(true); setError('');
    try {
      const next = await api<AIJob>('/ai/generations', { body: { kind: 'content', campaign_id: campaignId } });
      setParams({ generation: next.id });
    } catch (e) { setError(e instanceof Error ? e.message : 'Could not queue drafting.'); }
    finally { setBusy(false); }
  };

  const add = async () => {
    if (!job) return;
    const posts = job.output.posts ?? [];
    const body = choices.map((c, index) => ({ c, index })).filter(({ c }) => c.selected).map(({ c, index }) => ({
      index,
      ...(c.caption !== posts[index].caption ? { caption: c.caption } : {}),
      ...(c.cta !== posts[index].call_to_action ? { call_to_action: c.cta } : {}),
    }));
    setBusy(true); setError('');
    try {
      const result = await api<{ added: number; workspace: Workspace }>(`/ai/generations/${job.id}/accept-posts`, { body: { posts: body } });
      await refresh();
      notify(`${result.added} draft${result.added === 1 ? '' : 's'} added to the content queue for approval`);
      navigate(`/campaigns/${campaignId}/content`);
    } catch (e) { setError(e instanceof Error ? e.message : 'Could not add drafts.'); }
    finally { setBusy(false); }
  };

  const pending = job?.status === 'queued' || job?.status === 'running';
  const posts = job?.output.posts ?? [];
  const locked = busy || Boolean(job?.accepted || job?.stale);
  const selectedCount = choices.filter((c) => c.selected).length;

  return (
    <>
      <PageHeader title="Draft posts with AI" subtitle="Drafts follow your accepted strategy and cite your own documents. Nothing is added or published until you choose." />
      <CampaignTabs />
      <div className="mb-5 flex flex-wrap items-center gap-4">
        <Button variant="primary" disabled={busy || pending} onClick={() => void generate()}>{job ? 'Draft again' : 'Draft posts'}</Button>
        <Link className="text-sm text-brand-700" to="/knowledge">Manage documents</Link>
        <Link className="text-sm text-brand-700" to={`/campaigns/${campaignId}`}>View strategy</Link>
      </div>
      {error && <p role="alert" className="mb-4 rounded-lg bg-rose-50 p-4 text-rose-800">{error}</p>}
      {!job && !error && <p className="text-slate-600">No drafts yet. Press <b>Draft posts</b> to write one post per channel in your goal, based on the accepted strategy.</p>}
      {pending && <p role="status" className="mb-4 rounded-lg bg-brand-50 p-5">{job?.stage}. You can leave this page and return. If queued, make sure the AI worker is running.</p>}
      {job?.error && <p role="alert" className="mb-4 rounded-lg bg-rose-50 p-5">{job.error}</p>}
      {job?.stale && <p role="alert" className="mb-4 rounded-lg bg-amber-50 p-5">Your documents, goal or strategy changed. Draft again before adding posts.</p>}
      {job?.accepted && <p className="mb-4 rounded-lg bg-emerald-50 p-5">These drafts were added. <Link className="underline" to={`/campaigns/${campaignId}/content`}>Review them in Content</Link></p>}
      {job?.output.conflicts?.length ? <Card title="Conflicting information" className="mb-5 p-5"><ul className="list-disc pl-5">{job.output.conflicts.map((m) => <li key={m}>{m}</li>)}</ul></Card> : null}
      {job?.output.missing_information?.length ? <Card title="Information needed before drafting" className="mb-5 p-5"><ul className="list-disc pl-5">{job.output.missing_information.map((m) => <li key={m}>{m}</li>)}</ul></Card> : null}
      {job && posts.map((post, i) => choices[i] && (
        <DraftCard key={`${job.id}-${i}`} post={post} index={i} job={job} choice={choices[i]} disabled={locked}
          onChange={(c) => setChoices((all) => all.map((x, j) => (j === i ? c : x)))} />
      ))}
      {job?.status === 'succeeded' && posts.length > 0 && !job.accepted && (
        <div className="sticky bottom-4 flex items-center justify-between gap-4 rounded-xl border border-slate-200 bg-white p-4 shadow-lg">
          <p className="text-sm text-slate-600">Prices, links, numbers and risky claims are checked again when you add. Adding does not publish.</p>
          <Button variant="primary" disabled={locked || selectedCount === 0} onClick={() => void add()}>Add {selectedCount} to content queue</Button>
        </div>
      )}
      {job?.status === 'succeeded' && <p className="mt-4 text-xs text-slate-500">{job.model} · {((job.latency_ms ?? 0) / 1000).toFixed(1)} seconds. Citation and claim checks do not guarantee accuracy; review every draft.</p>}
    </>
  );
}
