'use client';
// App shell: a grouped, collapsible sidebar (sticky on desktop, a drawer on mobile, icon-only rail mode),
// breadcrumbs, page title and description, a notification bell, and one white card for the page content.
import Link from 'next/link';
import { usePathname, useRouter } from 'next/navigation';
import { useCallback, useEffect, useState, type ReactNode } from 'react';
import { Icon, Logo, type IconName } from './Icons';
import { Banner, Button, Menu, MenuItem, Toasts, cx } from './ui';
import { api } from '@/lib/api';
import { useApp } from '@/lib/state';

type Badge = 'actionable' | 'unread';
interface Item { href: string; label: string; icon: IconName; badge?: Badge; also?: string[] }
interface Group { id: string; label: string; items: Item[] }

const NAV: Group[] = [
  { id: 'overview', label: 'Overview', items: [{ href: '/', label: 'Dashboard', icon: 'dashboard' }] },
  { id: 'backtesting', label: 'Backtesting', items: [
    { href: '/new/', label: 'New Backtest', icon: 'new' },
    { href: '/library/', label: 'Strategy Library', icon: 'library' },
    { href: '/builder/', label: 'Strategy Builder', icon: 'builder' },
    { href: '/results/', label: 'Backtest Results', icon: 'results', also: ['/batch'] },
    { href: '/saved/', label: 'Saved Research', icon: 'saved' },
    { href: '/compare/', label: 'Strategy Comparison', icon: 'compare' },
  ] },
  { id: 'research', label: 'Market Research', items: [{ href: '/universe/', label: 'Top 100 Scan', icon: 'scan' }] },
  { id: 'monitoring', label: 'Strategy Monitoring', items: [
    { href: '/monitor/', label: 'Currently Using', icon: 'pulse', badge: 'actionable', also: ['/monitor/view', '/monitor/new'] },
    { href: '/monitor/watchlist/', label: 'Strategy Watchlist', icon: 'eye' },
    { href: '/monitor/signals/', label: 'Signal History', icon: 'list' },
    { href: '/notifications/', label: 'Notifications', icon: 'bell', badge: 'unread' },
    { href: '/monitor/archive/', label: 'Archive & Journal', icon: 'archive' },
  ] },
  { id: 'settings', label: 'Settings', items: [
    { href: '/settings/', label: 'Preferences & Data', icon: 'settings' },
    { href: '/help/', label: 'Help', icon: 'help' },
    { href: '/account/', label: 'Account', icon: 'account' },
  ] },
];

/** Title, one-line description and (for sub-pages) the parent page, per route. */
const PAGES: Record<string, { title: string; desc: string; parent?: [string, string] }> = {
  '/': { title: 'Dashboard', desc: 'Recent research, the strategies you are following, and where to start.' },
  '/new': { title: 'New backtest', desc: 'Choose an asset, a strategy, capital and costs, and a period, then run a historical simulation.' },
  '/library': { title: 'Strategy library', desc: 'Ready-made strategies to backtest, edit, or start using.' },
  '/builder': { title: 'Strategy builder', desc: 'Build your own rules from indicators and conditions, without code.' },
  '/results': { title: 'Backtest results', desc: 'Every number, trade and chart of one backtest.' },
  '/batch': { title: 'Batch results', desc: 'Many strategies on one asset, side by side.', parent: ['Backtest Results', '/results/'] },
  '/saved': { title: 'Saved research', desc: 'Every backtest you have run.' },
  '/compare': { title: 'Strategy comparison', desc: 'Saved backtests side by side, unranked.' },
  '/universe': { title: 'Top 100 scan', desc: 'Which strategies have a buy signal today for each Top 100 company, backtested.' },
  '/monitor': { title: 'Currently using', desc: 'Strategies you follow in the market, checked against their own rules on the latest prices.' },
  '/monitor/new': { title: 'Start using a strategy', desc: 'Record a position, a paper trade or a strategy to watch, with the exact rules frozen.', parent: ['Currently Using', '/monitor/'] },
  '/monitor/view': { title: 'Strategy monitor', desc: 'Position, indicators, rules, signals and exit levels for one strategy.', parent: ['Currently Using', '/monitor/'] },
  '/monitor/watchlist': { title: 'Strategy watchlist', desc: 'Strategies you watch without a position, waiting for an entry signal.' },
  '/monitor/signals': { title: 'Signal history', desc: 'Every signal your monitored strategies produced, bar by bar.' },
  '/monitor/archive': { title: 'Archive and trade journal', desc: 'Closed positions: what you did against what the strategy said.' },
  '/notifications': { title: 'Notifications', desc: 'Exit, stop, target, entry and data alerts from your monitored strategies.' },
  '/settings': { title: 'Preferences and data sources', desc: 'Monitoring refresh, warning bands, and where prices come from.' },
  '/help': { title: 'Help', desc: 'How the app works and what each number means.' },
  '/account': { title: 'Account', desc: '' },
};

const isActive = (path: string, it: Item) => {
  const base = it.href.replace(/\/$/, '') || '/';
  return base === '/' ? path === '/' : path === base || (it.also ?? []).some(a => path === a || path.startsWith(a + '/'));
};

function NavItem({ it, active, rail, count, onClick }: { it: Item; active: boolean; rail: boolean; count: number; onClick: () => void }) {
  return (
    <Link href={it.href} onClick={onClick} aria-current={active ? 'page' : undefined} aria-label={rail ? `${it.label}${count ? ` (${count})` : ''}` : undefined} title={rail ? it.label : undefined}
      className={cx('relative flex items-center h-[36px] rounded-pill text-[14px] transition-colors duration-[120ms] mb-[2px] max-lg:min-h-[40px]',
        rail ? 'w-[40px] ml-2 justify-center' : 'mx-3 pl-[12px] pr-2', active ? 'bg-nav-active text-navy font-semibold' : 'text-body hover:bg-canvas')}>
      <Icon name={it.icon} stroke={active ? 'var(--navy)' : 'var(--icon)'} className={rail ? '' : 'mr-[9px] shrink-0'} />
      {!rail && <span className="truncate flex-1">{it.label}</span>}
      {count > 0 && <span className={cx('num text-[11px] leading-[16px] min-w-[16px] h-[16px] px-1 rounded-full text-center text-white', it.badge === 'actionable' ? 'bg-[var(--loss)]' : 'bg-[var(--primary)]', rail && 'absolute -top-1 -right-1')}
        aria-label={`${count} ${it.badge === 'actionable' ? 'actionable signals' : 'unread'}`}>{count > 99 ? '99+' : count}</span>}
    </Link>
  );
}

export function Shell({ children }: { children: ReactNode }) {
  const path = (usePathname() || '/').replace(/\/$/, '') || '/';
  const router = useRouter();
  const { ready, bootError } = useApp();
  const [rail, setRail] = useState(false);
  const [drawer, setDrawer] = useState(false);
  const [open, setOpen] = useState<Record<string, boolean>>({});
  const [counts, setCounts] = useState<{ actionable: number; unread: number }>({ actionable: 0, unread: 0 });
  useEffect(() => { try { setRail(localStorage.getItem('rail') === '1'); setOpen(JSON.parse(localStorage.getItem('nav.groups') || '{}')); } catch {} }, []);
  const toggleRail = () => setRail(r => { try { localStorage.setItem('rail', r ? '0' : '1'); } catch {} return !r; });
  const toggleGroup = (id: string, now: boolean) => setOpen(o => { const n = { ...o, [id]: !now }; try { localStorage.setItem('nav.groups', JSON.stringify(n)); } catch {} return n; });
  const loadCounts = useCallback(() => { api('/api/monitors/summary').then(s => setCounts({ actionable: s.actionable ?? 0, unread: s.unread_notifications ?? 0 })).catch(() => {}); }, []);
  useEffect(() => {
    if (!ready) return;
    loadCounts();
    const t = setInterval(loadCounts, 60_000);
    window.addEventListener('monitors:changed', loadCounts);
    return () => { clearInterval(t); window.removeEventListener('monitors:changed', loadCounts); };
  }, [ready, loadCounts]);
  useEffect(() => { setDrawer(false); }, [path]);

  const page = PAGES[path] ?? { title: 'Backtesting Studio', desc: '' };
  const group = NAV.find(g => g.items.some(it => isActive(path, it)));
  const count = (b?: Badge) => (b === 'actionable' ? counts.actionable : b === 'unread' ? counts.unread : 0);

  return (
    <div className="relative bg-canvas lg:flex min-h-screen">
      {drawer && <div className="fixed inset-0 bg-black/30 z-40 lg:hidden" onClick={() => setDrawer(false)} aria-hidden />}
      <aside aria-label="Primary" className={cx('bg-surface flex flex-col shrink-0 z-50 transition-[width,transform] duration-[180ms] border-r border-line',
        'max-lg:fixed max-lg:inset-y-0 max-lg:left-0 max-lg:w-[236px]', drawer ? 'max-lg:translate-x-0' : 'max-lg:-translate-x-full',
        'lg:sticky lg:top-0 lg:h-screen', rail ? 'lg:w-[56px]' : 'lg:w-[236px]')}>
        <div className="relative h-[72px] shrink-0 flex items-center">
          <button aria-label={drawer ? 'Close navigation' : 'Collapse or expand sidebar'} onClick={() => (window.innerWidth < 1024 ? setDrawer(false) : toggleRail())}
            className="w-10 h-10 flex items-center justify-center" style={{ marginLeft: rail ? 8 : 18 }}>
            <span className="relative w-4 h-[11px]">{[0, 5, 10].map(y => <span key={y} className="absolute left-0 w-4 h-[1.4px] bg-[#9a9a9a]" style={{ top: y }} />)}</span>
          </button>
          {!rail && <div className="ml-2"><Logo /></div>}
        </div>
        <nav className="flex-1 overflow-y-auto overscroll-contain pb-4" aria-label="Sections">
          {NAV.map(g => {
            const hasActive = g.items.some(it => isActive(path, it));
            const expanded = rail || hasActive || open[g.id] !== false;        // groups start open; the current page's group always is
            const groupCount = g.items.reduce((n, it) => n + count(it.badge), 0);
            return (
              <div key={g.id} className={cx(rail ? 'pt-2 mt-1 border-t border-line first:border-t-0' : 'mt-2')}>
                {!rail && <button onClick={() => !hasActive && toggleGroup(g.id, expanded)} aria-expanded={expanded} aria-controls={`nav-${g.id}`}
                  className={cx('w-full flex items-center gap-1 px-5 h-[26px] text-[11px] uppercase tracking-[0.6px] text-muted', !hasActive && 'hover:text-body')} title={hasActive ? 'Contains the current page' : expanded ? 'Collapse' : 'Expand'}>
                  <Icon name="chevron" size={11} className={cx('transition-transform duration-[120ms]', expanded && 'rotate-90')} /><span className="flex-1 text-left">{g.label}</span>
                  {!expanded && groupCount > 0 && <span className="num normal-case text-[11px] text-loss">{groupCount}</span>}
                </button>}
                {expanded && <div id={`nav-${g.id}`}>{g.items.map(it => <NavItem key={it.href} it={it} active={isActive(path, it)} rail={rail} count={count(it.badge)} onClick={() => setDrawer(false)} />)}</div>}
              </div>
            );
          })}
          {!rail && <p className="mx-5 mt-4 text-[11px] leading-[14px] text-muted">Research and monitoring only. The app never places orders.</p>}
        </nav>
      </aside>

      <div className="flex-1 min-w-0 flex flex-col">
        <header className="flex items-start gap-3 px-4 lg:pl-[18px] lg:pr-[17px] pt-3 lg:pt-4 pb-3">
          <button aria-label="Open navigation" onClick={() => setDrawer(true)} className="lg:hidden w-10 h-10 -ml-2 flex items-center justify-center shrink-0"><Icon name="dashboard" /></button>
          <div className="min-w-0 flex-1">
            <nav aria-label="Breadcrumb" className="text-chip text-muted flex items-center gap-1 flex-wrap min-h-[20px]">
              <Link href="/" className="hover:text-body">Home</Link>
              {group && group.id !== 'overview' && <><Icon name="chevron" size={10} /><span>{group.label}</span></>}
              {page.parent && <><Icon name="chevron" size={10} /><Link href={page.parent[1]} className="hover:text-body underline">{page.parent[0]}</Link></>}
            </nav>
            <h1 className="text-[24px] leading-[32px] lg:text-page font-normal text-text m-0 truncate">{page.title}</h1>
            {page.desc && <p className="text-base13 text-muted m-0 max-lg:hidden">{page.desc}</p>}
          </div>
          <div id="header-slot" className="flex items-center gap-2 mt-[22px]" />
          <Link href="/notifications/" aria-label={`Notifications${counts.unread ? `: ${counts.unread} unread` : ''}`} title="Notifications"
            className="relative mt-[22px] w-[31px] h-[31px] max-lg:w-10 max-lg:h-10 flex items-center justify-center rounded-btn border border-line bg-surface hover:bg-canvas shrink-0">
            <Icon name="bell" size={16} />{counts.unread > 0 && <span className="absolute -top-1 -right-1 num text-[10px] leading-[15px] min-w-[15px] h-[15px] px-[3px] rounded-full bg-[var(--primary)] text-white text-center">{counts.unread > 99 ? '99+' : counts.unread}</span>}
          </Link>
          <Menu trigger={({ toggle, open: o }) => (
            <Button variant="primary" className="min-w-[81px] mt-[22px] shrink-0" aria-haspopup="menu" aria-expanded={o} onClick={toggle}>
              <span className="max-sm:hidden">New</span><span className="sm:hidden">+</span>
              <span aria-hidden className="max-sm:hidden ml-1 inline-block" style={{ width: 0, height: 0, borderLeft: '4px solid transparent', borderRight: '4px solid transparent', borderTop: '5px solid currentColor' }} />
            </Button>)}>
            {close => <>
              <MenuItem onClick={() => { close(); router.push('/new/'); }}>New backtest</MenuItem>
              <MenuItem onClick={() => { close(); router.push('/builder/'); }}>New strategy</MenuItem>
              <MenuItem onClick={() => { close(); router.push('/compare/'); }}>New comparison</MenuItem>
              <MenuItem onClick={() => { close(); router.push('/library/'); }}>Start using a strategy…</MenuItem>
            </>}
          </Menu>
        </header>
        <main className="flex-1 mx-0 lg:ml-[18px] lg:mr-[17px] bg-surface border border-line min-w-0">
          {bootError ? <div className="p-6"><Banner kind="error" title="The backend is not reachable">{bootError}. Start it with <code className="font-mono">uvicorn backend.main:app</code> from the project folder, then reload.</Banner></div>
            : !ready ? <div className="p-6 grid gap-3" aria-busy="true"><div className="skeleton" style={{ height: 24, width: '40%' }} /><div className="skeleton" style={{ height: 220 }} /></div> : children}
        </main>
        <div className="h-5" />
      </div>
      <Toasts />
    </div>
  );
}
/** Portal target for page-level header actions such as "Download report". */
export const HEADER_SLOT = 'header-slot';
/** Tell the shell (and its badges) that monitored strategies or alerts changed. */
export const monitorsChanged = () => { try { window.dispatchEvent(new Event('monitors:changed')); } catch {} };
