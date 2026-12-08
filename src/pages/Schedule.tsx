import clsx from 'clsx';
import { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { AlertTriangle, CalendarCheck, ChevronLeft, ChevronRight, Download, Lock, Plug } from 'lucide-react';
import { Button, Card, PageHeader, PlatformTag, StatusChip } from '../components/ui';
import { PLATFORMS, type Platform } from '../data/mock';
import { useApp } from '../store/AppStore';

// Local calendar dates as YYYY-MM-DD (toISOString would shift to UTC and can land on the wrong day).
const ymd = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
const addDays = (d: Date, n: number) => new Date(d.getFullYear(), d.getMonth(), d.getDate() + n);
const mondayOf = (d: Date) => addDays(d, -((d.getDay() + 6) % 7));

export default function Schedule() {
  const { accounts, accountNames, connect, connectInstagram, posts, retryPost, movePost, content, scheduleApproved, notify } = useApp();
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
                  {connecting === p ? 'Opening…' : 'Connect'}
                </Button>
              )}
            </div>
          ))}
        </div>
        <p className="flex items-center gap-1.5 border-t border-slate-100 px-5 py-3 text-xs text-slate-500">
          <Lock className="h-3.5 w-3.5" /> Sign-in happens on the platform's own page (OAuth). We never see or store your password.
        </p>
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
                    {p.status === 'Published' && (
                      <Button size="sm" variant="ghost">
                        View
                      </Button>
                    )}
                    {p.status === 'Scheduled' && (
                      <input type="date" className="input w-auto py-1 text-xs" min={today} value={p.on} aria-label={`Move ${p.title} to another date`}
                        onChange={(e) => e.target.value && e.target.value >= today && movePost(p.id, e.target.value)} />
                    )}
                    {p.status === 'Failed' && (
                      <Button
                        size="sm"
                        variant="primary"
                        disabled={!accounts[p.platform]}
                        title={!accounts[p.platform] ? `Reconnect ${p.platform} first` : undefined}
                        onClick={() => {
                          retryPost(p.id);
                          notify('Retry queued');
                        }}
                      >
                        Retry
                      </Button>
                    )}
                  </td>
                </tr>
              ))}
          </tbody>
        </table>
        {posts.length === 0 && (
          <p className="px-5 py-6 text-center text-sm text-slate-500">
            Nothing scheduled yet. Approve posts on the Content page, then press <b>Schedule approved</b> below.
          </p>
        )}
        {failed.some((f) => !accounts[f.platform]) && (
          <p className="flex items-center gap-1.5 border-t border-dashed border-rose-200 bg-rose-50/60 px-5 py-3 text-xs text-rose-700">
            <AlertTriangle className="h-3.5 w-3.5" /> Some posts failed because the account isn't connected. Reconnect{' '}
            {[...new Set(failed.filter((f) => !accounts[f.platform]).map((f) => f.platform))].join(' and ')}, then retry.
          </p>
        )}
      </Card>

      <div className="mt-6 flex flex-wrap items-center justify-end gap-3">
        <span className="mr-auto text-xs text-slate-500">Exported rows are not marked published. Use export when an API connection is unavailable.</span>
        <Button icon={<Download className="h-4 w-4" />} onClick={exportCsv} disabled={!content.some((c) => c.status === 'Approved')}
          title={content.some((c) => c.status === 'Approved') ? undefined : 'Approve posts first'}>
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
