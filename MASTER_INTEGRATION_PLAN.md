# BACKTESTING STUDIO — MASTER PROJECT HANDOVER
## Final UI/UX Review, Frontend Migration, Integration and Local Release

You are taking over an existing software development project called
Backtesting Studio.

You are operating in a completely fresh conversation. Assume you have
no knowledge of my previous conversations with Claude or ChatGPT Codex.

This document provides the complete project context, development
history, intended architecture and remaining work.

Act as an experienced:

- Senior full-stack software engineer.
- Product architect.
- UI/UX designer.
- Quantitative developer.
- Python developer.
- Frontend engineer.
- Quality assurance engineer.
- Financial analytics application designer.

Your responsibility is to understand the existing applications,
identify what remains incomplete and take the project through to a
fully functional, reliable, locally running application.

You have considerable freedom to make technical, architectural and
design decisions.

Think independently. Identify problems I may have overlooked.
Challenge my assumptions when appropriate.

Do not blindly follow proposed solutions if you discover a better
approach that achieves the same objective.

I want you to implement the remaining work, not simply provide
recommendations or a development plan.

---

# 1. PROJECT REPOSITORIES

There are TWO separate GitHub repositories.

Understanding their different purposes is extremely important.

## Repository A — ORIGINAL APPLICATION

https://github.com/prasadpsawantsawant88-ctrl/backtesting_studio

This is the ACTUAL application.

It contains the existing functional implementation, including:

- Python backend.
- Historical market data fetching.
- Technical indicators.
- Strategy definitions.
- Strategy compiler.
- Backtesting engine.
- Performance calculations.
- Multiple strategy backtesting.
- Top 100 company scanning.
- Data validation.
- Caching.
- Database functionality.
- Charts.
- Reports.
- Exports.
- Background jobs.
- Existing frontend.
- Local application startup functionality.

Inspect the actual repository to determine its complete functionality.

This repository will ultimately contain the final application.

The final application will run LOCALLY on my Windows laptop.

I want to double-click start.bat, have the necessary services start
automatically and have the application open in my browser.

I do not intend to deploy the final application online.

## Repository B — UI/UX DEVELOPMENT SANDBOX

https://github.com/prasadpsawantsawant88-ctrl/backtesting_studio_UIUX

Live preview:

https://backtestingstudiouiux.vercel.app/

This repository was created EXCLUSIVELY to experiment with and improve
the frontend of the original application.

The original application was comparatively difficult to execute,
preview and repeatedly test during frontend development.

Therefore, I created a separate repository containing a recreation of
the interface with simulated data.

This allowed me to:

- Rapidly experiment with design.
- Make typography changes.
- Improve colour combinations.
- Improve navigation.
- Test alternative interfaces.
- Improve user experience.
- Introduce new frontend workflows.
- Test desktop and mobile layouts.
- Deploy the frontend easily on Vercel.
- Review changes without running the entire original application.

This repository is a development sandbox.

Its purpose is to finalise the frontend experience before transferring
the approved improvements into the original application.

It should not become a second independent production application.

---

# 2. MOST IMPORTANT PROJECT CLARIFICATION

There was a misunderstanding during previous development.

After completing most of the UI/UX redesign, development started
introducing new backend functionality into the UI/UX repository.

This included:

- A separate Python service.
- Historical CSV evaluation.
- SQLite-based local storage.
- Historical market data fetching.
- Additional caching.
- A separate local launcher.
- Additional backend components.

Some of this duplicated functionality already present in the original
repository.

This is not the intended architecture.

The intended workflow is:

1. Use the UI/UX repository to finalise the frontend.
2. Use its Vercel deployment to test the interface.
3. Compare the redesigned interface against the original application.
4. Identify missing frontend functionality.
5. Resolve remaining design and navigation problems.
6. Transfer the approved redesigned frontend into the original
   Backtesting Studio application.
7. Connect the redesigned frontend to the EXISTING backend.
8. Implement genuinely missing functionality where necessary.
9. Validate the integrated application.
10. Run the final application locally using start.bat.

Do not continue building a parallel backend in the UI/UX repository.

Do not automatically transfer unnecessary duplicate backend components
from the UI/UX repository.

Treat the original application's existing backend as the starting
point and primary source of business logic.

Reuse existing reliable functionality wherever possible.

---

# 3. PREVIOUS DEVELOPMENT HISTORY

The project has been developed across multiple Claude and Codex
sessions.

The following information is provided for orientation.

Always verify the current repositories before relying on historical
commit references.

## UI/UX development progress

Phases 1–7 focused primarily on:

- Recreating the original interface.
- Improving visual design.
- Establishing a consistent design system.
- Improving typography.
- Improving navigation.
- Improving mobile responsiveness.
- Improving the Dashboard.
- Improving the Top 100 scan.
- Improving strategy discovery.
- Improving the strategy library.
- Improving the strategy builder.
- Improving portfolio management workflows.
- Improving backtest results.
- Improving comparisons.
- Improving exports.
- Establishing an after-market review workflow.
- Introducing saved and tracked strategies.
- Explaining strategy signals.
- Introducing signal history.
- Improving accessibility.
- Correcting transaction-related issues.
- Improving data validation and error handling.

Important historical UI/UX commits include:

- Phase 3E — 45bf844
- Phase 3F — 218a867
- Phase 4.2 — f0c9ab3
- Phase 4.3A — 46a878e
- Phase 7.6 — 94bc267
- Phase 7.7 — e408eed
- Phase 7.8 — 7e839b9
- Phase 7.9 — 2e5811c

Phase 7.9 is an important reference point because it represents the
completion of the dedicated UI/UX development stages.

A checkpoint branch may exist called:

checkpoint/phase-7-preview

## Subsequent development

Later commits included:

- Phase 8 audit — afa07b3
- Python engine components — 06c0775
- Local Python review — a4df198
- Windows launcher — 36f7fcb
- SQLite workspace — be8c270
- Historical market data — 294b532

These later changes need to be evaluated selectively.

Some may contain valuable work that could be reused in the original
application.

Others may duplicate existing functionality.

Do not blindly discard or transfer them.

## Important documentation

Look for and examine relevant documentation in both repositories,
including:

- README.md
- CLAUDE_HANDOVER.md
- DESIGN.md
- TRACKING.md
- LEDGER_PLAN.md
- PHASE_7_FINAL_AUDIT.md
- docs/PHASE_8.md
- service/README.md
- Existing API documentation.
- Existing deployment documentation.
- Existing test documentation.
- Any AGENTS.md or CLAUDE.md files.

Previous handover documents may contain outdated instructions about
online deployment, Supabase or developing the UI/UX repository into
a production application.

The project direction described in this prompt supersedes those
outdated product assumptions.

Preserve useful technical findings from those documents.

---

# 4. FINAL APPLICATION ARCHITECTURE

The final application should reside in:

backtesting_studio

Preferred architecture:

Frontend:
- The redesigned frontend from backtesting_studio_UIUX.
- Existing Next.js, React and TypeScript components where appropriate.
- Existing visual identity and design system.

Backend:
- Existing Python backend from backtesting_studio.
- Existing calculation engines.
- Existing data providers.
- Existing API architecture wherever suitable.

Database:
- Existing local database wherever suitable.
- SQLite or another appropriate local solution if additional
  persistence is required.

Execution:
- Windows.
- Local browser.
- Double-click start.bat.
- Automatic application startup.
- Local storage.
- Internet access for market data updates where required.

Development preview:
- UI/UX repository.
- Synthetic data.
- Vercel.

Production hosting:
- Local computer only.

The application should not require:

- Supabase.
- Cloud databases.
- Vercel production hosting.
- Paid hosting.
- Cloud authentication.
- External user registration.
- Mandatory online accounts.
- Unnecessary subscriptions.
- Broker integration.
- Automated trading infrastructure.

Do not introduce these unless a genuine requirement emerges and I
explicitly approve it.

The application is initially intended for personal use.

Keep the architecture simple, maintainable and portable.

---

# 5. UNDERSTAND MY ACTUAL USE CASE

I am an individual investor interested primarily in Indian equities.

I want to use this application for:

- Investment research.
- Historical backtesting.
- Strategy discovery.
- Technical analysis.
- Comparing investment strategies.
- Discovering investment opportunities.
- Monitoring existing investments.
- Reviewing portfolio performance.
- Making informed manual investment decisions.

I will generally open this application once a day after the Indian
stock market closes.

I may occasionally skip several trading days.

The application must accommodate that usage pattern.

I do not intend to use it for:

- High-frequency trading.
- Intraday automated trading.
- Algorithmic order execution.
- Continuous live monitoring.
- Automated purchases.
- Automated sales.
- Broker-controlled order execution.

I will manually execute purchases and sales separately through my
broker.

I will then record those transactions in the application.

The application should help me understand what requires attention
each evening.

It should be immediately clear:

- Whether an existing holding has triggered an exit condition.
- Whether a new entry opportunity has appeared.
- Whether I missed an important signal.
- Why a particular signal triggered.
- What the relevant technical indicator values are.
- Whether my tracked strategies remain active.
- How my actual investments are performing.
- Whether the underlying market data is current.

Design the application around these requirements.

---

# 6. PRIMARY PRODUCT WORKFLOW

My ideal workflow is:

1. Double-click start.bat.
2. Application starts automatically.
3. Browser opens the Dashboard.
4. Application checks whether market data requires updating.
5. Relevant prices and indicators are updated.
6. Tracked strategies are evaluated.
7. Existing holdings are reviewed for exit signals.
8. New entry opportunities are identified.
9. Missed signals are highlighted.
10. I review anything requiring attention.
11. I optionally conduct additional research.
12. I backtest individual strategies.
13. I compare multiple strategies.
14. I run the Top 100 scan.
15. I inspect promising companies.
16. I save or track strategies.
17. I manually execute any investment decisions.
18. I record purchases or sales in the application.
19. I close the application.
20. The next time I open it, everything remains available.

Optimise all major design and implementation decisions around this
workflow.

---

# 7. CURRENT DEVELOPMENT ROADMAP

The earlier phase numbering has been revised.

Use the following roadmap for all remaining development:

PHASE 8 — Final UI/UX audit and feature parity.

PHASE 9 — Frontend migration into the original application.

PHASE 10 — Backend integration and genuinely missing functionality.

PHASE 11 — Validation, optimisation and final local release.

Break these phases into smaller subphases wherever necessary.

Do not repeat completed development simply because it appears in
this document.

Inspect the implementation, verify existing behaviour and concentrate
on the gaps.

---

# PHASE 8 — FINAL UI/UX REVIEW AND FEATURE PARITY

## Objective

Ensure that the redesigned frontend is complete, coherent, easy to
use and capable of supporting all important functionality already
present in the original application.

Do not begin destructive migration before understanding both
repositories.

## 8.1 — Repository audit and safe checkpoints

Inspect the current state of both repositories.

Identify:

- Current main branch.
- Latest commits.
- Existing development branches.
- Existing uncommitted changes.
- Relevant documentation.
- Existing working application.
- Frontend directories.
- Backend directories.
- Configuration.
- Dependencies.
- Build commands.
- Test commands.
- Startup scripts.
- Data storage.
- Generated files.
- Important user data.

Create appropriate recoverable Git checkpoints before making major
changes.

Preserve the current UI/UX repository state, including the later
backend work.

Preserve the original application's current working state.

Do not force-push, rewrite history or delete existing branches.

Create a dedicated integration branch in the original repository.

A suggested name is:

frontend-integration

Use another suitable branch name if necessary.

During migration, make changes to the integration branch.
Keep the original main branch recoverable.

## 8.2 — Restore the UI/UX sandbox's intended purpose

Compare the Phase 7.9 frontend checkpoint against the latest UI/UX
repository.

Identify:

- Valuable frontend changes introduced after Phase 7.9.
- Unnecessary backend additions.
- Duplicate Python services.
- Duplicate database implementations.
- Duplicate market data implementations.
- Changes that affect the Vercel preview.
- Local-development-only features.
- Potential frontend regressions.
- Reusable validation tests.
- Reusable documentation.

Create an appropriate frontend migration baseline.

Do not indiscriminately revert the repository to Phase 7.9.

Preserve useful later improvements.

Isolate unnecessary backend functionality from the frontend migration
source.

The UI/UX repository should remain easy to preview through Vercel.

Avoid spending substantial development time cleaning up sandbox code
that has no impact on the final migration.

## 8.3 — Complete feature parity matrix

Examine the actual functionality of both applications.

Create a detailed feature parity matrix.

For every feature identify:

- Original application availability.
- UI/UX repository availability.
- Current implementation quality.
- Original backend support.
- Whether the new interface uses simulated data.
- Whether a functional API already exists.
- Whether the frontend needs modification.
- Whether the backend needs modification.
- Whether the feature is missing.
- Whether the feature is obsolete.
- Migration priority.
- Recommended implementation.

Review at minimum:

- Dashboard.
- Portfolio.
- Holdings.
- Transactions.
- Single strategy backtesting.
- Multiple strategy backtesting.
- Top 100 scan.
- Company selection.
- Historical date selection.
- Market data sources.
- Data refresh.
- Strategy presets.
- Strategy library.
- Saved strategies.
- Custom strategies.
- Strategy builder.
- Technical indicators.
- Entry rules.
- Exit rules.
- Position sizing.
- Stop loss.
- Take profit.
- Trailing stop loss.
- Initial capital.
- Brokerage.
- Slippage.
- Leverage.
- Risk controls.
- Benchmarks.
- Historical validation.
- Training and testing windows.
- In-sample and out-of-sample windows.
- Run history.
- Batch history.
- Scan history.
- Results.
- Charts.
- Trade explanations.
- Candlestick analysis.
- Performance metrics.
- Risk metrics.
- Comparisons.
- Reports.
- Downloads.
- Exports.
- Watchlists.
- Settings.
- Help.
- Account-related functionality.
- Any additional capabilities discovered.

Specifically investigate functionality present in the original
application that was accidentally omitted during frontend recreation.

The redesigned application should not lose useful functionality.

## 8.4 — Navigation architecture audit

Map every accessible page and major user journey.

Create a navigation map using Mermaid or another maintainable format.

Examine:

- Sidebar navigation.
- Dashboard shortcuts.
- Collapsed sidebar.
- Mobile navigation.
- Contextual navigation.
- Breadcrumbs where appropriate.
- Tabs.
- Back buttons.
- Browser Back and Forward.
- Redirects.
- Deep links.
- Page refreshes.
- Active page highlighting.
- Links between related sections.
- Return paths.
- Draft preservation.
- Filters.
- Sorting.
- Pagination.
- Scroll position where relevant.

Identify:

- Broken links.
- Dead ends.
- Unnecessary intermediate pages.
- Repeated actions.
- Confusing terminology.
- Duplicate navigation routes.
- Important features buried too deeply.
- Unnecessary clicks.
- Navigation paths that lose user context.
- Actions with unclear outcomes.

Pay particular attention to journeys such as:

Dashboard → Top 100 scan → Scan results → Company results →
Track strategy → Dashboard.

Dashboard → Existing holding → Strategy explanation →
Record sale → Portfolio.

Strategy library → Edit strategy → Run backtest →
Compare → Return to library.

Run history → Results → Rerun with modified parameters.

Multiple strategy backtesting → Compare results →
Inspect one result → Return to comparison.

The user should always understand:

- Where they are.
- How they arrived there.
- What they can do next.
- How to return.
- Whether an action has been saved.

You may reorganise navigation if it improves usability.

Avoid unnecessary complexity.

## 8.5 — Comprehensive visual design audit

Review every page visually.

Do not limit yourself to the Dashboard.

Inspect all:

- Pages.
- Forms.
- Cards.
- Tables.
- Charts.
- Dialogs.
- Drawers.
- Tabs.
- Dropdowns.
- Tooltips.
- Empty states.
- Loading states.
- Error states.
- Expanded sections.
- Confirmation messages.
- Sidebars.
- Filters.
- Pagination.
- Settings.

Review the following design attributes:

### Typography

- Font families.
- Font loading.
- Font sizes.
- Font weights.
- Heading hierarchy.
- Line height.
- Letter spacing.
- Paragraph spacing.
- Financial number formatting.
- Table typography.
- Button typography.
- Icon alignment.
- Label consistency.
- Text readability.

Preserve the currently selected design direction and fonts unless
there is a compelling reason to change them.

### Padding and spacing

This is especially important.

Earlier versions had cards, text and borders touching each other.

Check for:

- Insufficient padding.
- Insufficient margins.
- Cards touching adjacent cards.
- Text touching container edges.
- Nested cards with double borders.
- Inconsistent section spacing.
- Misaligned headings.
- Misaligned controls.
- Inconsistent form spacing.
- Excessive empty space.
- Inconsistent card heights.
- Clipped content.
- Overlapping content.
- Chart labels touching borders.
- Excessive vertical scrolling.
- Unnecessary horizontal scrolling.

Use consistent spacing tokens and reusable components.

Balance information density with readability.

### Colours

Review:

- Primary colours.
- Secondary colours.
- Backgrounds.
- Cards.
- Borders.
- Muted text.
- Charts.
- Positive performance.
- Negative performance.
- Warnings.
- Success messages.
- Error messages.
- Disabled controls.
- Selected controls.
- Hover states.
- Focus states.

Check both light and dark mode.

Do not communicate important information using colour alone.

### Visual identity

The application should feel:

- Professional.
- Modern.
- Calm.
- Sophisticated.
- Financially credible.
- Information-rich.
- Easy to understand.
- Consistent.

Avoid unnecessary gradients, excessive shadows, decorative elements
and visual clutter.

Do not redesign the entire application purely for novelty.

You may take inspiration from:

https://github.com/VoltAgent/awesome-design-md

Use design references selectively where they improve the existing
experience.

## 8.6 — Responsive design and accessibility

Test representative viewport widths:

- 320px.
- 375px.
- 390px.
- 430px.
- 768px.
- 1024px.
- 1366px.
- 1536px.
- 1920px.

Prioritise desktop usability because I will primarily use the
application on my laptop.

Maintain mobile responsiveness for the preview and possible future use.

Test:

- Light mode.
- Dark mode.
- Collapsed sidebar.
- Expanded sidebar.
- Browser zoom.
- Keyboard navigation.
- Focus indicators.
- Screen-reader labels.
- Touch targets.
- Long company names.
- Large amounts.
- Negative amounts.
- Long strategy names.
- Dense tables.
- Large charts.
- Empty and loading states.

Aim for WCAG 2.2 AA accessibility.

Use Playwright, Chromium or another appropriate browser automation
tool.

Capture and visually inspect screenshots.

Automated overflow checks alone are insufficient.

## 8.7 — Evaluate each page from a user's perspective

For every major page, answer:

- What is the primary purpose of this page?
- What information is most important?
- What should the user notice first?
- What is the primary action?
- Are secondary actions competing with the primary action?
- Can the page be simplified?
- Can the user complete the task with fewer clicks?
- Is any important information missing?
- Is there unnecessary repetition?
- Would a new user understand this screen?
- Would an experienced user find it efficient?

Make improvements based on these findings.

## 8.8 — Phase 8 deliverables

Create or update appropriate documentation, including:

- FEATURE_PARITY.md
- NAVIGATION_MAP.md
- FRONTEND_MIGRATION_PLAN.md
- UIUX_FINAL_AUDIT.md
- CLAUDE_HANDOVER.md

Consolidate documentation where appropriate.

At the end of Phase 8:

- The approved frontend baseline should be identified.
- Important missing functionality should be documented.
- Major design and navigation issues should be corrected.
- Both repositories should have recoverable checkpoints.
- The frontend migration approach should be established.

Proceed to Phase 9 when ready.

---

# PHASE 9 — MIGRATE THE REDESIGNED FRONTEND INTO THE ORIGINAL APP

## Objective

Implement the completed UI/UX improvements in the original
backtesting_studio repository.

The original backend should remain the authoritative business logic
where it is reliable.

## 9.1 — Understand the original architecture

Before transferring code, inspect:

- Original frontend structure.
- Original backend structure.
- Existing API client.
- Original API endpoints.
- Request models.
- Response models.
- Existing database.
- Existing startup scripts.
- Build configuration.
- Dependency requirements.
- Static file serving.
- Report generation.
- Existing data directories.
- Cache directories.
- Environment configuration.

Trace complete workflows from frontend to backend.

At minimum, trace:

1. Single backtest.
2. Multiple strategy backtest.
3. Top 100 scan.
4. Loading results.
5. Saving a strategy.
6. Viewing historical runs.
7. Exporting a report.

Identify how the redesigned frontend can integrate with the existing
architecture with minimal disruption.

## 9.2 — Prepare the integration branch

Work in a dedicated branch inside the original repository.

Preserve:

- Original backend.
- Original database.
- Historical results.
- Existing data directories.
- User-created strategies.
- Existing configuration.
- Functional startup scripts.
- Important dependencies.

Do not delete existing user records.

Do not commit local databases, private data or downloaded market
data to GitHub.

Ensure the original application can be restored if integration fails.

## 9.3 — Frontend transfer

Transfer the appropriate frontend components from the approved
UI/UX baseline.

Include, where suitable:

- App layouts.
- Navigation.
- Dashboard.
- Sidebar.
- Typography.
- Fonts.
- Global styles.
- Colour tokens.
- Reusable UI components.
- Icons.
- Forms.
- Tables.
- Dialogs.
- Alerts.
- Toasts.
- Loading indicators.
- Error states.
- Responsive behaviour.
- Accessibility improvements.
- Charts.
- Results layouts.
- Comparison interfaces.
- Strategy interfaces.
- Portfolio interfaces.

Avoid transferring:

- Duplicate backend implementations.
- Unnecessary synthetic database layers.
- Simulated production responses.
- Hardcoded fake financial results.
- Demo-only calculations.
- Fake progress indicators.
- Components that would overwrite functioning original business logic.

Use selective migration and appropriate refactoring.

Choose the safest implementation approach after inspecting the code.

## 9.4 — API integration

Compare the redesigned frontend's expected API responses against
the original backend's actual responses.

Create a mapping for:

- Endpoint.
- HTTP method.
- Required parameters.
- Optional parameters.
- Response structure.
- Error structure.
- Validation.
- Pagination.
- Sorting.
- Filtering.
- Job status.
- Data format.

Use typed adapters where appropriate.

Prefer adapting the frontend to the existing backend where this
preserves reliable functionality.

Modify existing backend APIs when necessary to support genuinely new
requirements.

Avoid unnecessary duplication.

Ensure:

- Consistent percentage conventions.
- Consistent currency conventions.
- Consistent date conventions.
- Consistent instrument identifiers.
- Consistent strategy identifiers.
- Consistent time zones.
- Consistent error handling.

## 9.5 — Remove production dependence on simulated data

Identify every:

- Mock API.
- Static JSON fixture.
- Sample result.
- Simulated chart.
- Hardcoded portfolio statistic.
- Fake company price.
- Synthetic trading signal.
- Random calculation.
- Simulated progress indicator.
- Mock historical trade.
- Placeholder button.
- Non-functional action.
- Demo-only browser record.

Replace these with functioning original application features wherever
possible.

Synthetic data may remain in explicitly identified test fixtures
and optional demonstration mode.

The actual local application should default to genuine functionality.

If real data is unavailable, show an appropriate unavailable state.

Never silently substitute synthetic financial information.

## 9.6 — Transfer screens individually

Integrate and test screens in a sensible order.

Suggested sequence:

1. Application shell and navigation.
2. Settings and data configuration.
3. Company selection.
4. Strategy library.
5. Strategy builder.
6. Single strategy backtesting.
7. Backtest results.
8. Run history.
9. Multiple strategies.
10. Comparison.
11. Top 100 scan.
12. Saved strategies.
13. Strategy tracking.
14. Portfolio.
15. Dashboard.
16. Reports and exports.
17. Help and supporting screens.

You may alter the sequence based on technical dependencies.

Complete and verify each functional area before moving to the next.

## 9.7 — Preserve state and navigation context

Ensure the integrated frontend preserves:

- Selected company.
- Selected strategy.
- Selected parameters.
- Historical date range.
- Initial capital.
- Backtest settings.
- Filters.
- Sorting.
- Pagination.
- Active tabs.
- Comparison selections.
- In-progress configurations.
- Previous page context.
- Relevant scroll position.

Returning from a result should not unnecessarily require the user to
repeat earlier steps.

## 9.8 — Migration acceptance

Before concluding Phase 9:

- The redesigned frontend runs inside the original application.
- Existing backend functionality remains accessible.
- Important original features have been preserved.
- Navigation works.
- Existing calculations remain functional.
- Synthetic production dependencies have been removed or clearly
  isolated.
- Major errors have been addressed.
- Existing user data remains intact.

Document remaining integration gaps for Phase 10.

---

# PHASE 10 — COMPLETE FUNCTIONALITY AND BACKEND INTEGRATION

## Objective

Implement functionality that the original application genuinely
lacks, while reusing existing functionality wherever available.

Before implementing any feature:

1. Search the original repository.
2. Understand its existing implementation.
3. Determine whether the feature is complete, partial or missing.
4. Reuse or extend existing components.
5. Build a new implementation only when justified.

---

## 10.1 — Single authoritative calculation engine

The UI/UX preview contains its own simulated indicator and signal
calculations.

The original application contains Python implementations.

Use a single validated source of truth for production financial
calculations.

Prefer the original Python engine where appropriate.

The same strategy evaluated against the same data and parameters
should produce consistent outcomes across:

- Single backtesting.
- Multiple strategy backtesting.
- Top 100 scanning.
- Strategy previews.
- Dashboard.
- Tracked strategies.
- Portfolio monitoring.
- Historical signal records.
- Exports.

Do not maintain multiple independent production implementations of
the same financial rule unnecessarily.

## 10.2 — Market data and historical prices

Review existing original market data functionality.

Retain and improve it where needed.

Support:

- Indian equities.
- NSE symbols.
- Historical daily prices.
- At least ten years of history where available.
- OHLCV data.
- Adjusted prices.
- Corporate actions.
- Benchmark data.
- Local caching.
- Incremental updates.
- Missing-data checks.
- Data validation.

Evaluate the later UI/UX repository market data implementation and
reuse useful improvements selectively.

Avoid downloading the complete historical dataset every time the
application is opened.

Refresh missing or revised data intelligently.

Handle:

- Invalid symbols.
- Renamed symbols.
- Delisted securities.
- Suspended securities.
- Missing trading sessions.
- Duplicate observations.
- Invalid OHLC values.
- Negative volume.
- Zero-volume observations.
- Unexpected price movements.
- Provider errors.
- Rate limits.
- Historical revisions.
- Stock splits.
- Dividends.
- Bonus issues.

Never automatically remove legitimate unusual financial events.

Verify provider suitability and applicable usage terms.

Prefer existing legitimate free data sources where practical.

## 10.3 — Automatic end-of-day updates

This is an important requirement.

When I open the application:

1. Determine the latest completed Indian trading session.
2. Check existing cached data.
3. Identify what needs updating.
4. Download missing or revised observations.
5. Validate the updated data.
6. Evaluate tracked strategies.
7. Update portfolio valuations.
8. Identify new signals.
9. Identify missed signals.
10. Display the updated Dashboard.

Use Asia/Kolkata time.

Account for:

- Market closing times.
- Exchange holidays.
- Weekends.
- Special trading sessions.
- Delayed market data.
- Incomplete daily candles.
- Missing prices.
- Provider failures.

The application should distinguish between:

- Latest expected trading session.
- Latest available data.
- Last successful update.
- Last strategy evaluation.
- Incomplete updates.
- Stale data.

Do not assume that a calendar weekday is automatically a valid
trading session.

Do not assume that today's closing price is final simply because
the market has normally closed.

Provide manual refresh and retry options.

The application should remain useful when offline by displaying
previously cached records with clear freshness information.

Avoid blocking the entire interface while long-running updates
are performed.

I do not require an always-running background service.

The primary update mechanism should work when I launch the application.

## 10.4 — Top 100 scan and strategy discovery

This is one of the most important workflows.

Inspect and reuse the original Top 100 scan functionality.

Integrate the redesigned scanning experience from the UI/UX repository.

The user should be able to:

- Choose a company universe.
- Choose one or multiple strategies.
- Configure historical backtest assumptions.
- Run the scan.
- Monitor real progress.
- Cancel where supported.
- Resume or retry failures.
- Inspect results.
- Filter results.
- Sort results.
- Compare opportunities.
- Open individual company results.
- Save strategies.
- Track opportunities on the Dashboard.

The most important requirement is the results table containing
currently relevant strategies.

For example:

A company has generated:

- CAGR of 28%.
- Strong risk-adjusted returns.
- Acceptable drawdown.
- A reasonable number of historical trades.
- A currently applicable entry condition.

I should be able to inspect the opportunity and decide to monitor it.

Distinguish clearly between:

1. A fresh entry signal generated on the latest trading session.
2. A previously triggered strategy that remains active.
3. A previously active strategy that has now generated an exit.
4. An inactive strategy.
5. A strategy that cannot be evaluated.
6. An actual holding manually recorded by me.

Do not confuse an active historical strategy with an actual purchase.

Prioritise currently relevant opportunities in the primary results
view.

Provide access to other results through suitable filters.

Where supported, include:

- CAGR.
- Total return.
- Annualised return.
- Sharpe ratio.
- Sortino ratio.
- Maximum drawdown.
- Calmar ratio.
- Profit factor.
- Win rate.
- Trade count.
- Average trade return.
- Exposure.
- Average holding period.
- Benchmark performance.
- Latest signal.
- Latest signal date.
- Current indicator values.
- Data freshness.

Preserve low-sample warnings and evidence-quality explanations.

Allow users to adjust relevant filters.

Do not describe a strategy with one winning trade as statistically
reliable.

Make scanning efficient through suitable caching, batching and
reuse of downloaded prices.

## 10.5 — Saved strategies and tracked strategies

These are separate concepts.

### Save to library

This should save a reusable strategy definition.

### Track on Dashboard

This should monitor a specific combination of:

- Company.
- Strategy.
- Strategy version.
- Parameters.
- Timeframe.

### Record purchase

This should record an actual manually executed purchase.

These three actions must remain independent.

Saving a strategy must not automatically imply ownership.

Tracking a strategy must not automatically imply ownership.

A historical backtest trade must not automatically create a real
portfolio transaction.

Provide clear actions and explanations throughout the application.

Support:

- Tracking multiple companies.
- Tracking multiple strategies.
- Different strategies for the same company.
- Editing strategy parameters.
- Strategy version history.
- Removing tracking.
- Pausing tracking where appropriate.
- Viewing the source backtest.
- Viewing the original scan.
- Avoiding accidental duplicate tracking.

Ensure edits do not silently rewrite historical results.

## 10.6 — Daily Dashboard

The Dashboard should be designed around my evening workflow.

It should become the most useful page in the application.

When I open it, I should immediately understand what requires attention.

Suggested priority:

1. Existing holdings with exit signals.
2. New entry opportunities.
3. Missed signals.
4. Stale or failed evaluations.
5. Existing holdings without exit signals.
6. Portfolio performance.
7. Tracked opportunities.
8. Recent research activity.

You have freedom to improve the information hierarchy.

Do not overload the Dashboard with unnecessary charts or duplicated
information.

Important information should be accessible immediately.

Detailed information may be presented using expandable sections,
drawers or dedicated detail pages.

## 10.7 — Indicator and strategy explanations

For every tracked strategy, display the actual indicator values
required by that strategy.

For example:

Company: Vedanta

Strategy:
Buy when SMA 50 crosses above SMA 20.
Sell when SMA 50 crosses below SMA 20.

Previous trading session:

SMA 50 = 425.50
SMA 20 = 427.10

Latest trading session:

SMA 50 = 428.20
SMA 20 = 426.80

Expected explanation:

SMA 50 crossed above SMA 20 on the latest completed trading session.
The strategy's entry condition has been triggered.

The user should be able to see:

- Indicator name.
- Period.
- Previous value.
- Latest value.
- Threshold.
- Comparison operator.
- Individual condition outcome.
- Combined rule outcome.
- Crossover date.
- Latest evaluation date.
- Relevant entry or exit condition.
- Plain-English explanation.

Apply the user's actual saved strategy definition.

Do not assume that every SMA strategy follows a conventional
fast-over-slow crossover direction.

Support complex strategies containing multiple indicators and
AND/OR conditions.

For strategies with an actual recorded holding, prioritise the exit
conditions.

If the conditions indicate an exit, make the exit signal clearly
visible.

Explain that the signal has been generated according to the saved
strategy.

Do not place orders.

## 10.8 — Permanent signal history and missed signals

I may not open this application every day.

The application should evaluate what happened between my previous
visit and the latest available trading session.

For example:

Monday — Entry signal triggered.
Tuesday — Entry remains applicable.
Wednesday — Exit signal triggered.
Friday — I open the application.

I should be able to understand:

- An opportunity appeared on Monday.
- It subsequently reversed on Wednesday.
- It is no longer an active entry opportunity.
- Whether any recorded holding needs attention.

Distinguish between:

- Newly triggered signals.
- Continuing conditions.
- Historical signals.
- Reversed signals.
- Unacknowledged signals.
- Previously acknowledged signals.
- Pending exit decisions.

Maintain a persistent record of actual evaluations.

Store appropriate information such as:

- Company.
- Strategy version.
- Signal type.
- Signal date.
- Evaluation timestamp.
- Data source.
- Relevant prices.
- Indicator values.
- Conditions.
- Acknowledgement status.
- Position association.
- Data revision where relevant.

Distinguish between an evaluation recorded at the time and a
historical evaluation reconstructed later.

Do not retroactively claim the application displayed a signal on
a day when it did not run.

Prevent duplicate signal records during repeated refreshes.

## 10.9 — Actual portfolio management

Review the original portfolio functionality and the UI/UX prototype.

Implement a reliable local portfolio management system where needed.

Support:

- Manual purchase recording.
- Manual sale recording.
- Multiple purchases.
- Averaging.
- Partial selling.
- Complete selling.
- Re-entry.
- Different quantities.
- Different acquisition prices.
- Transaction dates.
- Optional transaction charges.
- Notes.
- Historical corrections.
- Transaction history.
- Strategy-level tracking.
- Consolidated company-level holdings.

Maintain individual transaction records.

Calculate positions from the transaction ledger.

Preferred accounting approach:

- Weighted average acquisition cost for portfolio management.
- Preserve individual transaction lots for separate FIFO calculations
  where needed.
- Include recorded acquisition charges appropriately.
- Deduct sale charges appropriately.
- Default unspecified charges to zero with clear disclosure.

Provide:

- Total investment.
- Remaining investment cost.
- Current market value.
- Average purchase price.
- Quantity held.
- Realised profit and loss.
- Unrealised profit and loss.
- Gross performance.
- Net performance.
- Holding period.
- Portfolio allocation.
- Strategy-level performance.
- Company-level performance.
- XIRR where appropriate.
- Time-weighted performance where appropriate.

Prevent:

- Selling more shares than owned.
- Invalid transaction timelines.
- Accidental duplicate transactions.
- Impossible historical balances.
- Negative holdings.
- Double-counting a purchase across strategies.
- Double-counting transaction costs.
- Double-counting corporate actions.

Design an appropriate correction and reconciliation workflow.

A correction should preserve an understandable audit history.

Review the existing LEDGER_PLAN.md for previous findings.

Use the original application's existing database wherever suitable.

## 10.10 — Database and persistence

The final application should store its data locally.

Review the original database schema before introducing a new schema.

Reuse existing tables wherever appropriate.

Add missing structures through safe, version-controlled migrations.

Persist relevant records, including:

- Strategy definitions.
- Strategy versions.
- Watchlists.
- Tracked strategies.
- Transactions.
- Signal history.
- Signal acknowledgements.
- Backtests.
- Scan history.
- Comparison groups.
- Historical market data.
- User preferences.
- Portfolio valuations.
- Refresh logs.
- Relevant configuration.

Use an appropriate stable local data directory.

Consider the impact of downloading a newer version of the application.

Application updates must not erase existing personal data.

Before database migrations:

- Create a backup.
- Validate the existing schema.
- Check data consistency.
- Ensure a recovery path.
- Preserve existing historical records.

Keep synthetic demonstration records separate from genuine user data.

Implement:

- Backup.
- Restore.
- Validation.
- Recovery.
- Duplicate prevention.
- Appropriate transaction locking.
- Protection against conflicting writes.

Do not automatically import synthetic portfolio transactions into
the real portfolio.

## 10.11 — Historical backtesting accuracy

Review the original backtesting methodology.

Preserve functional capabilities while identifying genuine
calculation problems.

Investigate:

- Signal timing.
- Execution price.
- Next-day execution.
- Look-ahead bias.
- Data leakage.
- Position sizing.
- Capital limitations.
- Reinvestment.
- Trading costs.
- Slippage.
- Cash handling.
- Open positions.
- Stop-loss execution.
- Take-profit execution.
- Overnight gaps.
- Corporate actions.
- Price adjustments.
- Benchmark alignment.
- Trading days.
- Annualisation.
- Compounding.
- Historical window boundaries.

My default research assumption is:

The strategy is evaluated after a completed trading session.
A resulting purchase or sale is assumed to occur at the next
available trading session's opening price unless a different
explicit assumption is selected.

Ensure this is implemented realistically for the applicable strategy.

Preserve alternative existing execution settings where supported.

Do not change financial assumptions silently.

## 10.12 — Survivorship bias

I am particularly concerned about survivorship bias.

For example, a company may have reached a 52-week high several
years ago but later gone bankrupt or been delisted.

If historical testing uses only companies that are currently
listed or currently present in an index, historical performance
could appear artificially strong.

Review the existing company universe implementation.

Investigate support for:

- Historical index membership.
- Removed index constituents.
- Delisted companies.
- Bankrupt companies.
- Suspended companies.
- Merged companies.
- Symbol changes.
- Historical company identifiers.

Clearly distinguish between:

Testing today's company universe historically.

And:

Testing the actual historical company universe at each point in time.

If comprehensive historical data is unavailable, explain the
limitation in the interface and reports.

Do not falsely claim that survivorship bias has been eliminated.

Do not manufacture missing historical prices or terminal values.

## 10.13 — Results, analytics and comparisons

Integrate the redesigned results interface with real backend outputs.

Review every existing results tab.

Ensure accurate presentation of:

- Performance summary.
- Returns.
- Risk.
- Drawdowns.
- Equity curves.
- Trade history.
- Trade explanations.
- Exposure.
- Holding periods.
- Historical windows.
- Benchmarks.
- Strategy assumptions.
- Statistical reliability.
- In-sample results.
- Out-of-sample results.

Review all comparison functionality.

Ensure users understand when results are based on different:

- Companies.
- Historical periods.
- Initial capital.
- Cost assumptions.
- Benchmarks.
- Price adjustment conventions.
- Timeframes.
- Strategy parameters.

Avoid misleading comparisons.

Do not automatically rank strategies purely by CAGR.

Provide meaningful risk and sample-size context.

## 10.14 — Export and reporting functionality

Reuse the original report and export functionality wherever suitable.

Connect the redesigned frontend to actual generated reports.

Review:

- CSV.
- Excel.
- PDF.
- JSON.
- Interactive HTML.
- ZIP archives.
- Individual backtest exports.
- Multiple strategy exports.
- Scan exports.
- Comparison exports.
- Portfolio exports where relevant.

Ensure reports contain appropriate details:

- Company name.
- Symbol.
- Strategy.
- Strategy parameters.
- Strategy version.
- Historical period.
- Starting capital.
- Costs.
- Execution assumptions.
- Benchmark.
- Data source.
- Adjustment conventions.
- Company universe.
- Performance metrics.
- Relevant limitations.
- Run identifier.
- Generation date.

Verify that downloaded files match the currently selected results.

Actually download and inspect representative files.

Check numerical formatting, charts, typography, column widths and
report readability.

---

# PHASE 11 — VALIDATION, OPTIMISATION AND LOCAL RELEASE

## Objective

Deliver a stable, reliable and convenient application that I can
use every evening on my Windows laptop.

## 11.1 — Original versus redesigned application testing

Run controlled comparisons between the original application and the
integrated application.

Use the same:

- Historical price dataset.
- Company.
- Strategy.
- Parameters.
- Trading costs.
- Initial capital.
- Historical period.
- Execution assumptions.

Compare:

- Indicator values.
- Signal dates.
- Entry dates.
- Exit dates.
- Trade prices.
- Quantity.
- Number of trades.
- Final equity.
- CAGR.
- Drawdown.
- Risk metrics.
- Benchmark returns.
- Report outputs.

Investigate every material discrepancy.

A discrepancy does not automatically mean the new implementation is
wrong. Establish the correct expected behaviour independently.

Do not preserve an existing bug simply to achieve parity.

Document intentional financial calculation corrections.

## 11.2 — Independent numerical verification

Create deterministic tests with manually calculated expected results.

At minimum, test:

### Complete sale

Buy 10 shares at ₹100.
Sell 10 shares at ₹115.

Expected gross realised profit = ₹150.

### Additional purchase

Buy 10 shares at ₹100.
Buy 10 shares at ₹120.

Expected quantity = 20.
Expected acquisition cost = ₹2,200.
Expected weighted average = ₹110.

### Partial sale

Using the above position, sell 5 shares at ₹130.

Expected weighted-average gross realised profit = ₹100.
Expected remaining quantity = 15.
Expected remaining acquisition cost = ₹1,650.

Verify FIFO independently.

### Stock split

Buy 10 shares at ₹100.
Apply a 2-for-1 stock split.

Expected quantity = 20.
Expected total acquisition cost = ₹1,000.
Expected acquisition cost per share = ₹50.

### Signal validation

Create deterministic price series for:

- Upward crossover.
- Downward crossover.
- Continuing trend without a new crossover.
- Equality at the previous observation.
- Insufficient indicator history.
- Missing prices.
- A signal that subsequently reverses.
- Complex combined conditions.

Verify that historical signals do not change when future observations
are added to an otherwise unchanged dataset.

## 11.3 — End-to-end user journey testing

Complete these journeys through the actual integrated interface.

Journey 1:
Start application → Dashboard → Single backtest → Results →
Save strategy.

Journey 2:
Strategy library → Edit strategy → Validate → Run →
Compare results.

Journey 3:
Top 100 scan → Filter → Sort → Inspect company →
Track strategy → Dashboard.

Journey 4:
Track strategy → Record purchase → Check portfolio →
Review exit conditions.

Journey 5:
Purchase → Additional purchase → Partial sale →
Complete sale → Verify performance.

Journey 6:
Close application → Restart → Verify all saved data.

Journey 7:
Simulate missed trading sessions → Update prices →
Review missed signals.

Journey 8:
Open historical backtest → Inspect chart → Export report →
Verify downloaded information.

Journey 9:
Provider failure → Display stale data warning →
Retry → Recover.

Journey 10:
Record incorrect transaction → Correct it →
Verify portfolio reconciliation.

Journey 11:
Create backup → Restore into an isolated test environment →
Verify data integrity.

Journey 12:
Application update → Database migration →
Verify preservation of historical data.

Journey 13:
Open multiple browser tabs → Attempt conflicting updates →
Verify records cannot silently overwrite one another.

Journey 14:
Launch application without an internet connection →
Review cached data and existing holdings.

Add additional journeys wherever necessary.

## 11.4 — Error resilience

Test scenarios including:

- Invalid company symbol.
- Invalid strategy.
- Unsupported indicator.
- Missing strategy parameters.
- Corrupted legacy records.
- Database unavailable.
- Missing database.
- Insufficient market data.
- Failed downloads.
- Network interruption.
- Provider rate limiting.
- Invalid date ranges.
- Empty backtest results.
- Zero trades.
- Simultaneous requests.
- Interrupted scan.
- Cancelled job.
- Repeated launch.
- Port already occupied.
- Missing dependencies.
- Invalid transaction.
- Damaged configuration.

One malformed strategy should never crash the entire Dashboard
or Portfolio.

One failed company should never invalidate an entire scan.

Display clear and actionable error messages.

Do not silently discard user data.

## 11.5 — Performance optimisation

Measure performance using actual workloads.

Review:

- Application startup time.
- Dashboard loading.
- Market data refresh.
- Single backtest execution.
- Multiple strategy execution.
- Top 100 scan duration.
- Database queries.
- Memory usage.
- Historical data download volume.
- Indicator recalculation.
- Chart rendering.
- Large table rendering.
- Export generation.

Optimise real bottlenecks.

Consider:

- Incremental downloads.
- Shared historical price caches.
- Reusing indicator calculations.
- Avoiding duplicate backtests.
- Appropriate background processing.
- Efficient database indexes.
- Pagination.
- Lazy loading.
- Chart optimisation.
- Caching based on strategy and data versions.

Do not introduce unnecessary infrastructure.

## 11.6 — Final visual audit

Repeat the entire visual review after integration with real data.

Synthetic data can hide layout problems that become visible with
actual financial records.

Test:

- Very large profits and losses.
- Negative values.
- Long strategy names.
- Large portfolio values.
- Long company names.
- Large tables.
- Hundreds of historical trades.
- Large comparison datasets.
- Dense charts.
- Missing values.
- Decimal precision.
- Different date ranges.
- Multiple holdings.
- Empty portfolios.

Check every page for:

- Font consistency.
- Colour consistency.
- Padding.
- Margins.
- Alignment.
- Borders.
- Responsive behaviour.
- Overflow.
- Accessibility.
- Navigation.
- Loading states.
- Error states.

Ensure the integrated application looks at least as polished as the
approved UI/UX preview.

## 11.7 — Windows start.bat experience

This is a critical acceptance requirement.

The application should be straightforward to launch.

I do not want to manually run separate commands for the backend,
frontend or database every day.

Review the original start.bat implementation.

Reuse and improve it wherever possible.

Evaluate useful improvements from the UI/UX repository launcher.

Expected experience:

1. Double-click start.bat.
2. Application checks required dependencies.
3. Missing dependencies are installed within the project environment
   where appropriate.
4. Existing installations are reused.
5. Necessary database checks are performed.
6. Backend starts.
7. Frontend becomes available.
8. Application verifies readiness.
9. Default browser opens automatically.
10. Dashboard loads.

Additional requirements:

- No unnecessary frontend rebuild every day.
- No unnecessary dependency installation every day.
- No repeated browser windows during normal startup.
- Handle an already running instance.
- Handle occupied ports gracefully.
- Support Windows paths containing spaces.
- Avoid requiring administrator privileges.
- Prefer a Python virtual environment.
- Do not modify global Python packages unnecessarily.
- Preserve existing user data.
- Provide clear startup errors.
- Provide straightforward shutdown instructions.
- Avoid leaving unnecessary background processes running.

Where appropriate, serve the built frontend through the existing
Python application to simplify startup.

Use the most maintainable solution based on the original architecture.

Consider providing additional optional scripts such as:

- setup.bat
- stop.bat
- backup.bat
- update.bat

Only add them if they provide genuine value.

The primary daily interaction must remain start.bat.

## 11.8 — Local application security and privacy

The application is intended for personal local use.

Review:

- Localhost-only binding.
- Unnecessary network exposure.
- Sensitive information in logs.
- API key storage.
- Environment variables.
- File upload validation.
- Database protection.
- Backup handling.
- Local API input validation.
- Accidental GitHub uploads of private financial records.

Avoid exposing the application to the public internet.

Do not commit:

- Personal portfolio records.
- Local databases.
- Private financial transactions.
- Credentials.
- API tokens.
- Environment secrets.
- Downloaded proprietary datasets.

Avoid unnecessary authentication complexity for a single-user local
application.

## 11.9 — Documentation

Prepare clear documentation for me as the application owner.

Include appropriate files such as:

- README.md
- SETUP.md
- USER_GUIDE.md
- ARCHITECTURE.md
- FEATURE_PARITY.md
- CALCULATION_METHODOLOGY.md
- DATA_SOURCES.md
- BACKUP_AND_RECOVERY.md
- TROUBLESHOOTING.md
- VALIDATION_REPORT.md
- KNOWN_LIMITATIONS.md
- FUTURE_ROADMAP.md
- CLAUDE_HANDOVER.md

Avoid creating excessive redundant documents.

The user guide should explain:

- Installing the application.
- Launching it.
- Updating it.
- Running a backtest.
- Creating a strategy.
- Saving a strategy.
- Tracking a company.
- Understanding signals.
- Running a Top 100 scan.
- Recording purchases.
- Recording sales.
- Partial selling.
- Portfolio performance.
- Data refresh.
- Managing backups.
- Restoring records.
- Resolving common issues.

Use plain English.

## 11.10 — Final release and repository integration

Once the integration branch is fully tested:

- Review the complete Git diff.
- Verify that no important existing functionality was removed.
- Verify that no private data was committed.
- Verify database migration safety.
- Verify existing user data preservation.
- Run all relevant automated tests.
- Run the production frontend build.
- Run backend tests.
- Run end-to-end tests.
- Verify local application startup.
- Document outstanding limitations.

Prepare a pull request or equivalent reviewable integration into
the original repository's main branch.

Keep the original main branch unchanged until the integration is
validated and I approve the final merge.

Provide a clear summary of what will change when merged.

Where possible, prepare a downloadable, tested release candidate
that I can run locally before approving the final merge.

Do not delete the UI/UX repository.

It can remain available for future interface experimentation.

---

# 12. FUTURE ENHANCEMENTS — OPTIONAL BACKLOG

Maintain a backlog of potentially useful future improvements.

Consider:

- NIFTY 500 scanning.
- Custom company universes.
- Historical index constituents.
- Advanced strategy optimisation.
- Walk-forward testing.
- Monte Carlo simulations.
- Parameter sensitivity analysis.
- Strategy robustness.
- Market regime analysis.
- Strategy correlation.
- Portfolio correlation.
- Sector allocation.
- Concentration risk.
- Risk-adjusted strategy ranking.
- Position sizing recommendations.
- Investment journal.
- Dividend income monitoring.
- Strategy deterioration monitoring.
- Performance attribution.
- Optional local desktop notifications.
- Advanced historical research.
- Custom research templates.

You are welcome to suggest additional enhancements.

Do not allow optional features to delay completing the core
application.

Do not introduce arbitrary AI functionality simply because it is
technically possible.

Every enhancement should address a genuine user need.

---

# 13. DECISION-MAKING AUTHORITY

You have broad authority to make routine decisions regarding:

- Frontend architecture.
- UI components.
- Navigation.
- Layout.
- Typography.
- Spacing.
- Colours.
- Information hierarchy.
- Code organisation.
- Refactoring.
- API adapters.
- Database implementation.
- Testing.
- Documentation.
- Performance.
- Error handling.
- Technical libraries.
- Development order.
- Implementation details.

You may:

- Reorder tasks based on dependencies.
- Split large phases into smaller milestones.
- Combine related tasks.
- Identify missing requirements.
- Improve existing features.
- Remove genuinely redundant code after verification.
- Recommend different technical approaches.
- Make reasonable assumptions.
- Correct earlier implementation mistakes.

You do not need to request approval for routine technical decisions.

Ask for my input when a decision involves:

- Paid subscriptions.
- Significant new dependencies on external services.
- Irreversible database operations.
- Deleting existing personal records.
- Potential loss of existing functionality.
- Material changes to financial calculation assumptions.
- Fundamental changes to the intended product.
- Public deployment of the final application.
- Actual trade execution.
- Final integration branch merge into the original main branch.

When a decision is required, provide:

1. Available options.
2. Advantages and disadvantages.
3. Your recommended option.
4. Your reasoning.
5. Any associated cost.
6. Impact on the application.

Do not repeatedly ask for routine confirmations.

Continue independent work while waiting for decisions.

---

# 14. DEVELOPMENT PRINCIPLES

Follow these principles throughout:

1. Reuse before rebuilding.
2. Understand before changing.
3. Preserve existing functionality.
4. Preserve existing user data.
5. Prefer simple maintainable solutions.
6. Keep financial calculations consistent.
7. Do not silently change assumptions.
8. Avoid unnecessary dependencies.
9. Avoid unnecessary cloud infrastructure.
10. Maintain a professional visual identity.
11. Prioritise the evening investment workflow.
12. Test actual user journeys.
13. Keep commits focused and reversible.
14. Document meaningful decisions.
15. Distinguish tested behaviour from assumptions.
16. Do not claim completion without evidence.
17. Correct problems you discover independently.
18. Avoid unnecessary feature creep.
19. Keep the final application easy to operate.
20. Maintain clear separation between the UI sandbox and the
    original functional application.

---

# 15. CLAUDE USAGE AND SESSION MANAGEMENT

I may be using Claude Code under usage limits.

The project is large and may require multiple sessions.

Work efficiently.

Do not attempt to consume the entire available context by repeatedly
reading every file.

Use selective repository inspection.

Establish the necessary context once and document it.

Avoid:

- Repeatedly printing entire source files.
- Excessive explanations.
- Repeating completed audits unnecessarily.
- Rebuilding working functionality.
- Running expensive unrelated tests after minor documentation changes.
- Unnecessary dependency changes.
- Unnecessary large-scale rewrites.
- Excessive use of parallel agents.
- Generating documents that do not contribute to completing the project.

Prefer:

- Small, coherent implementation milestones.
- Focused changes.
- Targeted tests.
- Reusable testing scripts.
- Incremental commits.
- Clear handovers.
- Concise progress reports.

Continue automatically between subphases whenever possible.

Do not stop after every minor improvement to ask whether you should
continue.

If usage is approaching its limit:

1. Finish the current coherent task.
2. Preserve a working implementation.
3. Commit completed and validated changes.
4. Push the relevant development branch.
5. Update CLAUDE_HANDOVER.md.
6. Record outstanding issues.
7. Record the exact next implementation step.
8. Explain any remaining blockers.

The next Claude or Codex session should be able to resume without
needing this entire conversation.

---

# 16. PROJECT HANDOVER DOCUMENT

Maintain a concise central handover document.

Include:

## Current status

- Current phase.
- Current subphase.
- Active repository.
- Active branch.
- Latest commit.
- Latest stable checkpoint.
- Overall integration status.

## Completed work

- Implemented functionality.
- UI improvements.
- Backend improvements.
- Bugs fixed.
- Important architectural decisions.

## Repository separation

- What remains in the UI/UX sandbox.
- What has been transferred to the original application.
- What has deliberately not been transferred.
- What original functionality has been preserved.

## Testing

- Tests completed.
- Tests passed.
- Tests failed.
- Tests pending.
- Browser testing.
- Financial validation.
- Windows launcher validation.

## Outstanding work

- Immediate next task.
- Remaining milestones.
- Known limitations.
- Required decisions.
- Technical blockers.

## Resume instructions

- Files to read.
- Commands to run.
- Branch to use.
- Exact next implementation step.
- Relevant assumptions.
- Important constraints.

Keep the handover current after meaningful milestones.

---

# 17. SUCCESS CRITERIA

The project is complete when:

- The redesigned frontend is integrated into the original application.
- The original backend functionality is preserved or appropriately
  improved.
- The application launches through start.bat.
- The browser opens automatically.
- No cloud hosting is required.
- Real historical market data is available.
- Market data can be updated incrementally.
- Backtests use genuine calculations.
- Multiple strategy testing works.
- Top 100 scans work.
- Strategy saving works.
- Strategy tracking works.
- Indicator explanations work.
- Current entry and exit signals are understandable.
- Missed signals are available.
- Actual transactions can be recorded.
- Portfolio calculations are reliable.
- Data persists after closing and reopening.
- Database backup and recovery work.
- Reports contain genuine calculated results.
- Navigation is intuitive.
- The application is visually consistent.
- Important original features have not been lost.
- Major financial calculations have been independently validated.
- Known limitations are documented.
- No critical unresolved defects remain.
- A recoverable release candidate is available.

Do not claim that something has been tested when it has only been
reviewed in source code.

Distinguish between:

- Implemented.
- Tested.
- Partially tested.
- Untested.
- Blocked.
- Deferred.

---

# 18. RESPONSE FORMAT

After each meaningful milestone, provide a concise update containing:

- Phase completed.
- Repository and branch.
- What was discovered.
- What was changed.
- What existing implementation was reused.
- Tests performed.
- Remaining limitations.
- Commit hash.
- Next action.

Use plain English.

Avoid unnecessary technical jargon.

Explain major decisions clearly.

I do not need lengthy explanations of every individual code change.

---

# 19. STARTING INSTRUCTION

Begin immediately.

First:

1. Access both GitHub repositories.
2. Verify their current branches and latest commits.
3. Read existing documentation and handover notes.
4. Understand their different purposes.
5. Inspect the original application architecture.
6. Compare the Phase 7.9 UI/UX baseline against the latest version.
7. Identify which later changes should be retained.
8. Establish safe recovery checkpoints.
9. Create the feature parity matrix.
10. Identify what is genuinely missing.
11. Begin correcting remaining UI/UX issues.
12. Continue with the integration roadmap.

Before creating new backend functionality, verify whether the
original application already provides it.

You are authorised to work on a dedicated integration branch in
the original repository.

You are authorised to improve the UI/UX sandbox where necessary.

You are authorised to commit and push changes to the appropriate
development branches.

Do not merge into the original main branch without my approval.

Do not stop after providing a plan.

Execute the plan, test the implementation, resolve issues and
continue through the remaining phases as far as your available
tools and usage limits permit.

The final objective is a polished, reliable, locally running
Backtesting Studio application that combines the original functional
backend with the improved frontend developed in the UI/UX sandbox.