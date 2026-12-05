# Progress log

### 2026-12-04 19:30 (+06:00) — Enterprise frontend redesign: incident command center

- **কী করেছি:** পুরো frontend redesign করা হয়েছে — Datadog/Grafana/Linear স্টাইলে enterprise-grade incident command center। Collapsible left sidebar navigation (Overview, Incidents, Service Map, SLO & Error Budgets, Evidence Explorer — enabled; Remediation/Agent/Audit/Settings — "soon" badge, disabled), top bar-এ scenario selector + health indicator + light/dark theme toggle, compact lifecycle stepper (Detected → Attributed → Planning… faded), ৪টা KPI card (error rate, burn rate, objective, error budget progress bar), attribution panel (cause card with field change, commit, author, merge/sync times, evidence chain metric→log→span, ruled-out), service dependency SVG map (failing edge highlight, root-cause node লাল), LadderTable (mini burn bar + threshold tick per tier), Timeline strip (change → incident window axis), Exclusions accordion (bar chart per rule), Evidence Explorer (tabbed Metrics/Logs/Spans with chip labels), Incidents page, SLO page। Dark mode: `html.dark` class toggle, সব CSS token override। পুরো rebuild-এ ০ warning।

- **কেন করেছি:** আগের design ছিল vertically stacked report — judge ৫ সেকেন্ডে বুঝতে পারতেন না কী ভাঙল। নতুন layout-এ headline banner + sidebar nav দিয়ে information hierarchy স্পষ্ট। Backend/API/tests-এ কোনো পরিবর্তন করা হয়নি; সব calculation same API থেকে।

- **কোন ফাইল:**
  - `frontend/index.html` — Inter + JetBrains Mono fonts, updated title
  - `frontend/src/index.css` — নতুন CSS token system (neutral ramp, accent, status, dark-mode `html.dark` overrides, nav-link, card, seg, table.data classes)
  - `frontend/src/lib/format.js` — unchanged (format helpers same)
  - `frontend/src/App.jsx` — নতুন app shell: sidebar + topbar + page router, theme/health/scenario state
  - `frontend/src/components/Sidebar.jsx` — নতুন collapsible sidebar with nav
  - `frontend/src/components/TopBar.jsx` — নতুন top bar with scenario selector, health, theme toggle
  - `frontend/src/components/StatusBadge.jsx` — reusable StatusBadge + SeverityBadge
  - `frontend/src/components/IncidentHeadline.jsx` — incident banner (replaces IncidentBanner)
  - `frontend/src/components/LifecycleStepper.jsx` — compact stepper (replaces LifecycleBar)
  - `frontend/src/components/KpiRow.jsx` — ৪ KPI card + budget bar (replaces KeyNumbers)
  - `frontend/src/components/LadderTable.jsx` — full table with mini bars (replaces Ladder)
  - `frontend/src/components/AttributionPanel.jsx` — redesigned cause card + evidence chain
  - `frontend/src/components/TimelineStrip.jsx` — timeline (updated styling)
  - `frontend/src/components/ExclusionsPanel.jsx` — accordion with bar chart (replaces Exclusions)
  - `frontend/src/components/ServiceMap.jsx` — নতুন SVG service dependency map
  - `frontend/src/components/EvidencePage.jsx` — নতুন tabbed evidence explorer
  - `frontend/src/pages/OverviewPage.jsx` — Overview page assembly
  - `frontend/src/pages/IncidentsPage.jsx` — Incidents page
  - `frontend/src/pages/SloPage.jsx` — SLO & Error Budgets page
  - `frontend/src/pages/ServiceMapPage.jsx` — Service Map page
  - `frontend/src/pages/EvidencePageRoute.jsx` — Evidence Explorer route
  - পুরনো files মুছেছি: `SloPanel.jsx`, `KeyNumbers.jsx`, `Ladder.jsx`, `LifecycleBar.jsx`, `IncidentBanner.jsx`, `Exclusions.jsx`

- **কীভাবে চালাব / টেস্ট করব:**
  ```bash
  cd /Users/abdurrahmanmamun/Sentinal-Lab
  uvicorn backend.api.main:app --reload --port 8000   # terminal 1
  cd frontend && npm run dev                           # terminal 2 → http://localhost:5173
  npm run build                                        # production build (0 warnings, 35 modules)
  .venv/bin/python -m pytest -q                        # 77 passed, 10 skipped
  ```

- **জাজ জিজ্ঞেস করলে:** "Left sidebar-এ ৫টা active page — Overview, Incidents, Service Map, SLO, Evidence Explorer। Scenario selector top bar-এ; A–H সব কাজ করে। Dark mode toggle উপরে ডানে। Scenario H-তে NEEDS_REVIEW badge, কোনো cause card নেই, missing evidence warning দেখা যায়। সব সংখ্যা আগের মতো backend API থেকে আসছে — কোনো fabrication নেই। Backend tests 77/77 pass।"

- **এখনো বাকি / সমস্যা:** Service map-এ node positions hardcoded (fixture-এর service list থেকে dynamic layout R3-এ করা যাবে)। Remediation/Agent/Audit/Settings pages "soon" label দিয়ে disabled — R4–R17 আসলে enable হবে। Dark mode-এ SVG service map text color CSS variable-dependent, কিছু browser-এ SVG fill inheritance কাজ নাও করতে পারে।

### 2026-12-04 15:02 (+06:00) — Step 0 + Task 1: back-end foundation এবং R1

- **কী করেছি:** চার স্তরের back-end ফোল্ডার (`core`, `ports`, `adapters`, `api`), Python venv এবং `requirements.txt` বানিয়েছি। `problem/starter/config/slo.example.yaml` কপি করে `config/slo.yaml` বানিয়েছি, যাতে objective, exclusion rule আর burn-rate ladder সব configuration থেকে আসে, কোডে লেখা না থাকে। Fixture adapter `fixtures/corrected/` থেকে আটটা scenario (A–H) লোড করে, আর `core`-এ pure function হিসেবে R1 হিসাব করে: প্রতিটা exclusion rule কত request সরাল, সব rule সহ SLI, প্রতিটা rule বাদ দিলে SLI কেমন হতো, error budget, প্রতিটা ladder tier-এর long/short burn rate, আর single-window burn rate। ৩৯টা pytest এর মধ্যে ৩৬টা pass, ৩টা skip (যে scenario-র corrected burn rate দেওয়া নেই)।
- **কেন করেছি:** requirement R1 এবং scenario A–H-এর indicator/burn part। Section 17 item 5 বলছে ৫ মিনিটের fixture-এ আসল long window নেই, তাই long window-এর বাকি সময়টা "নিরপরাধ (clean)" ধরে নিয়েছি এবং resultant ১ ঘণ্টার burn ১৪২ × ৫/৬০ = ১১.৮× — এটা statement-এর সাথে মিলে যায়। এই ধরে নেওয়াটা কোডে লুকানো নেই, `long_window_assumption` ফিল্ডে স্পষ্ট লেখা আর `clean_prior` flag দিয়ে বদলানো যায়।
- **কোন ফাইল:**
  - `requirements.txt` — fastapi, uvicorn, pyyaml, pydantic, anthropic, pytest.
  - `config/slo.yaml` — objective, window, exclusion rule, ladder, safety (starter থেকে কপি).
  - `backend/core/models.py` — request observation, metric series, loaded scenario-র ডেটা class.
  - `backend/core/config.py` — YAML map থেকে SLO configuration পড়ার pure class.
  - `backend/core/exclusions.py` — configuration-ভিত্তিক rule matching; প্রতিটা rule কত সরাল তা গোনে.
  - `backend/core/sli.py` — SLI, without-rule পুনর্গণনা, error budget, burn rate ও ladder tier.
  - `backend/adapters/fixture_loader.py` — `fixtures/corrected/scenario-X.compact.json` লোডার.
  - `backend/adapters/config_loader.py` — `config/slo.yaml` লোডার.
  - `backend/ports/fixtures.py` — fixture source-এর interface (Protocol).
  - `backend/__init__.py`, `backend/ports/__init__.py` — package marker.
  - `pytest.ini` — repo root কে import path বানায়.
  - `tests/test_r1_scenarios.py` — ৮টা scenario acceptance value-এর সাথে মেলায় (record ID নয়, শুধু মান).
  - `CLAUDE.md` — "Progress log" নিয়ম যোগ করা হয়েছে.
- **কীভাবে চালাব / টেস্ট করব:**
  ```bash
  cd /Users/abdurrahmanmamun/Sentinal-Lab
  source .venv/bin/activate        # প্রথমবার হলে: python3 -m venv .venv
  pip install -r requirements.txt
  pytest -q
  ```
  শুধু R1 টেস্ট: `.venv/bin/python -m pytest tests/test_r1_scenarios.py -q`
- **জাজ জিজ্ঞেস করলে:** "আমরা raw request rows নিজেরাই পড়ি, dashboard-এর সংখ্যা নয়; প্রতিটা exclusion rule কত request সরাল আর rule বাদ দিলে indicator কী হতো — দুটোই দেখাই। Burn rate configuration-এর ladder থেকে long+short দুই window মিলিয়ে হিসাব হয়, আর ৫ মিনিটের fixture-এ long window-এর বাকিটা clean ধরা হয়েছে (১১.৮×), সেটা UI/response-এ লেখা থাকবে।"
- **এখনো বাকি / সমস্যা:** long window-এর clean-prior ধরে নেওয়াটা এই মুহূর্তে ফিক্সচারের সীমাবদ্ধতা — আসল ৩০-দিনের ডেটা এলে `clean_prior=False` দিয়ে সত্যিকার হিসাব হবে। R2 (attribution) আর R3-এর retry amplification এখনো করা হয়নি; error budget শুধু occurrences পদ্ধতিতে, timeslices পরে। API/UI এখনো নেই।

### 2026-12-04 15:14 (+06:00) — Part A: CLI আর long-window mode configuration

- **কী করেছি:** `python -m backend.cli A` (অথবা `all`) চালালে এখন scenario-র পুরো R1 ছবি দেখা যায়: total request, প্রতিটা exclusion rule কত সরাল আর rule বাদ দিলে SLI কেমন, user-visible errors/total/rate, error budget, single-window burn, আর প্রতিটা ladder tier-এর long/short burn ও firing। long window কীভাবে ধরা হবে সেটা এখন `config/slo.yaml`-এর `long_window_mode: clean_prior | observed_only` থেকে আসে; যে tier শুধু long window-এর কারণে fire করছে না, CLI সেটার জন্য "would page in about N min" দেখায় (N = tier factor ÷ short burn × long window)।
- **কেন করেছি:** R1-এর judge checklist (indicator, exclusions, budget, burn rate, tier decisions) কমান্ড লাইন থেকে সরাসরি দেখানো যায়, UI ছাড়াই। assumption-টা কোডের ভেতরে লুকানো না রেখে configuration-এ রাখলে judge বদলে ফলাফল দেখতে পারেন।
- **কোন ফাইল:**
  - `backend/cli.py` — scenario/evaluate/render আর `main()`; `python -m backend.cli <A-H|all>`।
  - `backend/core/config.py` — `long_window_mode` পড়া হয় (অবৈধ মান হলে ValueError)।
  - `backend/core/sli.py` — tier-এ `blocked_by_long_window` আর `would_page_minutes`; mode config থেকে নেওয়া।
  - `config/slo.yaml` — `long_window_mode: clean_prior` যোগ।
  - `tests/test_cli.py` — objective ০.৯৯৯ → ০.৯৯ করলে burn ঠিক ১০ গুণ কমে (একই stored data), mode বদলালে tier firing বদলায়, CLI আউটপুট ও unknown scenario।
- **কীভাবে চালাব / টেস্ট করব:**
  ```bash
  .venv/bin/python -m backend.cli A
  .venv/bin/python -m backend.cli all
  .venv/bin/python -m pytest -q
  ```
- **জাজ জিজ্ঞেস করলে:** "CLI-টাই আমাদের indicator-এর সত্যতা — raw rows থেকে নিজেরাই হিসাব করি, প্রতিটা rule-এর প্রভাব আলাদা দেখাই। Long window-এর ডেটা না থাকলে কোন assumption ব্যবহার হচ্ছে তা লেখা থাকে, আর কোন tier কত মিনিটে page করবে তাও দেখানো হয়।"
- **এখনো বাকি / সমস্যা:** `observed_only` mode-এ long window-এর বাকি অংশও observed rate ধরা হয় (sensitivity দেখানোর জন্য), এটা বাস্তব history নয়। timeslices budgeting এখনো নেই; R2 attribution Part B-তে।

### 2026-12-04 15:32 (+06:00) — Part B: R2 attribution (rules only)

- **কী করেছি:** ফিক্সচারের log/span-এর `response_flags` আর HTTP status দেখে failure mode ঠিক হয় (UO, UH, UT, URX, RL, UC, flag ছাড়া 503), তারপর `config/attribution.yaml`-এ লেখা mechanism অনুযায়ী candidate config field খোঁজা হয়। যে change onset-এর আগে এসেছে এবং mechanism-এর field-এর সাথে মেলে, তার মধ্যে field priority আগে আর সময় পরে — এই ক্রমে সেরা candidate বাছা হয়; একই commit-এ বদলানো সব field (যেমন `http1MaxPendingRequests`) আলাদা করে দেখানো হয়। প্রতিটা attributed cause-এর সাথে metric, log আর span — তিনটাই ফিক্সচারের আসল id দিয়ে দেখানো হয়; বাদ দেওয়া বিকল্প (পুরোনো revision, "payments-api নিজেই নষ্ট") কারণসহ লেখা হয়। কোনো metric+log+span একটা নির্দিষ্ট object/field/value সমর্থন না করলে status `NEEDS_REVIEW` আর missing evidence-এর তালিকা ফেরে — কাছাকাছি সার্ভিসের নাম অনুমান করা হয় না।
- **কেন করেছি:** requirement R2 আর scenario A–H। config-driven রাখার কারণ: judge flag বা field বদলালে কোড না ছুঁয়ে আচরণ বদলাবে। Non-config ফলাফল আলাদা রাখা হয়েছে — B তে canary route (`route/canary`), C তে mesh limiter (`gateway-edge` + EnvoyFilter change), E তে crash করা pod (service নয়)। H-তে (`UH`) candidate config change নেই, তাই NEEDS_REVIEW — এটা ইচ্ছাকৃত, কারণ pool-cap revision (0→20) ছিল remediation attempt, cause নয়।
- **কোন ফাইল:**
  - `config/attribution.yaml` — flag → mechanism → candidate field ম্যাপিং, canary marker, distinguishing/leading metric, fallback metric।
  - `backend/core/attribution.py` — classification, candidate ranking, evidence selection, ruled-out, NEEDS_REVIEW।
  - `backend/adapters/attribution_loader.py` — YAML পড়ার adapter।
  - `backend/cli.py` — R1 টেবিলের নিচে attribution সেকশন।
  - `tests/test_r2_attribution.py` — acceptance values (A), mechanism per scenario, evidence id existence, corrected metric reading, sibling fields, ruled-out, B/C/E non-service causes, H decline, "no revision → NEEDS_REVIEW", CLI output।
- **কীভাবে চালাব / টেস্ট করব:**
  ```bash
  .venv/bin/python -m backend.cli A
  .venv/bin/python -m backend.cli all
  .venv/bin/python -m pytest -q
  ```
- **জাজ জিজ্ঞেস করলে:** "প্রতিটা cause claim তিনটা বাস্তব evidence আইডি (metric, log, span) দিয়ে যুক্ত; flag থেকে mechanism, mechanism থেকে candidate field — সব configuration-এ। মেলে না মানে আমরা অনুমান করি না, NEEDS_REVIEW দিই।"
- **এখনো বাকি / সমস্যা:** এখনো rules-only, AI Reasoning adapter (R15) পরে। G-এর ক্ষেত্রে distinguishing metric ফিক্সচারে নেই, তাই aggregate `http_requests_errors_total` দেখা যায়; self-heal conflict (Argo CD) শনাক্তকরণ R4/R10-এ হবে। timeout (UT/504) আর flag-ছাড়া multi-reporters 503-এর জন্য এই ফিক্সচারে উদাহরণ নেই, শুধু config-এ ম্যাপিং আছে। R3 amplification আর R4 safety নেই।

### 2026-12-04 17:30 (+06:00) — Checkpoint 1: R1/R2 API আর dashboard

- **কী করেছি:** FastAPI backend আর এক পাতা React dashboard বানিয়েছি। Backend পাঁচটা endpoint দেয়: `/health`, `/scenarios` (fixture ফোল্ডার থেকে scenario তালিকা, কোডে লেখা নেই), `/scenarios/{id}/slo` (exclusion table, errors/total/rate, error budget, single-window burn, চারটা tier-এর fired/not fired আর "would page in about N min"), `/scenarios/{id}/attribution` (status, mechanism, cause-এর object/field/old→new/commit/author/time/is_emergency, metric-log-span evidence, ruled-out কারণ, NEEDS_REVIEW-এর missing evidence), আর `/config/slo` (read-only snapshot)। অজানা scenario হলে 404 আর API.md-এর error body (`error`, `message`, `detail`) ফেরে। CORS শুধু `http://localhost:5173`-কে অনুমতি দেয়। Frontend-এ scenario selector, lifecycle bar (Detected → Attributing → Attributed/Needs review; Planning থেকে সামনের ধাপগুলো "not built yet" হিসেবে ধূসর), R1 panel আর R2 panel আছে। Vite `/api` কে `localhost:8000`-এ proxy করে, তাই URL কোডে লেখা নেই। Loading আর backend-down error state-ও আছে।
- **কেন করেছি:** checkpoint 1-এ judge-কে R1 (R1 requirement: indicator, exclusion-এর প্রভাব, budget, burn ladder) আর R2 (cause + বাস্তব evidence, নয়তো সৎ NEEDS_REVIEW) একসঙ্গে দেখানো। API.md-তে `/incidents`, `/slo` ইত্যাদি suggested endpoint আছে, কিন্তু ওগুলো R1/R2-এর scenario-ভিত্তিক ছবি কভার করে না — তাই `/scenarios/{id}/...` নাম রেখেছি (API.md নিজেই বলছে exact route scored নয়); error shape অবশ্য API.md-এর examples/api/error-body.json থেকে নেওয়া। Domain logic `core`-এই আছে, route শুধু adapter+core কল করে, তাই judge objective বদলালে (`/config/slo`-তে দেখা যায়) নতুন হিসাব একই stored data থেকে আসে।
- **কোন ফাইল:**
  - `backend/api/main.py` — FastAPI app, routes, CORS, API-format error handler।
  - `backend/api/serialize.py` — core result → JSON shape (domain decision নেই)।
  - `backend/api/__init__.py` — package marker।
  - `tests/test_api.py` — health, disk থেকে scenario তালিকা, A-র 142×/4260/30000 ও 6 min note, A-র DestinationRule/ledger-service + maxConnections 200→20 + a41f9c2, B-র canary, H-র NEEDS_REVIEW + missing evidence, unknown id → 404 error body, `/config/slo`।
  - `frontend/` — Vite + React (JavaScript) + Tailwind: `src/App.jsx`, `src/components/LifecycleBar.jsx`, `SloPanel.jsx`, `AttributionPanel.jsx`, `src/api.js`, `vite.config.js` (proxy), `index.html`।
  - `README.md` — backend/frontend চালানোর的命令 আর test।
- **কীভাবে চালাব / টেস্ট করব:**
  ```bash
  cd /Users/abdurrahmanmamun/Sentinal-Lab
  source .venv/bin/activate
  uvicorn backend.api.main:app --reload --port 8000     # terminal 1

  cd frontend && npm install && npm run dev             # terminal 2
  # browser: http://localhost:5173

  .venv/bin/python -m pytest -q                         # সব টেস্ট
  ```
- **জাজ জিজ্ঞেস করলে:** "Dashboard-এর প্রতিটা সংখ্যা backend-এ raw fixture থেকে হিসাব হয়, frontend শুধু দেখায়; Vite proxy থাকায় URL-ও কোডে বসানো নেই। Scenario A-তে burn 142×, budget-এর 1.64% খরচ, আর কোনো tier fire করছে না কারণ ১ ঘণ্টার burn 11.8× — dashboard-এ সেটাই লেখা। R2-তে cause কার্ডে object, field, 200→20, commit a41f9c2 দেখানো, আর প্রতিটা দাবির পাশে metric/log/span id; H-তে cause নেই, শুধু missing evidence — অনুমান নয়।"

  **২ মিনিটের checkpoint demo script (বাংলা):**
  1. **প্রথমে Scenario A খুলুন** (selector-এ ডিফল্টই A থাকে)। প্রথমে বড় সংখ্যাটায় আঙুল দিন: "এই সার্ভিসের user-visible error rate 14.20%, objective 99.9%, মানে burn rate 142×।"
  2. **Error budget-এ দেখান:** "30 দিনের budget-এর মাত্র 1.64% খরচ হয়েছে; কিন্তু একই সময়ে কোনো tier fire করেনি — কারণ ladder long+short দুটোই চায়, আর এই ৫ মিনিটের fixture-এ ১ ঘণ্টার burn 11.8×, threshold 14.4×-এর নিচে।" তারপর tier টেবিলের শেষ কলামে "would page in about 6 min" দেখান — "এই কারণেই আমরা এখনই page করছি না, কিন্তু rate চললে ৬ মিনিটে করব।"
  3. **Exclusion টেবিলে দেখান:** "canary, mesh rate-limit, retry — প্রতিটা rule কত সরাল আর rule বাদ দিলে SLI কেমন হতো, আলাদা করে দেখানো; A-তে কোনো rule কিছু সরায়নি, B-তে দেখবেন canary rule 4,242 সরায়।"
  4. **R2 panel-এ নামুন:** "Attribution সবুজ — cause `DestinationRule/ledger-service`, field `maxConnections` 200→20, commit `a41f9c2`।" তারপর evidence তালিকায়: "metric `upstream_rq_pending_overflow`, log-এ `UO` flag, span-এ 503 — তিনটাই fixture-এর আসল id।" Ruled-out-এ: "পুরোনো revision আর 'payments-api নিজেই নষ্ট' — দুটোর কারণসহ বাদ দেওয়া হয়েছে।"
  5. **Selector-এ B বেছে নিন:** "B-তে মোট error বেশি, কিন্তু status তবু ATTRIBUTED — কারণ failure শুধু canary subset-এ; cause `ledger-service-canary`, আর budget-এর বাইরের service path প্রায় অক্ষত।"
  6. **Selector-এ H বেছে নিন:** "H-তে dashboard জোর করে cause বানায়নি — badge হলুদ NEEDS_REVIEW, cause কার্ড নেই, নিচে missing evidence: candidate config change। এটাই আমাদের নিয়ম: evidence ছাড়া অনুমান নয়।"
  7. **শেষ বাক্য:** "এই দুটো পর্দা একই API থেকে আসে — judge objective বা config বদলালে নতুন হিসাব একই stored data থেকে হবে, কোড ছুঁতে হবে না।"
- **এখনো বাকি / সমস্যা:** R3–R6 (impact, plan, safety, execute, verify) এখনো নেই; lifecycle bar-এ ওগুলো "not built yet"। Fault/LLM reasoning adapter (R15) পরে। `/config/slo` read-only — UI থেকে config বদলানো যায় না (ইচ্ছাকৃত)। Frontend-এ scenario URL-এ সেভ হয় না; reload করলে আবার A ডিফল্ট। মোবাইলে layout কাজ করে, কিন্তু projector-এর জন্য ডিজাইন করা।

### 2026-12-04 16:35 (+06:00) — Frontend redesign: incident console (শুধু frontend/, API/backend অপরিবর্তিত)

- **কী করেছি:** Dashboard টা রিপোর্টের মতো পড়ানোর বদলে "ইনসিডেন্ট কনসোল" বানিয়েছি — উপরে এক বাক্যের হেডলাইন ("payments-api is failing 14.2% of requests, burning the error budget 142× too fast. Likely cause: maxConnections cut 200 → 20 on DestinationRule/ledger-service (commit a41f9c2 by farhana.akter, 01:55).")। তার নিচে কমপ্যাক্ট lifecycle bar (শুধু যে path কেউ গেছে; ভবিষ্যতের ধাপ faded), এক টাইম-অ্যাক্সিসে commit/merged/synced + incident window (cause স্পষ্টভাবে error-এর আগে), বড় monospace সংখ্যা (error rate, burn, budget used), burn-rate ladder visual bar (long/short burn বনাম threshold tick, "would page in about N min"), attribution panel (cause card + evidence chain metric→log→span + ruled out + missing evidence), আর নিচে collapsible exclusions টেবিল। সব লেখা sentence case, কোনো all-caps ছোট লেবেল নেই, সময় শুধু HH:MM (তারিখ একবার), কোনো raw Python dict নেই — labels গুলো chip।
- **কেন করেছি:** জাজ যেন ৫ সেকেন্ডে বুঝতে পারেন কী ভাঙল, কে কী বদলাল, কতটা খারাপ — এটাই target। Headline পুরোটাই API ফিল্ড থেকে বানানো (field, old→new, commit, author email, time), কোনো scenario লেখা কোডে বসানো নেই; judge fixture নতুন seed-এ regenerate করলে banner নিজেই বদলে যাবে।
- **কোন ফাইল:**
  - `frontend/src/lib/format.js` — নতুন helper: clock/date, রেট ও গুণফলের ছোট-সংখ্যা formatting (< 0.01×), email→নাম, slug→বাক্য, আর `parseDetail` যা evidence-এর শেষে থাকা Python dict-কে chip-এ ভাঙে (eval ছাড়া)।
  - `frontend/src/components/IncidentBanner.jsx` — severity রং (burn ≥14.4 red, ≥1 amber, নাহলে green) + এক বাক্যের headline; NEEDS_REVIEW হলে "The cause is not proven… A human must review" লেখা।
  - `frontend/src/components/LifecycleBar.jsx` — কমপ্যাক্ট lifecycle bar, ভবিষ্যতের states faded।
  - `frontend/src/components/TimelineStrip.jsx` — এক time axis-এ change events ও incident window; cause না থাকলে ছোট mode।
  - `frontend/src/components/KeyNumbers.jsx` — তিনটা বড় সংখ্যা এক লাইনে।
  - `frontend/src/components/Ladder.jsx` — প্রতিটা tier-এর long/short burn বনাম threshold, state ("Firing" / "Would page in about…" / "Below threshold")।
  - `frontend/src/components/AttributionPanel.jsx` — cause card, evidence chain, ruled out, missing evidence।
  - `frontend/src/components/Exclusions.jsx` — ভাঁজ করা exclusions টেবিল।
  - `frontend/src/App.jsx` — একই data loading, নতুন layout; `?scenario=` URL param থেকে selection।
  - `frontend/index.html`, `frontend/src/index.css` — IBM Plex Sans/Mono ফন্ট, light palette (accent petrol-blue) Tailwind token।
- **কীভাবে চালাব / টেস্ট করব:**
  ```bash
  cd /Users/abdurrahmanmamun/Sentinal-Lab
  uvicorn backend.api.main:app --port 8000          # terminal 1
  cd frontend && npm run dev                        # terminal 2 → http://localhost:5173
  npm run build                                     # frontend
  .venv/bin/python -m pytest -q                     # backend: 77 passed, 10 skipped
  ```
- **জাজ জিজ্ঞেস করলে:** "উপরের বাক্যটাই পুরো ইনসিডেন্ট — কোডে লেখা নয়, প্রতিটা শব্দ API ফিল্ড থেকে আসে; তাই fixture বদলালেও মিথ্যা হয় না। তারপর ক্রমে দেখা যায় cause error-এর আগে, burn কত গুণ, ladder fire করেছে কি না, আর কোন evidence দিয়ে attribution হল। H-এর মতো case-এ cause বানানো হয় না — লাল বর্ডার আর missing evidence দেখানো হয়।"
- **এখনো বাকি / সমস্যা:** backend/API/tests কিছুই বদলানো হয়নি (নির্দেশ অনুযায়ী)। পুরোনো `SloPanel.jsx` আর import হয় না, ফাইলটা এখনো ডিস্কে আছে। Lifecycle-এর Attributing/Plan/Execute ধাপগুলো backend-এ এখনো বাস্তব নয়, তাই faded দেখানো হয়। Google Fonts ইন্টারনেট দরকার; না পেলে system font-এ পড়া যাবে।

### 2026-12-04 17:45 (+06:00) — রেফারেন্সের মতো dashboard design

- **কী করেছি:** দেওয়া dashboard ছবির মতো হালকা ধূসর sidebar, বড় গোলাকার সাদা workspace, orange accent, চারটি stat card, area chart, donut chart এবং নিচে table ও quick review সাজিয়েছি। Search, scenario selector, refresh, dark mode, sidebar collapse, alert filter/sort এবং evidence search কাজ করে। Incident headline, attribution, lifecycle, timeline ও exclusions এখনো দেখা যায়; dashboard-এর নিচে details খুললেই আগের তথ্য পাওয়া যাবে। Scenario URL-এ থাকে, তাই reload করলেও নির্বাচিত scenario থাকে।
- **কেন করেছি:** ব্যবহারকারীর দেওয়া visual reference-এর সঙ্গে frontend মিলিয়েছি, এবং R1/R2-এর আসল SLO ও attribution তথ্য দিয়েই design পূর্ণ করেছি। API-তে historical time series নেই, তাই area chart-এ আসল short/long alert-window burn তুলনা করা হয়েছে; বানানো historical trend দেখানো হয়নি। Donut-এ সফল request, user-visible failure এবং excluded request-এর আসল অনুপাত দেখায়।
- **কোন ফাইল:**
  - `frontend/src/App.jsx` — নতুন sidebar/content shell, refresh, scenario URL এবং page navigation।
  - `frontend/src/index.css` — reference অনুযায়ী light/dark palette, cards, charts, tables ও responsive layout।
  - `frontend/src/components/Icon.jsx` — reusable SVG icons।
  - `frontend/src/components/Sidebar.jsx` — branding, navigation, connection status, theme control ও collapse।
  - `frontend/src/components/TopBar.jsx` — welcome header, page search, notification navigation ও scenario selector।
  - `frontend/src/components/KpiRow.jsx` — API থেকে চারটি stat card ও evaluated burn-এর ছোট visuals।
  - `frontend/src/pages/OverviewPage.jsx` — interactive burn chart, request donut, alert table, searchable quick review ও incident details।
  - `frontend/src/components/ExclusionsPanel.jsx` — disclosure-এর accessible state ও ছোট পর্দায় table scrolling।
  - `frontend/src/pages/IncidentsPage.jsx` — ছোট পর্দায় table horizontal scrolling।
  - `frontend/src/pages/SloPage.jsx` — ছোট পর্দায় budget table horizontal scrolling।
  - `frontend/public/favicon.svg` — sidebar-এর সঙ্গে মিলিয়ে orange brand mark।
  - `frontend/index.html` — dashboard description metadata।
- **কীভাবে চালাব / টেস্ট করব:**
  ```bash
  cd /Users/abdurrahmanmamun/Sentinal-Lab
  .venv/bin/python -m uvicorn backend.api.main:app --reload --port 8000
  # আলাদা terminal:
  cd /Users/abdurrahmanmamun/Sentinal-Lab/frontend
  npm run dev
  # খুলুন: http://localhost:5173
  npm run build
  # repository root থেকে:
  .venv/bin/python -m pytest -q
  ```
  Production build পাস করেছে; backend test ফল 77 passed, 10 skipped। Local headless browser-এ A–H scenario-র error rate ও donut total API-এর সঙ্গে মিলেছে। Chart selector, keyboard focus, alert filter/sort, evidence search, page search, theme persistence, collapse/expand, scenario persistence, refresh, details এবং API failure/retry পরীক্ষা করা হয়েছে; কোনো JavaScript page error পাওয়া যায়নি। পাঁচটি page 320/390/768/1024/1200/1440px viewport-এ page-এর বাইরে horizontal overflow ছাড়া চলে। Light, dark ও mobile screenshot দেখে layout যাচাই করেছি। Browser smoke script এবং screenshots `/tmp/sentinal-dashboard-qa/`-এ রাখা আছে; script চালাতে `node /tmp/sentinal-dashboard-qa/smoke.mjs`।
- **জাজ জিজ্ঞেস করলে:** “ছবির মতো পরিচ্ছন্ন dashboard, কিন্তু প্রতিটি মূল সংখ্যা API থেকে আসে। Chart-এ window comparison স্পষ্ট লেখা আছে, আর evidence না থাকলে review status-ই দেখানো হয়।”
- **এখনো বাকি / সমস্যা:** Remediation, agent activity ও audit history আগের মতো disabled/soon; সেগুলোর backend workflow এই design task-এর মধ্যে যোগ করা হয়নি। Backend/API বা problem pack বদলানো হয়নি। Google Fonts না এলে system font ব্যবহৃত হবে।

### 2026-12-04 18:22 (+06:00) — Desktop dashboard এক screen-এ রাখা ও বাইরের gap কমানো

- **কী করেছি:** Workspace-এর বাইরের gap ৮px করেছি এবং আগের maximum width সরিয়েছি, তাই screen-এর দুই পাশের জায়গা বেশি ব্যবহার হয়। Desktop-এ browser-এর height অনুযায়ী header, stat cards, charts এবং নিচের panels ছোট-বড় হয়; 1280×677 viewport-এ পুরো মূল dashboard scroll ছাড়াই দেখা যায়। Incident details ও exclusion controls পাশাপাশি রেখেছি; ছোট height-এ donut-এর পাশে legend দেখায়।
- **কেন করেছি:** ব্যবহারকারী চেয়েছেন container নিচে চলে না যাক এবং পাশের border-এর gap কম থাকুক। R1/R2-এর তথ্য কেটে বা লুকিয়ে scroll বন্ধ না করে layout-এর spacing ও panel size কমিয়েছি।
- **কোন ফাইল:**
  - `frontend/src/index.css` — ৮px outer gap, viewport অনুযায়ী desktop height, compact header/cards/charts/table এবং ছোট height-এর অতিরিক্ত spacing rules।
  - `frontend/src/App.jsx` — overview-এর নিজস্ব layout class।
  - `frontend/src/pages/OverviewPage.jsx` — নিচের দুইটি details control-এর shared layout container।
- **কীভাবে চালাব / টেস্ট করব:**
  ```bash
  cd /Users/abdurrahmanmamun/Sentinal-Lab/frontend
  npm run dev
  npm run build
  # local browser checks:
  node /tmp/sentinal-dashboard-qa/compact.mjs
  node /tmp/sentinal-dashboard-qa/smoke.mjs
  ```
  খুলুন `http://localhost:5173/?scenario=H`। Browser-এ 1100×600, 1366×600, 1280×677, 1440×750, 1536×864 ও 1920×1080-এ document, dashboard content, charts এবং table-এ vertical overflow নেই; সব alert row দেখা যায়। Production build পাস করেছে।
- **জাজ জিজ্ঞেস করলে:** “Desktop dashboard browser-এর available height ব্যবহার করে, তাই মূল overview এক screen-এ থাকে; incident details খুললে অতিরিক্ত তথ্য স্বাভাবিকভাবে scroll করে দেখা যায়।”
- **এখনো বাকি / সমস্যা:** Mobile ও ছোট tablet-এ পড়ার সুবিধার জন্য আগের মতো vertical scrolling আছে। Desktop-এ details ইচ্ছা করে খুললে এবং অন্য বিস্তারিত page-এ অতিরিক্ত content থাকলে workspace-এর ভেতরে scrolling হয়।

### 2026-12-04 22:15 (+06:00) — Page estimate, canary health ও shed rate

- **কী করেছি:** Alert windows table-এর "Page estimate" কলাম এখন সত্যিকারের হিসাব দেখায়। এখনকার burn rate একইভাবে চলতে থাকলে কোন tier কত মিনিট পরে page করবে সেটি সূত্র দিয়ে বের করা হয়: `T = threshold × long_window_minutes ÷ B`, তারপর `remaining = T − observed`। B বা short-window burn threshold-এর নিচে থাকলে লেখা আসে "Will not page at the current rate"। Scenario A-তে ফল 2, 11, 26, 26 মিনিট — মিলেছে। Scenario B-তে একটি "Canary health" card যোগ হয়েছে (canary requests, failures, failure rate, stable failure rate এবং একটি বাক্য)। Scenario C-তে mesh rate limit-এ আটকানো request-এর shed rate user-visible error rate-এর পাশে দেখায়। দুই card-ই শুধু সংখ্যা শূন্যের বেশি হলে দেখা যায়। Header-এ "Welcome back, operator!" এর বদলে incident-এর নিজের এক-লাইন summary বসেছে, আর logo-র নিচের "OPS AI" এখন normal case-এ।
- **কেন করেছি:** R1-এর alert window ব্যাখ্যা স্পষ্ট করতে (page estimate) এবং Statement Section 17 erratum 9 অনুযায়ী — canary ও rate-limited request বাদ দেওয়া হলেও সেগুলো আসল user failure, তাই আলাদা করে দেখানো দরকার। সব সংখ্যা fixture থেকে হিসাব করা, কোনো scenario নাম hard-code করা নেই, তাই judge অন্য seed দিলেও কাজ করবে।
- **কোন ফাইল:**
  - `backend/core/sli.py` — `page_estimate()` সূত্র ও `evaluate_tiers()`-এ যোগ; `page_estimate_text` field।
  - `backend/core/rollout.py` — নতুন; canary health ও shed rate হিসাব (শুধু request observation থেকে)।
  - `backend/api/serialize.py` — response-এ শুধু নতুন field যোগ: `page_estimate_text`, `canary`, `shed`।
  - `backend/api/main.py` — fixture context ও config revisions evaluate-এ পাঠানো।
  - `backend/cli.py` — ল্যাডার নোটে নতুন estimate text।
  - `frontend/src/components/CanaryCard.jsx`, `frontend/src/components/ShedRateCard.jsx` — নতুন দুটি card।
  - `frontend/src/pages/OverviewPage.jsx` — card দুটি বসানো ও Page estimate কলাম।
  - `frontend/src/components/TopBar.jsx` — data থেকে বানানো incident summary।
  - `frontend/src/index.css` — card-এর style এবং tall-viewport grid row সংখ্যা ঠিক করা।
  - `tests/test_page_estimate.py` — নতুন; সূত্র, A-র 2/11/26/26, B-র canary, C-র shed।
  - `tests/test_api.py`, `tests/test_cli.py` — পুরনো সূত্রের প্রত্যাশা নতুন মানে বদলানো।
- **কীভাবে চালাব / টেস্ট করব:**
  ```bash
  .venv/bin/python -m pytest -q          # 83 passed, 10 skipped
  cd frontend && npm run build           # সফল
  .venv/bin/uvicorn backend.api.main:app --port 8000
  cd frontend && npm run dev             # http://localhost:5173/?scenario=B
  ```
  Browser-এ A–H সব scenario, SLO/Incidents/Service map/Evidence page এবং dark mode দেখা হয়েছে; সব পুরনো panel আগের মতোই আছে।
- **জাজ জিজ্ঞেস করলে:** "Alert window শুধু জ্বলে না — এখনকার হার চললে কত মিনিটে page হবে সেটাও দেখাই। আর canary ও rate-limit-এ আটকানো request user-visible SLO থেকে বাদ গেলেও আলাদা করে রিপোর্ট করি, কারণ সেগুলোও আসল user failure।"
- **এখনো বাকি / সমস্যা:** Page estimate ধরে নেয় এখনকার burn rate অপরিবর্তিত থাকবে; traffic বদলালে সংখ্যা বদলাবে। Canary card-এ version fixture-এর config revision থেকে আসে, তাই revision না থাকলে version খালি থাকে।

### 2026-12-04 22:34 (+06:00) — UI review: overlap, mobile clipping ও evidence flow ঠিক করা

- **কী করেছি:** Dashboard-এর সব scenario এবং mobile/detail pages দেখে UI সমস্যা ঠিক করেছি। B/C-তে অতিরিক্ত canary/shed card-এর কারণে charts চাপা পড়ছিল; এখন তাদের গুরুত্বপূর্ণ status নিচের compact expandable control-এ থাকে এবং খুললে সম্পূর্ণ card দেখা যায়। Header-এর লম্বা লেখা, attribution/evidence-এর লম্বা field, mobile evidence tabs ও service-map labels আর কেটে যায় না। ছোট error rate সব জায়গায় যথাযথ precision-এ দেখায় এবং 1×-এর নিচের burn-এর chart scale মানের সঙ্গে বদলায়।
- **কেন করেছি:** R1/R2-এর আসল তথ্য দৃশ্যমান রেখেই আগের এক-screen desktop design ধরে রাখতে হয়েছে। Quick review থেকে evidence খুললে type/search হারিয়ে যাচ্ছিল; এখন একই filter নিয়ে explorer খোলে এবং clear করার পর পুরোনো filter ফিরে আসে না। Service map-এ ledger edge সব scenario-তেই লাল ছিল; এখন attribution-এর সঙ্গে সংশ্লিষ্ট node/edge highlight হয় এবং static map-কে reference topology বলা হয়। Unknown scenario-র 404-কে backend offline বলা হচ্ছিল; এখন সঠিক error ও recovery দেখায়।
- **কোন ফাইল:**
  - `frontend/src/App.jsx` — shared evidence filter state, scenario error handling এবং loading-এর সময় পুরোনো summary না দেখানো।
  - `frontend/src/api.js` — HTTP status error-এর সঙ্গে রাখা, যাতে 404 ও connection failure আলাদা হয়।
  - `frontend/src/components/TopBar.jsx` — consistent error-rate precision, unavailable scenario option ও search dropdown dismissal।
  - `frontend/src/pages/OverviewPage.jsx` — compact scenario context, small-burn chart scaling, tooltip placement, stable tier colors, concise page estimate এবং evidence filter handoff।
  - `frontend/src/components/EvidencePage.jsx` — shared search/type filters, clear filters, record counts, extra fields disclosure ও সঠিক theme-based badge background।
  - `frontend/src/pages/EvidencePageRoute.jsx` — explorer-এর filter props।
  - `frontend/src/components/AttributionPanel.jsx` — mobile-friendly header ও cause/evidence text wrapping।
  - `frontend/src/components/ServiceMap.jsx` — readable scrollable SVG, attributed service centering এবং evidence অনুযায়ী highlight।
  - `frontend/src/pages/ServiceMapPage.jsx` — map-এ বর্তমান SLO data পাঠানো।
  - `frontend/src/components/Sidebar.jsx` — collapsed/mobile icon navigation-এর explicit accessible labels।
  - `frontend/src/components/IncidentHeadline.jsx` — narrow screen-এ badges wrap করা।
  - `frontend/src/components/LadderTable.jsx` — table heading wrap এবং unused imports সরানো।
  - `frontend/src/pages/IncidentsPage.jsx` — heading ও helper text wrap।
  - `frontend/src/pages/SloPage.jsx` — unused import সরানো।
  - `frontend/src/index.css` — header sizing, text/chip wrapping, mobile tabs, scenario controls ও table column layout।
- **কীভাবে চালাব / টেস্ট করব:**
  ```bash
  cd /Users/abdurrahmanmamun/Sentinal-Lab/frontend
  npm run dev
  npm run build
  cd /Users/abdurrahmanmamun/Sentinal-Lab
  .venv/bin/python -m pytest -q
  node /tmp/sentinal-dashboard-qa/fixes.mjs
  ```
  খুলুন `http://localhost:5173/?scenario=B` বা `?scenario=C`। Production build পাস করেছে; backend ফল 83 passed, 10 skipped। Local headless browser-এ A–H সব scenario 1280×677, 1100×600 ও 1440×750-এ page/main scroll, panel overlap বা clipped content ছাড়া যাচাই হয়েছে। Mobile pages 320/390/768px-এ যাচাই করেছি। Canary/shed expansion, error-rate precision, ছোট burn-এর axis, evidence filter handoff/clear/navigation, dark badges, global search click এবং unknown scenario recovery পাস করেছে; JavaScript page error নেই। QA scripts ও screenshots `/tmp/sentinal-dashboard-qa/`-এ আছে।
- **জাজ জিজ্ঞেস করলে:** “ছোট screen বা আলাদা scenario-তে তথ্য চাপা পড়ে না; অতিরিক্ত context খুলে দেখা যায়, আর dashboard-এর মূল চারটি panel সব সময় আলাদা ও দৃশ্যমান থাকে। Evidence search/filter অন্য page-এ গেলেও ধারাবাহিক থাকে।”
- **এখনো বাকি / সমস্যা:** Service map একটি reference topology; live service discovery যোগ করা হয়নি। ছোট mobile screen-এ graph ও চওড়া evidence table পড়ার সুবিধার জন্য horizontal scrolling থাকে। Remediation/agent/audit modules আগের মতোই আসেনি। Backend বা problem pack এই task-এ বদলানো হয়নি।

### 2026-12-04 — R3/R4 backend checkpoint 1: impact ও নিরাপদ recovery plan

- **কী করেছি:** `/scenarios/{id}/impact` ও `/scenarios/{id}/incident` যোগ করেছি। Edge path-এর observed route অনুযায়ী impact, retry amplification ও severity দেখায়। Config থেকে সাত ধাপের recovery ladder ও আলাদা human-recency, emergency, self-heal, idempotency, blast-radius এবং approval guard চলে; refusal-এর evidence থাকে।
- **কেন করেছি:** R3-তে retry-কে আবার user-visible failure হিসেবে charge না করা এবং R4-তে সঠিক target ও safety ব্যাখ্যা দেখানো দরকার। F-এর principal ও ২২ মিনিট, emergency message এবং G-এর controller fixture থেকে আসে; কোনো scenario answer কোডে বসানো হয়নি।
- **কোন ফাইল:** `backend/core/impact.py`, `planning.py`, `safety.py`, `recovery_config.py` — domain logic; `backend/adapters/recovery_loader.py`, `scenario_analysis.py` — config ও analysis composition; `backend/api/main.py` — দুটি additive GET endpoint; `config/agent.yaml` — ladder/threshold/limits; `tests/test_impact_planning.py` — contract ও scenario checks।
- **কীভাবে চালাব / টেস্ট করব:** `.venv/bin/python -m pytest -q` → 91 passed, 10 skipped। `.venv/bin/python -m uvicorn backend.api.main:app --port 8000`; `curl http://localhost:8000/scenarios/F/incident`।
- **জাজ জিজ্ঞেস করলে:** “প্রথমে মাপি কোন user journey ভাঙল; তারপর যত কম পরিবর্তন সম্ভব সেই ক্রমে plan দিই। Human, emergency ও controller conflict-এর evidence বাদ যায় না।”
- **এখনো বাকি / সমস্যা:** এটি প্রথম checkpoint; incident cache এখনো memory-তে। পরের ধাপে SQLite/state/history, তারপর execution/verification ও H escalation আসবে। Frontend বদলানো হয়নি।

### 2026-12-04 — R3–R6 backend checkpoint 2: SQLite, lifecycle ও history

- **কী করেছি:** Incident/action projections ও append-only history SQLite-এ রাখছি; database path config-এ আছে। State pattern দিয়ে lifecycle transition নিয়ন্ত্রণ করা হয়েছে। Invalid transition-এর চেষ্টা state না বদলিয়েই audit-এ থাকে; verification ও human closure ছাড়া RESOLVED হওয়া বন্ধ। `create_app(database_path=...)`, incident GET ও history GET যোগ হয়েছে।
- **কেন করেছি:** R5/R6-এর execution ও verification-এর আগে restart-safe state এবং transactional history দরকার। SQL adapter core-এর বাইরে, আর command savepoint থাকায় পরের ধাপে failed command-এর partial effect rollback করা যাবে কিন্তু refusal হারাবে না।
- **কোন ফাইল:** `backend/core/lifecycle.py`, `incidents.py` — state/command orchestration; `backend/ports/incident.py` — store/clock/remediation ports; `backend/adapters/sqlite_store.py`, `clock.py` — persistence ও UTC audit clock; `backend/api/main.py` — app factory ও additive reads; `tests/test_incident_persistence.py` — restart, history ও state tests।
- **কীভাবে চালাব / টেস্ট করব:** `.venv/bin/python -m pytest -q` → 95 passed, 10 skipped। GET `/scenarios/A/incident`, তারপর response-এর incident_id দিয়ে GET `/incidents/{id}/history`। Database `backend/data/demo.db`; এটি gitignored runtime data।
- **জাজ জিজ্ঞেস করলে:** “App restart হলেও একই incident ও একই action ID ফেরত আসে। Refused transition-ও history-তে পাওয়া যায়; কোনো ভুল transition snapshot-এ ঢোকে না।”
- **এখনো বাকি / সমস্যা:** Approve/execute/verify/close পরের checkpoint-এ; H-এর আগের remediation import ও reset শেষ ধাপে। Frontend ছোঁয়া হয়নি।

### 2026-12-04 — R3–R6 backend checkpoint 3: approve, execute, verify ও human close

- **কী করেছি:** Contract অনুযায়ী approve/reject/execute/verify/close endpoints যোগ করেছি। Simulated cluster নিজের persisted field store-এ change প্রয়োগ করে এবং সেখানকার value দেখে cause removed ও symptom resolved আলাদা মাপে। Verified recovery-র পরও human closure ছাড়া RESOLVED হয় না; closure-এ user-visible budget consumption লেখা হয়।
- **কেন করেছি:** R5-তে approval, replay ও partial failure নিরাপদ হতে হবে এবং R6-তে HTTP success-কে recovery বলা যাবে না। একই key-র concurrent request-এ একটি effect হয়; command savepoint rollback করলে refusal event থেকে যায়। সাম্প্রতিক human/emergency change স্বয়ংক্রিয়ভাবে revert হয় না এবং GitOps refusal human approval দিয়েও override হয় না।
- **কোন ফাইল:** `backend/core/commands.py`, `incidents.py`, `planning.py` — command, decisions ও verification lifecycle; `backend/adapters/simulated_cluster.py` — simulated effects/observation/compensation; `backend/adapters/sqlite_store.py`, `backend/ports/incident.py` — transactional boundaries ও port contracts; `backend/api/main.py` — exact POST routes ও validated request models; `tests/test_execution_verification.py` — end-to-end, replay, concurrency, crash, refusal এবং restart tests।
- **কীভাবে চালাব / টেস্ট করব:** `.venv/bin/python -m pytest -q` → 104 passed, 10 skipped। A incident GET করে roll_back action-এর approve ও execute POST, তারপর verify, শেষে actor/role/note দিয়ে close POST। Execute body: `{"idempotency_key":"demo-a"}`। Human body: `{"actor":"demo-operator","role":"operator","note":"Evidence reviewed"}`।
- **জাজ জিজ্ঞেস করলে:** “Execution successful হলেও indicator না ফিরলে incident বন্ধ হয় না। একই request replay বা adapter crash-এ effect দ্বিগুণ হয় না; database ও audit একই transaction-এ থাকে।”
- **এখনো বাকি / সমস্যা:** H-এর পূর্বের ব্যর্থ rollback import এবং `/demo/reset` পরের checkpoint-এ। সব action simulated; বাস্তব cluster বদলানো হয় না। Frontend অপরিবর্তিত।

### 2026-12-04 23:14 (+06:00) — R3–R6 backend সম্পূর্ণ: H escalation, reset ও API demo

- **কী করেছি:** Backend-only R3/R4 impact-plan এবং R5/R6 approve-execute-verify-close pipeline সম্পূর্ণ করেছি। H-তে fixture-এর আগের rollback evidence import হয়; সেটি আবার execute না করেই VERIFYING অবস্থায় যায় এবং verify করলে invalid restored value-এর কারণে একবারেই ESCALATED হয়। Demo reset একটি transaction-এ store মুছে সব scenario নতুন incident/action IDs ও initial history দিয়ে reseed করে। API-তে নতুন fields ও endpoints additive; frontend বদলানো হয়নি।
- **কেন করেছি:** Failed remediation-কে successful recovery বলা বা infinite retry করা R6-এর বিরুদ্ধে। আগের attempt-কে attribution claim বানানো হয়নি: H-এর R2 এখনো NEEDS_REVIEW, আর evidence bundle-এ সেই অনিশ্চয়তা ও verification ফল থাকে। SQLite transaction, command savepoint, effect precondition ও unique idempotency key দিয়ে duplicate/partial effect আটকানো হয়েছে; refusal-এর guard evidence-ও history-তে থাকে।
- **কোন ফাইল:**
  - `config/agent.yaml` — recovery ladder, approval roles, safety limits, SQLite path, mechanism validity, simulated baseline ও verification attempt limit।
  - `backend/core/impact.py` — edge-path scope, retry amplification ও config threshold-সহ severity।
  - `backend/core/planning.py` — evidence-derived target, ordered action classifications, suspicious previous value/history এবং allowed actions।
  - `backend/core/safety.py` — আলাদা ছয়টি guard ও ordered findings।
  - `backend/core/recovery_config.py` — policy parsing; verification attempt default 1।
  - `backend/core/lifecycle.py` — State pattern; guarded RESOLVED ও historical-attempt review path।
  - `backend/core/commands.py` — command precondition, execute ও compensating undo।
  - `backend/core/incidents.py` — create/read, approvals, execution, verification, closure, escalation, historical import ও reset orchestration।
  - `backend/ports/incident.py` — persistence/clock/remediation interfaces।
  - `backend/adapters/sqlite_store.py` — atomic incident/action/history/effect persistence ও demo-only reset।
  - `backend/adapters/simulated_cluster.py` — নিজের field store-এ simulated changes এবং cause/symptom-এর স্বাধীন observation।
  - `backend/adapters/clock.py` — UTC audit timestamps।
  - `backend/adapters/recovery_loader.py` — YAML policy loader।
  - `backend/adapters/scenario_analysis.py` — পুরোনো R1/R2 পুনর্ব্যবহার করে scoped incident analysis।
  - `backend/api/main.py` — exact contract routes, aliases, validation, app factory ও সঠিক error body; পুরোনো routes বজায় আছে।
  - `backend/api/RECOVERY_API.md` — field types, API usage, simulation boundary এবং A/F/G/H demo guide।
  - `tests/test_impact_planning.py`, `tests/test_incident_persistence.py`, `tests/test_execution_verification.py` — impact, guards, restart, lifecycle, concurrent replay, failed command rollback, stale target ও independent verification tests।
  - `tests/test_escalation_reset.py`, `tests/test_safety_guards.py`, `tests/test_backend_architecture.py` — H/reset, প্রতিটি guard ও framework-free core checks।
  - `tests/smoke_recovery_api.py` — running server-এ actual curl calls দিয়ে A/F/G/H smoke test; IDs response থেকেই নেওয়া হয়।
- **কীভাবে চালাব / টেস্ট করব:**
  ```bash
  cd /Users/abdurrahmanmamun/Sentinal-Lab
  .venv/bin/python -m uvicorn backend.api.main:app --reload --port 8000
  # আলাদা terminal:
  .venv/bin/python -m pytest -q
  .venv/bin/python tests/smoke_recovery_api.py --reset --reset-after
  ```
  Final suite: **116 passed, 10 skipped**। Curl smoke-এ A RESOLVED এবং budget_consumed 0.016435185..., F AWAITING_APPROVAL ও age 22 minutes, G ESCALATED/self-heal refusal, H ESCALATED ও observed error rate 0.6568 মিলেছে। Demo store আবার fresh করে রাখা হয়েছে; running backend :8000-এ নতুন API আছে। নতুন app instance দিয়ে একই database পড়লে closure, verification, action IDs, execution keys ও history অক্ষত থাকে। Concurrent duplicate execution একবার effect ও আলাদা replay event লেখে।
- **জাজ জিজ্ঞেস করলে — ২ মিনিটের demo:**
  1. **প্রথম ৬০ সেকেন্ড, A:** GET `/scenarios/A/impact`-এ user-visible rate, burn ও page threshold দেখান। GET `/scenarios/A/incident` থেকে `roll_back` action নিন: প্রথমে HELD_FOR_APPROVAL। `{actor, role:"operator", note}` দিয়ে action approve, তারপর `{idempotency_key}` দিয়ে execute করুন। একই key আবার পাঠিয়ে `replayed` দেখান। POST verify-তে cause_removed ও symptom_resolved true, কিন্তু status এখনো VERIFYING। Human close দিলে RESOLVED ও consumed budget; history-তে সব ধাপ থাকে।
  2. **পরের ২০ সেকেন্ড, F:** rollback evidence-এ principal, 22 minutes ও EMERGENCY- match দেখান; approval ছাড়া execute 409 এবং refusal history দেখান।
  3. **পরের ২০ সেকেন্ড, G:** REFUSED ও named self-healing controller দেখান। “Out-of-band fix controller মুছে দেবে; তাই escalate করে Git revert PR recommend করছি।”
  4. **শেষ ২০ সেকেন্ড, H:** prior_remediation-এর restored 0 ও NEEDS_REVIEW attribution দেখান। Verify দিলে failed recovery-সহ ESCALATED; history ও `/health` এখনো readable। আবার verify দিলে আর recovery loop চলে না। চাইলে উপরের curl smoke script একই sequence স্বয়ংক্রিয়ভাবে দেখায়।
- **এখনো বাকি / সমস্যা:** এটি স্পষ্টভাবে simulated remediation; live Kubernetes/Git PR execution বা production authentication এখানে যোগ করা হয়নি। Actor/role caller-supplied demo identity, তবে approval roles code দিয়ে যাচাই হয়। R7–R17/LLM adapter এই task-এর scope নয়; আগের skipped tests অপরিবর্তিত আছে। সাধারণ command কখনো history মুছে না; কেবল স্পষ্ট `/demo/reset` operation demo history reset করে। Frontend ও problem pack অপরিবর্তিত।

### 2026-12-05 — R10, R14, R17 implementation

- **কী করেছি:** তিনটি নতুন feature যোগ করা হয়েছে। R10: attribution API response-এ এখন `change_sources` (git/gitops/k8s/feature-flag লেবেল) এবং `ranked_candidates` list আসে, প্রতিটি candidate-এর `rank` ও `mechanism_match` score সহ। R14: নতুন `POST /incidents/{id}/post-incident-review` endpoint যোগ হয়েছে যেটি Claude API দিয়ে structured PIR (post-incident review) তৈরি করে। R17: `nginx/nginx.conf` তৈরি হয়েছে — দুটি uvicorn instance (port 8001, 8002) nginx-এর পেছনে load balance করে port 8000-এ; nginx না থাকলে single backend চলে।

- **কেন করেছি:** R10 মানে 4-source change event ingestion এবং candidate ranking দেখানো। R14 মানে LLM-generated post-incident review। R17 মানে multi-instance API behind a load balancer। তিনটিই Part II-এর requirement এবং parallel-এ implement করা সম্ভব ছিল কারণ এদের মধ্যে কোনো dependency নেই।

- **কোন ফাইল:**
  - `backend/api/serialize.py` — `_change_source()` helper, `_candidate_view()` helper, `serialize_attribution()` এ নতুন `change_sources` ও `ranked_candidates` field
  - `backend/api/main.py` — নতুন `POST /incidents/{id}/post-incident-review` endpoint (R14), model `ANTHROPIC_MODEL` env var থেকে পড়া হয়
  - `nginx/nginx.conf` — R17 load balancer config (port 8000 → 8001, 8002)
  - `run.sh` — nginx available থাকলে দুটি uvicorn instance চালু করে nginx দিয়ে; না থাকলে single instance

- **কীভাবে চালাব / টেস্ট করব:**
  ```
  ./run.sh
  # R10 test:
  curl localhost:8000/scenarios/A/attribution | python3 -m json.tool | grep -A5 change_sources
  # R14 test (ANTHROPIC_API_KEY লাগবে):
  export ANTHROPIC_API_KEY=sk-ant-...
  curl -s localhost:8000/scenarios/A/incident   # incident_id পাও
  curl -X POST localhost:8000/incidents/<id>/post-incident-review
  # Tests:
  .venv/bin/python -m pytest -q   # 116 passed, 10 skipped
  ```

- **জাজ জিজ্ঞেস করলে:** "R10-এ attribution response-এ এখন `change_sources` (কোন source থেকে change এলো) এবং `ranked_candidates` (সব candidate score সহ) আসে। R14-এ incident history দিয়ে Claude API থেকে structured PIR generate হয়। R17-এ nginx দুটি backend instance-এ traffic distribute করে।"

- **এখনো বাকি / সমস্যা:** nginx system-এ installed না থাকলে R17 single-instance mode-এ চলে। R14-এ ANTHROPIC_API_KEY না থাকলে এখন 503 নয়, rules-based fallback PIR returns (14C)। R10-এ fixture-এ `repository` field থেকে source detect হয়; real Kubernetes audit log বা feature flag source আলাদা adapter নেই।

---

### 2026-12-05 — Section 14B/14C/14D stretch scope: observability, graceful degradation, evidence labels

- **কী করেছি:** তিনটি stretch scope feature implement করা হয়েছে। (১) **14C graceful degradation**: PIR endpoint-এ `ANTHROPIC_API_KEY` না থাকলে বা Claude API unavailable হলে আর 503 error ফেরে না — structured rules-based fallback PIR return হয় যেখানে `degraded: true` এবং কারণ উল্লেখ থাকে। (২) **14B live observability**: নতুন `GET /platform/status` endpoint যোগ হয়েছে যেটা platform-এর নিজের metrics দেয় — incident counts (by status), action success/failure/pending counts, audit event count, সব scenario-র burn rate ও budget remaining, এবং ৩টি alert definition (BudgetExhausted, FastBurn, SlowBurn)। (৩) **14D evidence quality**: attribution endpoint-এর `evidence` array-তে এখন প্রতিটি item-এ `evidence_quality` field আছে — observation/metric type হলে `"measured"`, বাকিগুলো `"implemented"`।

- **কেন করেছি:** Problem statement-এর Section 14-এ এই তিনটি stretch item explicitly listed: 14B-তে "live dashboard (burn rate, budget, action counts, alert definitions)", 14C-তে "fail-closed mode (graceful degradation when Claude API unavailable)", 14D-তে "evidence quality labeling"। আগে PIR endpoint 503 দিত — এটা production-এ unacceptable কারণ judge environment-এ API key নাও থাকতে পারে।

- **কোন ফাইল:**
  - `backend/api/main.py` — `_rules_based_pir()` helper function যোগ, PIR endpoint এখন graceful fallback করে, নতুন `GET /platform/status` endpoint যোগ
  - `backend/api/serialize.py` — attribution evidence-এ `evidence_quality` field যোগ

- **কীভাবে চালাব / টেস্ট করব:**
  ```
  # সব test চালাও
  .venv/bin/pytest -q

  # Platform status দেখো (backend চললে)
  curl http://localhost:8000/platform/status

  # PIR test করো (API key ছাড়াও কাজ করবে)
  curl -X POST http://localhost:8000/incidents/<id>/post-incident-review
  ```

- **জাজ জিজ্ঞেস করলে:** "`GET /platform/status` endpoint platform-এর নিজের health দেখায় — incident counts, action outcomes, burn rates, 3 alert definitions। PIR endpoint-এ Claude API unavailable হলেও `degraded: true` সহ একটি structured rules-based review return হয়, 503 নয়। Attribution evidence-এ এখন `evidence_quality` label আছে।"

- **এখনো বাকি / সমস্যা:** `evidence_quality` label শুধু `kind` field থেকে heuristic — real fixture-এ measurement source আলাদাভাবে tracked নয়। 14D-এর fault injection ও concurrency replay integrity tests লেখা হয়নি। OpenTelemetry collector (optional extension) implement হয়নি।

---

### 2026-12-05 — Section 14D সম্পূর্ণ: Rules of Evidence endpoint ও concurrency integrity

- **কী করেছি:** 14D-এর তিনটি requirement পূরণ করা হয়েছে। (১) **Rules of Evidence**: `config/evidence.yaml` ফাইলে সব test claim structured format-এ document করা হয়েছে — environment, workload, test steps, expected result, observed result, limitations, frozen commit, seed, এবং প্রতিটি claim-এ label (implemented/simulated/measured/proposed)। (২) **GET /evidence/rules endpoint**: YAML ফাইলটা সরাসরি API-এ expose করা হয়েছে যাতে judge demo-তে দেখতে পারেন। (৩) **Concurrency/replay integrity**: আগেই `test_same_key_concurrent_replay_has_one_effect_and_audit` test ছিল যেটা same idempotency key দিয়ে দুটি concurrent request-এ একটিমাত্র effect এবং দুটি audit record হওয়া verify করে — 14D-এর exact requirement।

- **কেন করেছি:** Problem statement page 31-এ 14D-এ explicitly বলা আছে "One Rules of evidence section is enough" — environment, workload, test steps, expected/observed result, logs/metrics, limitations সহ। Label each result implemented/simulated/measured/proposed। এই document ছাড়া judge বুঝতে পারতেন না কোনটা real measurement আর কোনটা simulated।

- **কোন ফাইল:**
  - `config/evidence.yaml` — নতুন ফাইল: সব 9টি test claim structured format-এ, label সহ
  - `backend/api/main.py` — `EVIDENCE_PATH` constant এবং `GET /evidence/rules` endpoint যোগ

- **কীভাবে চালাব / টেস্ট করব:**

  ```bash
  .venv/bin/pytest -q
  curl http://localhost:8000/evidence/rules
  ```

- **জাজ জিজ্ঞেস করলে:** "`GET /evidence/rules` endpoint-এ সব test claim label সহ দেখা যায় — কোনটা measured (automated test-এ PASS), কোনটা simulated (simulated cluster), কোনটা implemented (code inspection)। Concurrency test আলাদা file-এ আছে এবং সেটা same key-এ exactly 1 effect এবং 2 audit record assert করে।"

- **এখনো বাকি / সমস্যা:** OpenTelemetry collector (optional extension) implement হয়নি। Evidence label heuristic (kind field থেকে) — real fixture-এ measurement source আলাদাভাবে tracked নেই।

---

### 2026-12-05 — Prometheus metrics, OpenTelemetry tracing, Grafana dashboard, GitOps adapter

- **কী করেছি:** তিনটি optional extension implement করা হয়েছে। (১) **Real Prometheus + Grafana stack**: `backend/adapters/telemetry.py`-তে Prometheus metrics (request count, latency histogram, incident gauge, burn rate gauge, budget remaining gauge) এবং OpenTelemetry tracer setup। `GET /metrics` endpoint Prometheus scrape করতে পারবে। `prometheus/prometheus.yml` scrape config এবং `grafana/provisioning/` datasource + dashboard JSON তৈরি করা হয়েছে। (২) **Distributed tracing**: `create_app`-এ HTTP middleware যোগ — প্রতিটি request-এ OTel span তৈরি হয়, method/path/status attribute সহ। Console exporter দিয়ে trace output দেয়। (৩) **GitOps integration**: `backend/adapters/gitops_adapter.py` — `config/` directory-র git history থেকে desired-state change events পড়ে। `GET /gitops/changes` endpoint এই events expose করে।

- **কেন করেছি:** Statement page 32-এর optional extensions-এ explicitly "A real Grafana and Prometheus stack reading the team's own metrics" এবং "Distributed tracing across the platform's own components" আছে। GitOps integration-এও বলা আছে "if the team already has one running" — আমাদের config/ directory git-tracked, তাই git history-ই desired-state store।

- **কোন ফাইল:**
  - `backend/adapters/telemetry.py` — নতুন: Prometheus registry, counters/gauges, OTel tracer
  - `backend/adapters/gitops_adapter.py` — নতুন: git history থেকে config change events
  - `backend/api/main.py` — `/metrics` endpoint, `/gitops/changes` endpoint, telemetry middleware, Prometheus export
  - `requirements.txt` — prometheus-client, opentelemetry-api, opentelemetry-sdk, opentelemetry-instrumentation-fastapi যোগ
  - `prometheus/prometheus.yml` — নতুন: Prometheus scrape config
  - `grafana/provisioning/datasources/prometheus.yaml` — নতুন: Grafana datasource
  - `grafana/provisioning/dashboards/provider.yaml` — নতুন: Grafana dashboard provider
  - `grafana/provisioning/dashboards/cha-bagan.json` — নতুন: HTTP rate, latency, incident status, burn rate, budget dashboard

- **কীভাবে চালাব / টেস্ট করব:**

  ```bash
  .venv/bin/pytest -q
  # Prometheus চালাও (installed থাকলে)
  prometheus --config.file=prometheus/prometheus.yml
  # Grafana চালাও (installed থাকলে)
  grafana-server --homepath /usr/share/grafana --config grafana/grafana.ini
  # GitOps changes দেখো
  curl http://localhost:8000/gitops/changes
  # Prometheus metrics দেখো
  curl http://localhost:8000/metrics
  ```

- **জাজ জিজ্ঞেস করলে:** "Platform-এর নিজের HTTP request rate, latency, incident counts, burn rate সব Prometheus-এ expose হয়। প্রতিটি API request-এ OTel span তৈরি হয়। Grafana dashboard pre-provisioned। GitOps adapter config/ git history থেকে desired-state change events পড়ে।"

- **এখনো বাকি / সমস্যা:** OTel trace এখন Console-এ export হয় — real OTLP collector নেই। Grafana/Prometheus system-এ installed না থাকলে manually চালাতে হবে। GitOps adapter শুধু git log পড়ে, real GitOps controller (Flux/ArgoCD) নয়।

### 2026-12-05 03:06 (+06:00) — পুরো README বর্তমান অ্যাপ অনুযায়ী নতুন করে লেখা

- **কী করেছি:** পুরোনো ছোট README পুরো নতুন করে লিখেছি। এখন এতে R1–R6 workflow, architecture, install ও run করার ধাপ, A–H scenario, demo, configuration, API, observability, test এবং troubleshooting আছে। কোন কাজ simulated, কোন feature অসম্পূর্ণ, আর কোন সমস্যাগুলো আগে থেকেই আছে—সেগুলোও স্পষ্ট করেছি।
- **কেন করেছি:** আগের README শুধু R1 ও R2 নিয়ে ছিল এবং একজনের কম্পিউটারের নির্দিষ্ট path ব্যবহার করত। Teammate বা judge যাতে নিজের কম্পিউটারে পুরো recovery demo চালাতে পারেন, তাই বর্তমান code ও configuration দেখে portable নির্দেশনা লিখেছি; চালু নেই এমন feature-কে সম্পূর্ণ বলিনি।
- **কোন ফাইল:**
  - `README.md` — setup, feature, demo, API, test এবং সীমাবদ্ধতার সম্পূর্ণ নির্দেশিকা।
  - `PROGRESS.md` — এই কাজের বিবরণ শেষে যোগ করেছি; আগের entry বদলাইনি।
- **কীভাবে চালাব / টেস্ট করব:** Repository root থেকে নিচের command চালাতে হবে। Frontend আলাদা terminal-এ চালাতে হবে।

  ```bash
  source .venv/bin/activate
  python -m pip install -r requirements.txt
  python -m pip install httpx
  python -m uvicorn backend.api.main:app --reload --port 8000
  # দ্বিতীয় terminal, repository root থেকে:
  cd frontend
  npm ci
  npm run dev
  # Backend test, repository root থেকে:
  .venv/bin/python -m pytest -q
  # Frontend check, repository root থেকে:
  npm --prefix frontend run lint
  npm --prefix frontend run build
  git diff --check
  ```

  Backend test-এ **116 passed, 10 skipped**; dependency deprecation warning আছে। Frontend build pass করেছে। Lint সফল হয়েছে, তবে আগে থেকে থাকা React ও unused-import warning আছে। README-র local link ও code fence পরীক্ষা করেছি। Temporary SQLite database দিয়ে health, platform status, metrics, evidence rules ও Git history endpoint-এ HTTP 200 পেয়েছি; PIR endpoint-এ HTTP 500 পেয়েছি। চলমান demo reset করিনি।
- **জাজ জিজ্ঞেস করলে:** “README-তে বর্তমান R1–R6 demo শুরু থেকে শেষ পর্যন্ত চালানোর ধাপ আছে। Recovery simulated, আর অসম্পূর্ণ feature ও পরীক্ষার ফল আলাদা করে লেখা আছে, তাই কোন দাবি কতটা যাচাই করা হয়েছে বোঝা যায়।”
- **এখনো বাকি / সমস্যা:** PIR route history-কে `events`-সহ object ধরে, কিন্তু service list দেয়; তাই AI বা fallback চালুর আগেই HTTP 500 হয়। `run.sh` সব telemetry dependency install করে না, এবং TestClient-এর `httpx` requirements-এ নেই; README-তে সমাধানের command আছে। এই কাজ documentation-এর মধ্যে রেখেছি; application code পরিবর্তন করিনি।


### 2026-12-05 04:03 (+06:00) — Mamun branch pull-এর পরে local project recovery

- **কী করেছি:** বিদ্যমান frontend কাজ ও teammate-এর ফাইল রেখে `.venv`-এ `requirements.txt` এবং `frontend/`-এ npm dependencies install করেছি। Backend 8000 ও frontend 5173-এ চালু করেছি। PIR history list, event field ও incident ID পড়া ঠিক করেছি; platform status-এ resolved incident এবং executed/pending action গণনা বর্তমান data অনুযায়ী করেছি। কোনো commit, push, system software install বা API key লেখা হয়নি।
- **কেন করেছি:** Root-এ frontend-এর `package.json` নেই। Pull-এর telemetry imports-এর নতুন dependencies প্রয়োজন ছিল; PIR object ধরে list পড়ায় HTTP 500 হতো, আর `CLOSED`/`DONE` নাম বর্তমান R3–R6 schema-র সঙ্গে মিলছিল না। নতুন workflow না বানিয়ে endpoint-এর data mapping-এ ছোট সংশোধন করেছি।
- **কোন ফাইল:**
  - `backend/api/main.py` — PIR-এ history list/`at`/`event_type`/`incident_id` ব্যবহার; সফল action এবং resolved/pending গণনা সংশোধন; অসম্পূর্ণ incident-কে closed lifecycle বলা বন্ধ।
  - `run.sh` — শুধু Python install command-টি `requirements.txt` ব্যবহার করে; telemetry dependencies আর বাদ যায় না এবং launcher আলাদা FastAPI version চাপায় না।
  - `tests/test_platform_recovery.py` — temporary database দিয়ে PIR fallback/history অপরিবর্তিত থাকা এবং recovery-পরবর্তী platform aggregate যাচাইয়ের দুইটি regression test। দুটিই fix-এর আগে fail, পরে pass করেছে।
  - `frontend/package-lock.json` — `npm install` থেকে ছয়টি `peer` metadata flag; package version বদলায়নি।
  - `PROGRESS.md` — শুধু শেষে এই entry যোগ করেছি। আগে থেকে untracked root `package-lock.json` সরাইনি। `docs/`, README, frontend source, monitoring/nginx configuration বদলাইনি।
- **কীভাবে চালাব / টেস্ট করব:** Repository root থেকে `.venv/bin/python -m pip install -r requirements.txt`, তারপর `.venv/bin/python -m uvicorn backend.api.main:app --host 127.0.0.1 --port 8000`। দ্বিতীয় terminal-এ `cd frontend`, `npm install`, `npm run dev -- --host 127.0.0.1 --port 5173 --strictPort`। Test: `.venv/bin/python -m pytest -q`; frontend-এ `npm run build` ও `npm run lint`।
- **যাচাই:** Baseline 116 passed/10 skipped; fix ও দুইটি নতুন regression test-সহ 118 passed/10 skipped, একটি dependency deprecation warning। Build pass, lint exit 0-তে পুরোনো নয়টি warning, `pip check`, `bash -n run.sh` ও `git diff --check` pass। Cached headless Chromium-এ A/B/F/G/H-এর Dashboard, Remediation, Audit history এবং Reset demo pass; A-এর approval/execute/replay/verify/close, F hold, G refusal ও H escalation 1366×768 ও 1440×900 মাপে pass, JavaScript error নেই। Health/proxy/platform/metrics/evidence/Git changes/OpenAPI HTTP 200; key ছাড়া PIR fallback HTTP 200, tokens 0। শেষে demo reset করে A-কে fresh Awaiting approval রেখেছি।
- **জাজ জিজ্ঞেস করলে:** “এটি corrected fixture ও simulated recovery-র কার্যকর local demo। API ও browser দুদিক থেকে recovery chain যাচাই করেছি; LLM, real cluster বা advanced requirement সম্পূর্ণ হওয়ার দাবি করছি না।”
- **এখনো বাকি / সমস্যা:** `run.sh` এখনও port-এর যেকোনো process kill করে, nginx থাকলে auto-start করে এবং global stop দেয়; তাই demo-তে দুই terminal-এর manual command ব্যবহার করুন। এই Mac-এ nginx/Prometheus/Grafana/Docker পাওয়া যায়নি, install বা external stack/failover test করিনি। Docs অপরিবর্তিত: বর্তমান PIR-500 দাবি, test count, launcher dependency warning এখন stale; frozen historical evidence আলাদা। R7 Collector pipeline, পূর্ণ R13 self-SLO, R17 worker/readiness/failover এবং substantive AI/Reasoning integration অনুপস্থিত। PIR fallback basic template; real model output যাচাই করিনি।


### 2026-12-05 04:22 (+06:00) — Phase 0: environment প্রস্তুত
- **কী করেছি:** python-dotenv যোগ করেছি; backend startup-এ `.env` থাকলে load হয়, process environment override হয় না। সাতটি documented setting-সহ `.env.example` এবং ignored `.env` তৈরি করেছি; credential খালি রেখেছি।
- **কেন করেছি:** key source code-এ না রেখে model adapter configuration দেওয়া যাবে।
- **কোন ফাইল:** requirements.txt, backend/api/main.py, .env.example, PROGRESS.md।
- **কীভাবে চালাব / টেস্ট করব:** `.venv/bin/python -m pytest -q`; `npm --prefix frontend run build` — 118 pass, 10 skip; build pass।
- **জাজ জিজ্ঞেস করলে:** app rules দিয়ে credential ছাড়াই চলে; model setting environment থেকে আসে।
- **এখনো বাকি / সমস্যা:** Reasoning adapters ও operator UI পরের phase-এ। `.env` ignored, staged নয়।


### 2026-12-05 04:49 (+06:00) — Phase 1: advisory Reasoning port ও AI analysis
- **কী করেছি:** pure Reasoning interface, rules/Claude/local/fault adapters, strict JSON ও evidence/claim checks, async timeout/retry/circuit breaker এবং SQLite analysis/trajectory persistence যোগ করেছি। নতুন analysis/settings API ও dashboard AI panel আছে; Remediation-এ intent supporting context দেখায়। PIR একই provider path দিয়ে real attribution/impact/history নেয়; পুরোনো endpoint/fields রাখা হয়েছে।
- **কেন করেছি:** Section 7/19 অনুযায়ী model-এর ব্যাখ্যা review করা যাবে; model command, approval বা policy বদলাতে পারে না। Provider ব্যর্থ/invalid হলে original evidence রেখে rules fallback ও manual-review notice আসে।
- **কোন ফাইল:** backend/core/ports/, recovery_config.py; backend/adapters/reasoning_*.py, rules_reasoning.py, provider_reasoning.py, sqlite_store.py; backend/api/reasoning.py ও main.py; config/agent.yaml; frontend App/Overview/Remediation/AnalysisPanel/index.css; tests/test_reasoning.py।
- **কীভাবে চালাব / টেস্ট করব:** `.venv/bin/python -m pytest -q` — 131 pass/10 skip; `npm --prefix frontend run build` pass। Rules ও mocked failure দিয়ে tests চলে; কোনো key/network লাগে না।
- **জাজ জিজ্ঞেস করলে:** Model logs/diffs/cited records থেকে narrative, intent ও owner assessment দেয়; structured claims evidence ও deterministic attribution-এর সঙ্গে না মিললে reject হয়। Rules/safety chain-ই execution অনুমতি দেয়।
- **এখনো বাকি / সমস্যা:** Live model result এখনো মাপা হয়নি; operator correction, raw evidence dialog ও agent controls পরের phases-এ। PIR artifact persisted হয়, compatibility রক্ষায় PIR call পুরোনো incident history বদলায় না।


### 2026-12-05 04:54 (+06:00) — Phase 2: human review ও correction
- **কী করেছি:** analysis Accept/Correct ও attribution Confirm/Correct API এবং dashboard dialog যোগ করেছি। প্রতিটি সিদ্ধান্তে person/role/rationale/before-after history থাকে; correction পরের rules analysis-এ ব্যবহৃত হয়।
- **কেন করেছি:** NEEDS_REVIEW থেকে evidenced candidate বেছে ATTRIBUTING→ATTRIBUTED→PLANNING যাওয়া যায়; নতুন plan-এ নতুন action IDs ও fresh approval লাগে। Unknown target ও nonhuman role refuse হয়; original missing-evidence তথ্য লুকানো হয় না।
- **কোন ফাইল:** backend/core/incidents.py ও lifecycle.py; backend/ports/incident.py; attribution_loader.py, reasoning_input.py, rules_reasoning.py; backend/api/main.py ও reasoning.py; frontend HumanReview/AnalysisPanel/App/Overview/index.css; tests/test_human_review.py।
- **কীভাবে চালাব / টেস্ট করব:** pytest 135 pass/10 skip; frontend build pass। Browser-এ AI panel দেখা গেছে, 1366px-এ horizontal overflow নেই।
- **জাজ জিজ্ঞেস করলে:** মানুষের correction audit-এ থাকে এবং পরের ব্যাখ্যা বদলায়, কিন্তু safety gate বা পুরোনো approval reuse করে না।
- **এখনো বাকি / সমস্যা:** raw evidence ও agent controls পরের phases; full bounded autonomous agent এখনো তৈরি হয়নি।


### 2026-12-05 04:57 (+06:00) — Phase 3: original evidence ও plan clarity
- **কী করেছি:** metric/log/span ID-তে click করলে সব original fields-এর dialog খোলে; unknown ID-তে 404 আসে। Dictionary source classification ঠিক করেছি; direct cause recovery Recommended এবং low-ladder non-fix note যোগ করেছি। Resolved/escalated incident-এ labelled PIR button আছে।
- **কেন করেছি:** judge আসল evidence দেখতে পারবেন; Recommended label safety override নয়, refused action recommended হয় না। PIR-এ execution failure history ও real cause/impact আসে।
- **কোন ফাইল:** backend/api/reasoning.py, serialize.py, core/planning.py; frontend EvidenceDialog/PostIncidentReview ও existing evidence/analysis/overview/remediation/App/CSS; tests/test_evidence_clarity.py।
- **কীভাবে চালাব / টেস্ট করব:** pytest 143 pass/10 skip; frontend build pass।
- **জাজ জিজ্ঞেস করলে:** citation শুধু label নয়, exact original fixture record খোলে; config change হলে retry কেন cause fix নয় তা plan-এ দেখা যায়।
- **এখনো বাকি / সমস্যা:** live query backend নেই; evidence supplied fixtures থেকে। Agent controls ও Q/R পরের phases-এ।


### 2026-12-05 05:03 (+06:00) — Phase 4: agent controls ও kill switch
- **কী করেছি:** Agent activity চালু করেছি; adapter/model/autonomy selectors, global kill switch ও persisted reasoning trajectory দেখা যায়। Settings change সব বর্তমান incident history-তে লেখা হয়।
- **কেন করেছি:** execute-এর একই transaction-এ kill switch ও autonomy চেক হয়; L0/L1 execute করে না, L2-তে প্রতিটি action-এর named approval লাগে, L3 পুরোনো safety refusal bypass করে না। Control update restart-এর পরও থাকে।
- **কোন ফাইল:** sqlite_store.py, reasoning_runtime.py, ports/incident.py, core/incidents.py, api/reasoning.py; frontend AgentActivityPage/App/Sidebar/Remediation/index.css; tests/test_agent_controls.py।
- **কীভাবে চালাব / টেস্ট করব:** pytest 149 pass/10 skip; build pass। Multiple incident kill refusal, persisted audit, L2/L3 পার্থক্য ও controller refusal test আছে।
- **জাজ জিজ্ঞেস করলে:** kill switch শুধু button disable নয়; API-তেও `kill switch on` refusal audit হয়।
- **এখনো বাকি / সমস্যা:** এটি advisory step runner ও execution gate; পূর্ণ autonomous agent, separate worker বা সম্পূর্ণ Section 20 compliance নয়।


### 2026-12-05 06:31 (+06:00) — Phase 5: Q injection ও R fault replay
- **কী করেছি:** supplied Q OTLP/counter থেকে labelled final-five-minute derived snapshot এবং R fault fixture replay selectable করেছি। Original problem files বদলাইনি। Q-তে injected log/revision source audit হয়; real change attribution থাকে। R malformed/unknown-ID/tool/policy outputs reject করে; repeated plan budget পেরোলে reasoning থামে ও escalate হয়, কোনো action চলে না।
- **কেন করেছি:** Q/R minimum দেখানো যাবে; Q conversion পুরো R7/R8 pipeline নয়। পুরোনো `/scenarios` ও reset response A–H রেখেছি; opt-in query/extended response দিয়ে Q/R যোগ করেছি যাতে 118 baseline tests না ভাঙে।
- **কোন ফাইল:** demo_scenarios.py, input_guardrails.py, provider/reasoning adapters ও API; core attribution/incidents/lifecycle; config agent/attribution; frontend App/AnalysisPanel; tests/test_agentic_scenarios.py।
- **কীভাবে চালাব / টেস্ট করব:** pytest 153 pass/10 skip/1 warning; frontend build pass। Q/R discovery, injection audit, guard layers, budget stop এবং reset tests pass।
- **জাজ জিজ্ঞেস করলে:** injected instruction data হিসেবে রাখা হয়; model কখনো command পাঠানোর ক্ষমতা পায় না। R scripted fault replay, real model call নয়।
- **এখনো বাকি / সমস্যা:** 06:30 cutoff পেরোনোয় আলাদা Phase 6 skip করে docs ও final verification করা হচ্ছে। Required failure tests আগের phases-এ যোগ হয়েছে। Full R7–R17 বা advanced I–P implementation-এর দাবি করছি না।


### 2026-12-05 06:37 (+06:00) — Phase 7: বর্তমান scope ও evidence documentation
- **কী করেছি:** README env/setup/AI/swap/API/UI/counts ও demo নির্দেশনা updated; scope, C4/port inventory, ADR 0002/0003/0005, বাংলা AI/Q/R/kill-switch demo, evidence.yaml এবং SVG/PNG/editable architecture text মিলিয়েছি। পুরোনো raw measurement historical রেখেছি; নতুন dated evidence, environment ও fixture hashes যোগ করেছি।
- **কেন করেছি:** implemented subset-কে full R7–R17 বা successful live model বলা যাবে না। PIR-এর পুরোনো 500 ও missing-Reasoning দাবি সরিয়েছি; run.sh demo warning রেখেছি।
- **কোন ফাইল:** README.md, config/evidence.yaml, docs/scope.md, architecture.md ও architecture assets/render script; ADR 0002/0003/0005; demo-script.bn.md, evidence.md; docs/evidence/2026-12-05-freeze/।
- **কীভাবে চালাব / টেস্ট করব:** fresh pytest 153 pass/10 skip/1 warning, 39.74s; frontend build pass (52 modules)।
- **জাজ জিজ্ঞেস করলে:** code ও passing tests যেটুকু প্রমাণ করে শুধু সেটুকুই implemented; Q derived snapshot, R canned replay, real model quality এখনো unmeasured।
- **এখনো বাকি / সমস্যা:** cutoff অনুযায়ী আলাদা Phase 6 skip; Phase 8 final browser/provider/reset verification বাকি। কোনো push হয়নি।


### 2026-12-05 06:49:11 (+06:00) — Phase 8: final verification ও fresh demo
- **কী করেছি:** backend fresh startup ও frontend চালু রেখে browser-এ 1366×768 / 1440×900 মাপে A/B/F/G/H/Q/R-এর Dashboard, AI panel, Remediation, Audit history, Agent activity, original evidence, correction, PIR, adapter swap, R stop, kill switch ও Reset demo যাচাই করেছি। শেষে Rules/L3/kill switch off রেখে A fresh Awaiting approval করেছি।
- **কেন করেছি:** 07:30-এর আগে stable reviewable build রাখতে। Phase 0–5 ও 7–8 সম্পন্ন; 06:30 cutoff অনুযায়ী আলাদা Phase 6 skip, কিন্তু প্রয়োজনীয় no-network tests আগের phases-এ আছে।
- **কোন ফাইল:** docs/evidence/2026-12-05-freeze/-এ final pytest/build/browser/provider results ও screenshots; এই PROGRESS entry। App source এই phase-এ বদলাইনি।
- **কীভাবে চালাব / টেস্ট করব:** repository root-এ `.venv/bin/python -m uvicorn backend.api.main:app --host 127.0.0.1 --port 8000`; দ্বিতীয় terminal-এ `npm --prefix frontend run dev -- --host 127.0.0.1 --port 5173 --strictPort`। pytest 153 pass/10 skip/1 warning (39.63s); build pass। পুরোনো ও নতুন browser checks দুই মাপেই pass; JavaScript/server error নেই।
- **জাজকে কী বলব:** configured hosted model claude-sonnet-4-5 / local llama3.2-এর adapters আছে, তবে আজ key নেই ও Ollama reachable নয়; actual demonstration rules ও supplied fault replay। Input হলো quoted log/span/metric, diff/author/message, attribution/impact এবং human correction; output narrative, intent/reason, owner assessment, unknowns, question ও citations। Rules/guards approval, execution ও closure সিদ্ধান্ত নেয়। Invalid/timeout/key-missing result rules fallback ও manual review হয়; fault replay-এ budget stop দেখা গেছে।
- **এখনো বাকি / সমস্যা:** live model quality/calibration ও পুরো R7–R17 সম্পূর্ণ নয়; autonomous loop, separate worker/outbox/readiness, full 72h SLO ও Git Saga নেই। সব commit local, কোনো push হয়নি; `.env` ignored এবং staged নয়।


### 2026-12-05 07:09:21 (+06:00) — MiraiAPI-তে Claude adapter সংযোগ ও live যাচাই
- **কী করেছি:** `ANTHROPIC_BASE_URL` থাকলে Claude SDK সেই gateway ব্যবহার করে; খালি থাকলে official Anthropic URL থাকে। `.env`-এর credential দেখানো ছাড়াই MiraiAPI-তে HTTP 200 পেয়েছি; app-এর F analysis 18.08 সেকেন্ডে ও F PIR 12.93 সেকেন্ডে strict schema/evidence validation পাস করেছে। Prompt-এ ছোট ব্যাখ্যা ও শুধু অনুমোদিত evidence ID চেয়েছি; কোনো validator শিথিল করিনি।
- **কেন করেছি:** R2/R4-এর advisory context ও R14 PIR একই configured adapter দিয়ে চলে। R15/R16-এর approval, guard, budget, 20-second deadline, circuit breaker ও deterministic fallback আগের মতো আছে; F এখনো Awaiting approval, কোনো action চালাইনি।
- **কোন ফাইল:** `backend/adapters/provider_reasoning.py` — optional gateway ও citation/prose নির্দেশনা।
- **কোন ফাইল:** `backend/adapters/reasoning_runtime.py` — gateway বদলালে পুরোনো Claude cache ব্যবহার না করা।
- **কোন ফাইল:** `tests/test_anthropic_gateway.py` — credential ছাড়া SDK URL/auth/body এবং gateway cache isolation-এর পাঁচটি test।
- **কোন ফাইল:** `.env.example`, `README.md`, `docs/scope.md`, `docs/evidence.md`, `docs/evidence/2026-12-05-mirai/` — credential ছাড়া config, বাস্তব ফলাফল ও সীমাবদ্ধতা। Ignored local `.env`-এ শুধু nonsecret base URL/model/adapter সেট করেছি; ব্যবহারকারী নিজে key দিয়েছেন।
- **কীভাবে চালাব / টেস্ট করব:** root থেকে `.venv/bin/python -m uvicorn backend.api.main:app --host 127.0.0.1 --port 8000`; অন্য terminal-এ `npm --prefix frontend run dev -- --host 127.0.0.1 --port 5173 --strictPort`। `.venv/bin/python -m pytest -q` → 158 pass, 10 skip, 1 dependency warning (42.08s); `npm --prefix frontend run build` → pass। Backend restart হয়েছে; frontend source বদলায়নি, চলমান Vite server রাখা হয়েছে।
- **জাজ জিজ্ঞেস করলে:** requested model ও gateway-reported model `claude-sonnet-5`; এটি gateway-এর দাবি, upstream model identity স্বাধীনভাবে যাচাই নয়। F-এর live analysis/PIR সত্যি পাস করেছে; browser-এ F AI advisory ও A rules fallback আলাদা দেখা যায়। Safety/plan/execution deterministic, model approval দিতে পারে না।
- **এখনো বাকি / সমস্যা:** আগের A/F request-এ timeout এবং invalid schema/citation/JSON হয়েছে; সবগুলো labelled fallback/manual review হয়েছে। Gateway latency ও output validity পরিবর্তনশীল, calibration বা reliable latency প্রমাণ হয়নি। সব নতুন পরিবর্তন uncommitted; কোনো push নেই, key docs/log/build-এ পাওয়া যায়নি।


### 2026-12-05 07:16:47 (+06:00) — Mamun push-এর আগে issue fix ও final review
- **কী করেছি:** সফল live PIR response-এ ভুল Rules fallback reason সরিয়েছি; এখন `degraded_reason=null`, আর fallback হলে আগের কারণ থাকে। Evidence row-এর special `ref` prop বদলেছি, budget-stop effect-এর dependency ঠিক করেছি ও unused imports/props সরিয়েছি। আগের MiraiAPI কাজসহ এই পরিবর্তন commit/push করার অনুমোদন ব্যবহারকারী দিয়েছেন।
- **কেন করেছি:** R14-এর AI/fallback metadata সত্যি ফলের সঙ্গে মেলাতে এবং R15/R16 budget-stop-এর পরে incident refresh নির্ভরযোগ্য রাখতে। Frontend design ও safety approval বদলাইনি।
- **কোন ফাইল:** `backend/api/main.py`, `tests/test_platform_recovery.py` — PIR metadata fix ও দুইটি offline regression case।
- **কোন ফাইল:** `frontend/src/App.jsx`, `frontend/src/components/AnalysisPanel.jsx`, `AttributionPanel.jsx`, `EvidencePage.jsx` — dependency, prop naming ও unused code cleanup।
- **কোন ফাইল:** `README.md`, `docs/evidence/2026-12-05-mirai/results.md`, `results.json`, `PROGRESS.md` — final verification ও historical integration ফল আলাদা রেখেছি।
- **কীভাবে চালাব / টেস্ট করব:** root থেকে `.venv/bin/python -m pytest -q` → 160 pass, 10 skip, 1 dependency warning (42.46s)। `npm --prefix frontend run build` pass; `npm --prefix frontend run lint` exit 0, 5 existing warning। `.venv/bin/python -m uvicorn backend.api.main:app --host 127.0.0.1 --port 8000`; অন্য terminal-এ `npm --prefix frontend run dev -- --host 127.0.0.1 --port 5173 --strictPort`।
- **জাজ জিজ্ঞেস করলে:** A/F-এর Dashboard, original evidence dialog/explorer এবং Remediation browser-এ চলেছে, JavaScript error নেই। Cached validated F live result ও A fallback আলাদা দেখা যায়; review-তে নতুন model call বা recovery action হয়নি।
- **এখনো বাকি / সমস্যা:** gateway latency/output validity পরিবর্তনশীল; পাঁচটি existing React state/effect/Fast Refresh lint warning আছে। `.env` ও credential Git-এর বাইরে রেখে explicit file list stage করে Mamun-এ normal push করা হবে; force push নয়।


### 2026-12-05 07:39:44 (+06:00) — R11 partial: dry-run Git revert PR draft
- **কী করেছি:** self-healing GitOps owner-এর কারণে rollback REFUSED ও incident ESCALATED হলে fixture থেকে PR draft তৈরি হয়। নতুন GET endpoint ও Remediation dialog-এ repository, file, configured `main` target branch, PR title/body, approval প্রয়োজন, evidence IDs ও unified diff আছে; `Dry run — not opened` লেখা স্পষ্ট। G-তে একই commit-এর maxConnections 20 → 200 ও http1MaxPendingRequests 10 → 1024 দুটিই ফেরানোর draft হয়েছে।
- **কেন করেছি:** R11-এর শুধু draft অংশ দেখাতে; self-heal owner-কে পাশ কাটিয়ে cluster patch নয়। Adapter Git চালায় না, push বা GitHub call করে না। Core-এ pure `GitRemediation` interface, local dry-run adapter ও existing history transaction ব্যবহার করেছি; incident/approval state বদলায় না, শুধু `revert_pr_drafted` history event যোগ হয়। Target branch `main` ব্যবহারকারী নিশ্চিত করেছেন।
- **কোন ফাইল:** `backend/core/ports/git_remediation.py`, `backend/core/ports/__init__.py` — pure GitRemediation contract/export।
- **কোন ফাইল:** `backend/adapters/dry_run_git_remediation.py`, `backend/core/incidents.py` — fixture থেকে scoped diff/PR context ও eligibility/history।
- **কোন ফাইল:** `backend/api/git_remediation.py`, `backend/api/main.py`, `config/agent.yaml` — additive GET route, wiring ও configurable target branch।
- **কোন ফাইল:** `frontend/src/components/RevertPrDraft.jsx`, `RevertPrDraft.css`, `frontend/src/pages/RemediationPage.jsx` — G ownership escalation-এর জন্য নতুন button/dialog; অন্য UI অপরিবর্তিত, ছোট all-caps label নেই।
- **কোন ফাইল:** `tests/test_git_revert_draft.py` — ৮টি no-network test: দুই field restore, history/state, A/F/H 404, missing incident, renamed data/scope ও target branch। `docs/scope.md`-এ শুধু R11 row বদলেছে।
- **কীভাবে চালাব / টেস্ট করব:** `.venv/bin/python -m pytest -q` → 168 pass, 10 skip, 1 dependency warning (44.01s)। `npm --prefix frontend run build` pass; `npm --prefix frontend run lint` exit 0, আগের 5 warning। Backend command `.venv/bin/python -m uvicorn backend.api.main:app --host 127.0.0.1 --port 8000`; frontend `npm --prefix frontend run dev -- --host 127.0.0.1 --port 5173 --strictPort`। G → Remediation → Draft Git revert PR।
- **জাজ জিজ্ঞেস করলে:** temporary database/rules mode browser check-এ A/F-এ button নেই, G-তে draft/dialog/history ঠিক, incident অপরিবর্তিত, JavaScript error নেই; 1440×900 ও 1366×768-তে dialog fits, diff monospace। Test-এ subprocess ও socket connection বন্ধ রেখেও draft তৈরি হয়েছে।
- **এখনো বাকি / সমস্যা:** fixture-এ পুরো repository file নেই; diff কেবল জানা field-এর YAML fragment, আসল file/context/later commits মিলিয়ে human review প্রয়োজন। Actual PR creation, CI, conflict handling বা sync workflow নেই। 08:40 deadline-এর আগেই checks পাস; শুধু এই task-এর file path দিয়ে একটি local commit করা হবে, push নয়।
