import clsx from 'clsx';
import { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { AlertTriangle, CalendarCheck, ChevronLeft, ChevronRight, Download, ExternalLink, Lock, Plug, Send } from 'lucide-react';
import { Button, Card, PageHeader, PlatformTag, StatusChip } from '../components/ui';
import { PLATFORMS, type Platform } from '../data/mock';
import { useApp } from '../store/AppStore';

// Local calendar dates as YYYY-MM-DD (toISOString would shift to UTC and can land on the wrong day).
const ymd = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
const addDays = (d: Date, n: number) => new Date(d.getFullYear(), d.getMonth(), d.getDate() + n);
const mondayOf = (d: Date) => addDays(d, -((d.getDay() + 6) % 7));

export default function Schedule() {
  const { accounts, accountNames, connect, connectInstagram, disconnectInstagram, instagram, posts, retryPost, publishNow, movePost, content, scheduleApproved, notify } =
    useApp();
  const [publishing, setPublishing] = useState<string | null>(null);
  const [dragId, setDragId] = useState<string | null>(null);
  const [week, setWeek] = useState(() => mondayOf(new Date()));
  const today = ymd(new Date());
  const days = Array.from({ length: 7 }, (_, i) => addDays(week, i));
  const [connecting, setConnecting] = useState<Platform | null>(null);
  const [params, setParams] = useSearchParams();

  // Instagram's login page sends the owner back here with the outcome in the URL.
  useEffect(() => {
    const ok = params.get('instagram');
    const error = params.get('instagram_error');
    if (!ok && !error) return;
    notify(error ?? 'Instagram connected');
    setParams({}, { replace: true });
  }, [params, setParams, notify]);

  const scheduledTitles = new Set(posts.map((p) => p.title));
  const approvedPending = content.filter((c) => c.status === 'Approved' && !scheduledTitles.has(c.topic));
  const failed = posts.filter((p) => p.status === 'Failed');
  const needsReconnect = [...new Set(failed.filter((f) => !accounts[f.platform] || (f.platform === 'Instagram' && instagram.expired)).map((f) => f.platform))];

  // Instagram posts go out for real when the account is live; other platforms are still simulated.
  const sendNow = async (id: string, retry: boolean) => {
    setPublishing(id);
    try {
      const error = await (retry ? retryPost(id) : publishNow(id));
      notify(error ? `Not published: ${error}` : retry && !instagram.live ? 'Retry queued' : 'Posted to Instagram');
    } catch {
      // the store already shows the error in the page banner
    } finally {
      setPublishing(null);
    }
  };

  const exportCsv = () => {
    const rows = content.filter((c) => c.status === 'Approved');
    const csv = ['topic,platform,format,caption', ...rows.map((r) => [r.topic, r.platform, r.format, `"${r.caption.replace(/"/g, '""')}"`].join(','))].join('\n');
    const url = URL.createObjectURL(new Blob([csv], { type: 'text/csv' }));
    const a = document.createElement('a');
    a.href = url;
    a.download = 'approved-posts.csv';
    a.click();
    URL.revokeObjectURL(url);
    notify(`Exported ${rows.length} approved posts (not marked published)`);
  };

  return (
    <>
      <PageHeader title="Schedule and publish" subtitle="Only approved posts can be scheduled. Every attempt and failure is logged with a way to recover." />

      <Card title="Connected accounts" className="mb-5">
        <div className="grid gap-3 p-5 sm:grid-cols-3">
          {PLATFORMS.map((p) => (
            <div key={p} className="flex items-center justify-between rounded-lg border border-slate-200 px-4 py-3">
              <PlatformTag platform={p} full />
              {accounts[p] ? (
                <span className="flex items-center gap-2">
                  {accountNames[p] && <span className="text-xs text-slate-500">@{accountNames[p]}</span>}
                  <StatusChip status="Connected" />
                  {p === 'Instagram' && instagram.live && (
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={async () => {
                        if (!window.confirm('Disconnect Instagram? Scheduled posts will not be published until you connect again.')) return;
                        await disconnectInstagram();
                        notify('Instagram disconnected');
                      }}
                    >
                      Disconnect
                    </Button>
                  )}
                </span>
              ) : (
                <Button
                  size="sm"
                  variant="primary"
                  icon={<Plug className="h-3.5 w-3.5" />}
                  onClick={async () => {
                    setConnecting(p);
                    try {
                      if (p === 'Instagram') return await connectInstagram(); // leaves the page for Instagram's login
                      await connect(p);
                      notify(`${p} connected`);
                    } catch {
                      // the store already shows the error in the page banner
                    } finally {
                      setConnecting(null);
                    }
                  }}
                >
                  {connecting === p ? 'Opening…' : p === 'Instagram' && instagram.expired ? 'Reconnect' : 'Connect'}
                </Button>
              )}
            </div>
          ))}
        </div>
        <p className="flex items-center gap-1.5 border-t border-slate-100 px-5 py-3 text-xs text-slate-500">
          <Lock className="h-3.5 w-3.5" /> Sign-in happens on the platform's own page (OAuth). We never see or store your password.
        </p>
        {instagram.expired && (
          <p className="flex items-center gap-1.5 border-t border-rose-100 bg-rose-50/60 px-5 py-3 text-xs text-rose-700">
            <AlertTriangle className="h-3.5 w-3.5" /> Instagram sign-in expired{instagram.error ? ` (${instagram.error})` : ''}. Reconnect it to keep publishing.
          </p>
        )}
        {instagram.live && (
          <p className="border-t border-slate-100 px-5 py-3 text-xs text-slate-500">
            Scheduled Instagram posts are published for real at their time. Facebook and LinkedIn are still practice only.
          </p>
        )}
      </Card>

      <Card
        title={`Week of ${week.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: week.getFullYear() === new Date().getFullYear() ? undefined : 'numeric' })}`}
        subtitle="Drag a post to another day to reschedule"
        className="mb-5"
        action={
          <div className="flex items-center gap-1">
            <Button size="sm" variant="ghost" aria-label="Previous week" icon={<ChevronLeft className="h-4 w-4" />} onClick={() => setWeek(addDays(week, -7))} />
            <Button size="sm" variant="ghost" onClick={() => setWeek(mondayOf(new Date()))}>This week</Button>
            <Button size="sm" variant="ghost" aria-label="Next week" icon={<ChevronRight className="h-4 w-4" />} onClick={() => setWeek(addDays(week, 7))} />
          </div>
        }
      >
        <div className="grid grid-cols-7 divide-x divide-slate-100">
          {days.map((d) => {
            const on = ymd(d);
            const past = on < today;
            return (
            <div
              key={on}
              onDragOver={(e) => !past && e.preventDefault()}
              onDrop={() => {
                if (dragId && !past) movePost(dragId, on);
                setDragId(null);
              }}
              className={clsx('min-h-[170px] p-2', past ? 'bg-slate-50/70' : dragId && 'bg-brand-50/40')}
            >
              <div className="mb-2 text-center">
                <div className="text-xs font-semibold uppercase text-slate-500">{d.toLocaleDateString('en-US', { weekday: 'short' })}</div>
                <div className={clsx('mx-auto w-7 rounded-full text-sm font-semibold tabular-nums', on === today ? 'bg-brand-600 text-white' : past ? 'text-slate-400' : 'text-slate-800')}>{d.getDate()}</div>
              </div>
              <div className="space-y-2">
                {posts
                  .filter((p) => p.on === on)
                  .map((p) => (
                    <div
                      key={p.id}
                      draggable={p.status === 'Scheduled'}
                      onDragStart={() => setDragId(p.id)}
                      className={clsx(
                        'rounded-lg border p-2 text-xs',
                        p.status === 'Failed' ? 'border-2 border-dashed border-rose-400 bg-rose-50' : p.status === 'Published' ? 'border-emerald-200 bg-emerald-50' : 'cursor-grab border-slate-200 bg-white shadow-sm',
                      )}
                    >
                      <div className="flex items-center justify-between gap-1">
                        <PlatformTag platform={p.platform} />
                        <span className="tabular-nums text-slate-500">{p.time}</span>
                      </div>
                      <div className="mt-1.5 line-clamp-2 font-medium text-slate-800">{p.title}</div>
                      <div className="mt-1.5">
                        <StatusChip status={p.status} />
                      </div>
                    </div>
                  ))}
              </div>
            </div>
            );
          })}
        </div>
      </Card>

      <Card title="Publication log">
        <table className="w-full">
          <thead className="bg-slate-50">
            <tr>
              <th className="th">Post</th>
              <th className="th">Platform</th>
              <th className="th">Time</th>
              <th className="th">Status</th>
              <th className="th text-right">Action</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {[...posts]
              .sort((a, b) => (a.status === 'Failed' ? -1 : b.status === 'Failed' ? 1 : a.on.localeCompare(b.on)))
              .map((p) => (
                <tr key={p.id} className={clsx(p.status === 'Failed' && 'bg-rose-50/40')}>
                  <td className="td">
                    <div className="font-medium text-slate-900">{p.title}</div>
                    {p.error && (
                      <div className="mt-1 flex items-center gap-1 text-xs text-rose-700">
                        <AlertTriangle className="h-3.5 w-3.5" /> Failed: {p.error}
                      </div>
                    )}
                  </td>
                  <td className="td">
                    <PlatformTag platform={p.platform} full />
                  </td>
                  <td className="td tabular-nums">
                    {p.date}, {p.time}
                  </td>
                  <td className="td">
                    <StatusChip status={p.status} />
                  </td>
                  <td className="td text-right">
                    {p.status === 'Published' && p.permalink && (
                      <a href={p.permalink} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-xs font-medium text-brand-700 hover:underline">
                        View on Instagram <ExternalLink className="h-3.5 w-3.5" />
                      </a>
                    )}
                    {p.status === 'Scheduled' && (
                      <span className="inline-flex items-center gap-2">
                        {p.platform === 'Instagram' && instagram.live && (
                          <Button
                            size="sm"
                            icon={<Send className="h-3.5 w-3.5" />}
                            disabled={publishing !== null}
                            onClick={() => {
                              if (window.confirm(`Post "${p.title}" to Instagram now?`)) void sendNow(p.id, false);
                            }}
                          >
                            {publishing === p.id ? 'Posting…' : 'Publish now'}
                          </Button>
                        )}
                        <input type="date" className="input w-auto py-1 text-xs" min={today} value={p.on} aria-label={`Move ${p.title} to another date`}
                          onChange={(e) => e.target.value && e.target.value >= today && movePost(p.id, e.target.value)} />
                      </span>
                    )}
                    {p.status === 'Failed' && (
                      <Button
                        size="sm"
                        variant="primary"
                        disabled={!accounts[p.platform] || publishing !== null}
                        title={!accounts[p.platform] ? `Reconnect ${p.platform} first` : undefined}
                        onClick={() => void sendNow(p.id, true)}
                      >
                        {publishing === p.id ? 'Posting…' : 'Retry'}
                      </Button>
                    )}
                  </td>
                </tr>
              ))}
          </tbody>
        </table>
        {needsReconnect.length > 0 && (
          <p className="flex items-center gap-1.5 border-t border-dashed border-rose-200 bg-rose-50/60 px-5 py-3 text-xs text-rose-700">
            <AlertTriangle className="h-3.5 w-3.5" /> Some posts failed because the account is not connected. Reconnect {needsReconnect.join(' and ')}, then retry.
          </p>
        )}
      </Card>

      <div className="mt-6 flex flex-wrap items-center justify-end gap-3">
        <span className="mr-auto text-xs text-slate-500">Exported rows are not marked published. Use export when an API connection is unavailable.</span>
        <Button icon={<Download className="h-4 w-4" />} onClick={exportCsv}>
          Export approved
        </Button>
        <Button
          variant="primary"
          size="lg"
          icon={<CalendarCheck className="h-4 w-4" />}
          disabled={approvedPending.length === 0}
          onClick={() => {
            void scheduleApproved().then((n) => notify(`${n} approved posts scheduled`));
          }}
        >
          Schedule approved ({approvedPending.length})
        </Button>
      </div>
    </>
  );
}
