import { Link, useNavigate } from 'react-router-dom';
import { ArrowUpRight, ChevronRight, Lightbulb, Plus } from 'lucide-react';
import { Button, Card, PageHeader, PlatformTag, StatusChip, fmt } from '../components/ui';
import { useApp } from '../store/AppStore';

const DAY = 86_400_000;

export default function Dashboard() {
  const { results, campaigns, campaign, goal, business, websiteOutcomes } = useApp();
  const navigate = useNavigate();
  const campaignPath = campaign ? `/campaigns/${campaign.id}` : null;

  // Every number here comes from the owner's own records. Anything from demo data is tagged "Sample",
  // the same way the Analytics page does it.
  const hasResults = results.length > 0;
  const isSample = results.some((r) => r.source === 'Sample');
  const sourceTag = isSample ? 'Sample' : hasResults ? 'Observed' : null;
  const members = results.reduce((s, r) => s + r.members, 0);
  const leads = results.reduce((s, r) => s + r.leads, 0);
  const impressions = results.reduce((s, r) => s + r.impressions, 0);
  const visits = websiteOutcomes?.visits ?? null;
  const websiteSample = websiteOutcomes?.source === 'Sample';

  const target = goal.target || 0;
  const pct = target ? Math.min(100, Math.round((members / target) * 100)) : 0;
  const outcome = goal.outcome || 'Results';
  const deadline = goal.deadline ? new Date(goal.deadline + 'T12:00:00') : null;
  const daysLeft = deadline ? Math.ceil((deadline.getTime() - Date.now()) / DAY) : null;
  const byChannel = [...results].sort((a, b) => b.members - a.members);
  const maxMembers = Math.max(1, ...byChannel.map((c) => c.members));

  const kpis: { label: string; value: string; note: string; tag: string | null }[] = [
    { label: outcome, value: hasResults ? fmt(members) : '–', note: hasResults ? `From ${results.length} channel${results.length === 1 ? '' : 's'}` : 'No results entered yet', tag: sourceTag },
    { label: 'Leads', value: hasResults ? fmt(leads) : '–', note: hasResults ? `${fmt(impressions)} impressions` : 'Enter results to see leads', tag: sourceTag },
    {
      label: 'Visit-to-result rate',
      value: visits ? `${((members / visits) * 100).toFixed(1)}%` : '–',
      note: visits ? `${fmt(members)} of ${fmt(visits)} website visits` : 'Add website visits on the Results page',
      tag: visits ? (isSample || websiteSample ? 'Sample' : websiteOutcomes?.source ?? null) : null,
    },
  ];

  return (
    <>
      <PageHeader title="Dashboard" subtitle={`${business.name || 'Your business'} · outcomes first`} />

      {isSample && (
        <p className="mb-4 flex items-center gap-2 rounded-lg border border-amber-200 bg-amber-50 px-4 py-2 text-sm text-amber-800">
          <StatusChip status="Sample" /> Some numbers below are demo data, not your observed results.
          {campaignPath && <Link to={`${campaignPath}/results`} className="ml-auto font-medium underline">Enter real results</Link>}
        </p>
      )}

      <section className="mb-5 overflow-hidden rounded-2xl bg-gradient-to-br from-brand-700 to-violet-700 p-6 text-white shadow-lg">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="text-xs font-semibold uppercase tracking-wider text-brand-200">Goal</div>
            <h2 className="mt-1 text-xl font-semibold">
              {target ? `${target} ${outcome.toLowerCase()}` : 'No goal set yet'}
              {target > 0 && deadline && ` by ${deadline.toLocaleDateString('en-US', { month: 'short', day: 'numeric' })}`}
            </h2>
          </div>
          <Button className="border-white/30 bg-white/10 text-white hover:bg-white/20" icon={<Plus className="h-4 w-4" />} onClick={() => navigate('/goals/new')}>
            New goal
          </Button>
        </div>
        {target > 0 && (
          <>
            <div className="mt-6 flex items-end gap-3">
              <span className="text-5xl font-bold tabular-nums tracking-tight">{hasResults ? members : 0}</span>
              <span className="pb-1.5 text-2xl font-medium text-brand-200">/ {target}</span>
              <span className="ml-auto pb-1.5 text-sm font-medium">{pct}%</span>
            </div>
            <div className="mt-3 h-3 overflow-hidden rounded-full bg-white/20">
              <div className="h-full rounded-full bg-white" style={{ width: `${pct}%` }} />
            </div>
            <div className="mt-3 flex flex-wrap items-center gap-2 text-sm text-brand-100">
              {sourceTag && <span className="rounded-full bg-white/15 px-2 py-0.5 text-xs font-semibold ring-1 ring-white/30">{sourceTag}</span>}
              {daysLeft === null ? 'No deadline set' : daysLeft >= 0 ? `${daysLeft} day${daysLeft === 1 ? '' : 's'} left` : 'Deadline passed'}
              {` · ${Math.max(0, target - members)} to go`}
            </div>
          </>
        )}
      </section>

      <div className="mb-5 grid gap-4 sm:grid-cols-3">
        {kpis.map((k) => (
          <Card key={k.label} className="p-5">
            <div className="flex items-center justify-between gap-2">
              <span className="text-sm font-medium text-slate-500">{k.label}</span>
              {k.tag && <StatusChip status={k.tag} />}
            </div>
            <div className="mt-2 text-3xl font-semibold tabular-nums tracking-tight text-slate-900">{k.value}</div>
            <div className="mt-1 text-xs text-slate-500">{k.note}</div>
          </Card>
        ))}
      </div>

      <div className="grid gap-5 lg:grid-cols-2">
        <Card
          title="Campaigns"
          action={campaignPath ? <Link to={campaignPath} className="text-xs font-medium text-brand-700 hover:underline">Open current campaign</Link> : undefined}
        >
          {campaigns.length ? (
            <table className="w-full">
              <thead className="bg-slate-50">
                <tr>
                  <th className="th">Campaign</th>
                  <th className="th text-right">{outcome}</th>
                  <th className="th">Status</th>
                  <th className="th w-8" />
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {campaigns.map((c) => (
                  <tr key={c.name} className="cursor-pointer hover:bg-slate-50" onClick={() => navigate(c.to)}>
                    <td className="td font-medium text-slate-900">{c.name}</td>
                    <td className="td text-right tabular-nums">{c.members ?? '–'}</td>
                    <td className="td">
                      <StatusChip status={c.status} />
                    </td>
                    <td className="td">
                      <ChevronRight className="h-4 w-4 text-slate-400" />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <div className="p-5 text-sm text-slate-500">
              No campaigns yet. <Link to="/goals/new" className="font-medium text-brand-700 hover:underline">Set a goal</Link> and accept a strategy to start one.
            </div>
          )}
        </Card>

        <Card title={`${outcome} by channel`} subtitle={isSample ? 'Sample data' : 'Outcomes, not impressions'}>
          {hasResults ? (
            <div className="flex h-[188px] items-end justify-around gap-3 px-4 pb-5 pt-6 sm:gap-6 sm:px-8">
              {byChannel.map((c, i) => (
                <div key={c.channel} className="flex h-full min-w-0 flex-1 flex-col items-center justify-end gap-2">
                  <span className="text-sm font-semibold tabular-nums text-slate-900">{c.members}</span>
                  <div className={i === 0 ? 'w-full rounded-t-lg bg-brand-600' : 'w-full rounded-t-lg bg-brand-200'} style={{ height: `${(c.members / maxMembers) * 100}%` }} />
                  <PlatformTag platform={c.channel} full />
                </div>
              ))}
            </div>
          ) : (
            <div className="p-5 text-sm text-slate-500">
              No results yet.{' '}
              {campaignPath && <Link to={`${campaignPath}/results`} className="font-medium text-brand-700 hover:underline">Enter results</Link>}
            </div>
          )}
        </Card>
      </div>

      {campaignPath && (
        <Card className="mt-5 border-brand-200 bg-gradient-to-r from-brand-50 to-white">
          <div className="flex flex-wrap items-start gap-4 p-5">
            <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-brand-600 text-white">
              <Lightbulb className="h-5 w-5" />
            </span>
            <div className="min-w-0 flex-1">
              <h3 className="text-sm font-semibold text-slate-900">Next step</h3>
              <p className="mt-1 text-[15px] text-slate-700">
                {hasResults
                  ? `Ask the AI for a recommendation based on this campaign's results${isSample ? ' (they are sample data, so treat it as a demo)' : ''}.`
                  : 'Enter results first; the recommendation is based on what each channel actually brought in.'}
              </p>
            </div>
            <Button variant="primary" icon={<ArrowUpRight className="h-4 w-4" />} onClick={() => navigate(hasResults ? `${campaignPath}/recommendation` : `${campaignPath}/results`)}>
              {hasResults ? 'Get recommendation' : 'Enter results'}
            </Button>
          </div>
        </Card>
      )}
    </>
  );
}
