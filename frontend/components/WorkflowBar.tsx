'use client';
// Sticky action bar for multi-step workflows: Previous, step progress, why the next action is unavailable, and the
// primary action. It stays at the bottom of the window while the page scrolls and takes its own space at the end of
// the page, so it never covers the last fields.
import type { ReactNode } from 'react';
import { Button, cx } from './ui';

export function WorkflowBar({ step, total, label, onPrev, prevDisabled, status, blocked, children, className }: {
  step?: number; total?: number; label?: string; onPrev?: () => void; prevDisabled?: boolean;
  status?: ReactNode; blocked?: string | null; children: ReactNode; className?: string;
}) {
  const pct = step != null && total ? Math.round(((step + 1) / total) * 100) : null;
  return (
    <div role="region" aria-label="Workflow actions" className={cx('sticky bottom-0 z-30 border-t border-line bg-surface shadow-[0_-4px_12px_rgba(0,0,0,0.08)]',
      'px-4 lg:pl-[22px] lg:pr-[56px] py-2 pb-[max(8px,env(safe-area-inset-bottom))] flex flex-wrap items-center gap-x-3 gap-y-2', className)}>
      {onPrev && <Button onClick={onPrev} disabled={prevDisabled}>Previous</Button>}
      {pct != null && (
        <div className="min-w-[150px] flex-1 max-w-[260px]" aria-live="polite">
          <div className="text-chip text-body truncate" title={label}><span className="font-semibold">Step {step! + 1} of {total}</span>{label ? ` · ${label}` : ''}</div>
          <div className="h-1 bg-line rounded-[2px] mt-1" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100}><div className="h-1 bg-primary rounded-[2px]" style={{ width: `${pct}%` }} /></div>
        </div>
      )}
      {status && !blocked && <span className="text-chip text-muted hidden xl:inline">{status}</span>}
      <span className="flex-1" />
      {blocked && <span className="text-chip text-warn max-w-[300px]" role="status">{blocked}</span>}
      <div className="flex gap-2 items-center whitespace-nowrap">{children}</div>
    </div>
  );
}
