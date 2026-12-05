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

### 2026-12-05 03:56 (+06:00) — .gitignore সতর্কভাবে নতুন করে লেখা

- **কী করেছি:** Environment file, Python cache ও virtual environment, JavaScript dependency/build, SQLite database ও journal/WAL sidecar, runtime log এবং editor temporary file-এর ignore rule সাজিয়েছি। `.env.example`, package lockfile, shared `.mcp.json`, configuration, fixture, diagram এবং documentation evidence Git-এ যোগ করার উপযোগী রেখেছি। Evidence directory-র ইচ্ছাকৃত `.log` ও rotated log-ও রাখা যাবে।
- **কেন করেছি:** আগের ছয়টি rule pytest cache, environment variant এবং database sidecar সামলাত না। R1–R6 demo চালালে তৈরি হওয়া local data/cache যেন source-এর সঙ্গে না মেশে, আবার judge-এর evidence যেন ভুল করে লুকিয়ে না যায়, তাই rule ও exception যাচাই করে দিয়েছি।
- **কোন ফাইল:**
  - `.gitignore` — ভাগ করা ignore rule এবং example/evidence-এর exception।
  - `PROGRESS.md` — এই কাজ ও যাচাইয়ের ফল শেষে যোগ করা হয়েছে।
- **কীভাবে চালাব / টেস্ট করব:** App চালানোর command বদলায়নি। Git rule দেখতে repository root থেকে চালান:

  ```bash
  git diff --check
  git status --short --ignored
  git check-ignore --no-index -v -- .env.local backend/data/demo.db-wal .pytest_cache/v/cache/nodeids
  git ls-files -ci --exclude-standard
  ```

  `git check-ignore --no-index -q` দিয়ে ৫৩টি generated/private path ignore হচ্ছে এবং ৩১টি source/example/evidence path visible আছে—মোট ৮৪টি case যাচাই হয়েছে। Tracked file-এর মধ্যে নতুন rule শুধু আগে থেকেই tracked `.DS_Store`-এর সঙ্গে মিলে। এই পরিবর্তন runtime code ছোঁয় না, তাই application test suite পুনরায় চালানোর বদলে Git rule সরাসরি যাচাই করেছি।
- **জাজ জিজ্ঞেস করলে:** “Dependency, local database, secret environment file আর temporary output source থেকে আলাদা রাখা হয়েছে। কিন্তু acceptance fixture, configuration example, diagrams এবং raw evidence ইচ্ছাকৃতভাবে versionable আছে।”
- **এখনো বাকি / সমস্যা:** Ignore rule আগে থেকেই tracked file-কে untrack করে না; `.DS_Store` এখনো tracked। কোনো file delete/untrack, commit বা push করা হয়নি। Trunk-এর local exclude ও অন্য directory-র নিজস্ব `.gitignore` পরিবর্তন করিনি।


### 2026-12-05 05:20 (+06:00) — বাকি advanced requirement-এর বড় অংশ বাস্তবায়ন ও যাচাই

- **কী করেছি:** R7–R17-এর জন্য advanced SLO ও attribution, real telemetry query/replay, model adapter, bounded agent, human controls, correction learning, Git Saga এবং separate worker যোগ করেছি। আগের PIR-এর HTTP 500 ঠিক করেছি এবং launcher এখন অন্য process বন্ধ না করে নিজের worker/API/UI চালায়। UI-তে Advanced telemetry ও Agent activity ব্যবহার করা যায়। আগের কাজ ও demo database reset করিনি।
- **কেন করেছি:** শুধু feature-এর নাম বা diagram দিয়ে বাকি requirement পূরণ হয় না। তাই deterministic policy core-এর বাইরে real backend/model adapter রেখেছি, আর ভুল output, সীমা অতিক্রম, approval, kill switch ও crash-এর সময় কী হয় তা আলাদা করে পরীক্ষা করেছি। অসম্পূর্ণ evidence থেকে scenario answer বানাইনি।
- **কোন ফাইল:**
  - `backend/core/counters.py` — reset/gap-aware counter, occurrences/timeslices, merchant ও latency SLO।
  - `backend/core/advanced_analysis.py` — reporter/mechanism/field অনুযায়ী candidate ranking, correlation gaps, controller context ও M-এর পৃথক cause/symptom verification।
  - `config/advanced.yaml` — metric selector, objective, field direction, query limit ও live backend address।
  - `backend/adapters/advanced_fixtures.py` — advanced fixture allowlist ও OTLP normalization।
  - `backend/adapters/live_telemetry.py` — real Prometheus/Loki/Tempo query এবং labelled read-only fallback।
  - `backend/adapters/otlp_replay.py` — Collector replay ledger; accepted payload suppress করে, uncertain acknowledgement blind retry করে না।
  - `ops/telemetry/compose.yaml` — project-এর নিজস্ব Collector/Prometheus/Loki/Tempo stack; পাশের YAML-এ backend/pipeline configuration।
  - `backend/adapters/reasoning.py` — rules/Claude/Ollama/fault adapter, concurrency limit, circuit breaker ও PIR fallback।
  - `backend/core/review.py` — প্রকৃত history list দিয়ে factual rules review।
  - `backend/core/agent.py` — persistent bounded step, L0–L3, exact approval, takeover ও kill switch।
  - `backend/core/guardrails.py` — input finding, output schema/evidence/tool/policy validation।
  - `backend/adapters/agent_tools.py` — incident scope-এর bounded read tools ও tracing।
  - `backend/core/learning.py` — evidenced candidate-এর correction reuse ও human-review calibration।
  - `backend/core/git_saga.py` — human-reviewed Git phases, concurrent dispatch reservation ও uncertain outcome hold।
  - `backend/adapters/git_remediation.py` — isolated local field-level Git commit; optional GitHub/Argo CD adapter।
  - `backend/adapters/sqlite_store.py` — additive outbox, lease, agent/trajectory, correction, delivery ও Saga records।
  - `backend/worker.py` — separate leased dispatcher, crash replay ও bounded retry।
  - `backend/adapters/platform_status.py` — durable outcome metric, self-SLO ও worker dead-man alert।
  - `backend/adapters/telemetry.py` — application span export ও scrape-এ actual gauge update।
  - `backend/api/main.py` — adapter composition, PIR fix, incoming trace context ও bounded metric labels।
  - `backend/api/advanced.py` — advanced analysis ও occurrence rule export।
  - `backend/api/agents.py` — human controls, approval, correction/edit, readiness ও durable enqueue API।
  - `backend/api/telemetry.py` — explicit signal query/replay API।
  - `backend/api/gitops.py` — Git Saga API।
  - `frontend/src/pages/AdvancedPage.jsx` — advanced selector, SLO/quality/candidate/verification UI।
  - `frontend/src/pages/AgentPage.jsx` — agent controls, review, plan edit, correction ও trajectory UI।
  - `config/agent.yaml` — reasoning, agent/worker budgets, self-observability ও disabled-by-default GitOps settings।
  - `run.sh` — full dependency install, port collision check ও project-owned worker/API/UI process lifecycle।
  - `nginx/nginx.conf` — unprivileged local load balancer ও bounded upstream failover।
  - `requirements.txt` — missing httpx এবং HTTP OTLP exporter dependency।
  - `.env.example` — credential placeholder ও optional trace-export নির্দেশনা; কোনো credential যোগ করিনি।
  - `.gitignore` — generated nginx/Git workspaces ignore।
  - `tests/test_advanced.py`, `tests/test_live_telemetry.py`, `tests/test_agent_worker.py`, `tests/test_git_saga.py`, `tests/test_learning.py`, `tests/test_reasoning.py`, `tests/test_platform_status.py` — নতুন behavior ও failure boundary-এর পরীক্ষা।
  - `README.md`, `docs/scope.md`, `docs/implementation.md` এবং ADR — বর্তমান implementation, run command ও বাকি সীমা।
  - `docs/evidence/2026-12-05-implementation/` — raw tests, real backend/model, outage/failover, browser ও content-hash evidence। আগের evidence অক্ষত।
- **কীভাবে চালাব / টেস্ট করব:** Repository root থেকে `bash run.sh` চালালে worker, API ও frontend উঠবে; port দখল থাকলে পুরোনো নিজের project server আগে বন্ধ করতে হবে। আলাদা terminal-এ `.venv/bin/python -m uvicorn backend.api.main:app --reload --port 8000`, `.venv/bin/python -m backend.worker` এবং `npm --prefix frontend run dev` চালানো যায়। পরীক্ষা: `OTEL_TRACES_EXPORTER=none .venv/bin/python -m pytest -q -ra`, `npm --prefix frontend run lint`, `npm --prefix frontend run build`, `.venv/bin/python -m pip check`। Real telemetry: `docker compose -f ops/telemetry/compose.yaml up -d`, তারপর `.venv/bin/python -m backend.telemetry_replay I`; live query চাইলে `config/advanced.yaml`-এ adapter বদলাতে হবে।

  Final backend suite-এ **158 passed, 10 skipped**; Python deprecation warning আছে। Build pass; lint-এ আগের ৯টি warning। Real backend থেকে ২০টি metric series, ৪টি log ও ৪৪টি span পাওয়া গেছে, ১৫টি query-তে; recent SLO fixture-এর সঙ্গে ঠিক মিলে। Collector ৯০ সেকেন্ড বন্ধ রেখে fallback ও restart যাচাই হয়েছে। একটি API SIGKILL-এর পর ২০/২০ request সফল; worker effect commit করে crash করার পর replay-এ একবারই mutation হয়েছে। Actual local model দিয়ে API review ও guarded L1 proposal হয়েছে; demo-তে model write চালাইনি। Browser-এ I/M/Q ও Agent view পরীক্ষা হয়েছে।
- **জাজ জিজ্ঞেস করলে:** “Real telemetry ও model integration-এর raw evidence আছে, কিন্তু cluster recovery simulated। Agent নিজে safety বা human authority বদলাতে পারে না; worker crash হলেও একই command key-এর effect দ্বিতীয়বার হয় না।”
- **এখনো বাকি / সমস্যা:** Real GitHub PR/merge/Argo CD recovery, merged-change compensation, complete unattended agent loop, organiser-truth calibration, independent TraceQL/exemplar discovery ও পূর্ণ telemetry-chaos/load benchmark বাকি। J/K-এর supplied evidence পুরো expected cause প্রমাণ করে না; N-তে একটি histogram route আছে। তাই সব R7–R17 সম্পূর্ণ দাবি করিনি। কোনো commit বা push করিনি; `problem/` বদলাইনি।


### 2026-12-05 06:45 (+06:00) — Project চালু আছে কি না যাচাই

- **কী করেছি:** Frontend, API ও separate worker আগে থেকেই চলছিল। Dashboard, health, readiness এবং frontend proxy দিয়ে baseline/advanced scenario endpoint যাচাই করেছি; সবগুলো HTTP 200 দিয়েছে।
- **কেন করেছি:** নতুন server শুরু করে port conflict না তৈরি করে ব্যবহারযোগ্য চলমান app নিশ্চিত করতে; R17-এর worker readiness-ও যাচাই হয়েছে।
- **কোন ফাইল:** `PROGRESS.md` — শুধু এই যাচাইয়ের বিবরণ যোগ করেছি।
- **কীভাবে চালাব / টেস্ট করব:** Browser-এ `http://localhost:5173/?scenario=A` খুলুন। API দেখতে `curl http://localhost:8000/ready`; interactive API docs `http://localhost:8000/docs`।
- **জাজ জিজ্ঞেস করলে:** “Frontend proxy ও API দুটোই কাজ করছে; readiness-এ database, fixtures ও worker সক্রিয় পাওয়া গেছে।”
- **এখনো বাকি / সমস্যা:** এই run verification-এ নতুন startup সমস্যা পাওয়া যায়নি; আগে নথিভুক্ত implementation সীমাগুলো বহাল।


### 2026-12-05 08:14 (+06:00) — পূর্ণ local workflow, audit replay ও failure verification শেষ

- **কী করেছি:** Background bounded agent এখন observe → plan → human approval → queue → execute → verify/reflect পর্যন্ত এগোয়; incident close করতে মানুষের সিদ্ধান্ত লাগে। Advanced incident-ও একই recovery workspace ব্যবহার করে, আর M-এর আগের restore/sync নতুন execution ছাড়াই ধরে persistent symptom আলাদা দেখায়। Stored evidence, committed row-event stream, নতুন database-এ rebuild, durable notification ও real OTLP audit log যোগ করেছি। Local Git recovery-এর diff, approval, CI/sync, স্বাধীন verification, compensation ও হারানো acknowledgement reconcile UI/API-তে আছে।
- **কেন করেছি:** R7–R17-এর যে local runtime অংশগুলো আগে বাকি ছিল সেগুলো কার্যকর করা এবং failure-এর সময় অনুমতি বা evidence ছাড়াই action না হওয়া নিশ্চিত করতে। Sync বা simulated action সফল হলেও burning telemetry-কে healthy ধরি না; missing counter interval-ও zero বানাই না। Model কাজের আলাদা bounded thread থাকায় dispatcher ও heartbeat সচল থাকে।
- **কোন ফাইল:**
  - `backend/core/agent_loop.py`, `backend/core/agent.py` — persistent background loop, lease recovery, exact approval, controls ও verification।
  - `backend/core/counters.py`, `backend/core/advanced_analysis.py` — historical cursor, latency lead, error classification ও consecutive recovery hold।
  - `backend/core/events.py`, `backend/adapters/event_stream.py`, `backend/audit.py` — atomic row events ও নতুন store-এ projection rebuild; external command replay করে না।
  - `backend/adapters/sqlite_store.py` — stored evidence, event migration, settings, notification ও outbox persistence।
  - `backend/adapters/advanced_incidents.py` — advanced analysis থেকে persisted incident, prior restoration ও observation-aware verification।
  - `backend/adapters/change_feed.py`, `backend/adapters/agent_tools.py` — চারটি bounded local JSONL feed; analysis ও agent একই configured source ব্যবহার করে।
  - `backend/core/git_saga.py`, `backend/adapters/git_remediation.py` — field precondition, sync projection, once-only compensation, inverse draft PR adapter ও explicit reconciliation।
  - `backend/core/safety.py` — sync-window/autonomy guard এবং emergency evidence link।
  - `backend/adapters/outbound.py` — dependency অনুযায়ী shared circuit ও concurrency limit।
  - `backend/adapters/live_telemetry.py` — fixture trace seed ছাড়া TraceQL/log/exemplar discovery ও explicit missing joins।
  - `backend/adapters/telemetry.py`, `backend/adapters/notifications.py`, `backend/worker.py` — compatible SDK log export, durable local notification delivery এবং nonblocking agent work।
  - `backend/api/advanced.py`, `backend/api/agents.py`, `backend/api/gitops.py`, `backend/api/main.py` — advanced recovery, background run/replay, evidence ও Git verification/reconcile endpoints।
  - `backend/demo_setup.py`, `run.sh`, `nginx/nginx.conf`, `config/agent.yaml`, `config/advanced.yaml` — full local profile, isolated Git target, installed-model policy, pinned SDK-compatible startup ও port restart check।
  - `requirements.txt`, `frontend/package.json`, `frontend/package-lock.json` — verified direct Python pins ও browser test dependency/command।
  - `frontend/src/pages/AgentPage.jsx`, `AdvancedPage.jsx`, `PlatformPage.jsx`, `frontend/src/components/GitRecovery.jsx` — agent/Git checkpoints, historical indicators ও platform health UI।
  - `frontend/src/hooks/useResource.js`, `ResourceState.jsx`, `TopBar.jsx`, `Sidebar.jsx`, `frontend/src/lib/navigation.js`, `frontend/src/App.jsx` — stale observation read-only রাখা, recovery controls disable করা এবং page অনুযায়ী সঠিক heading/search।
  - `frontend/src/components/EvidencePage.jsx`, `AttributionPanel.jsx`, `frontend/src/pages/AuditHistoryPage.jsx` — আগের lint warning সরানো।
  - `ops/telemetry/` — historical Loki/Tempo query configuration ও দুই real tail sampler-এর optional fault profile।
  - `scripts/verify_local_integrations.py`, `verify_browser.py`, `browser_smoke.cjs`, `verify_model_api.py` — disposable database/process/Git দিয়ে পুনরায় চালানো যায় এমন integration checks।
  - `tests/test_agent_loop.py`, `test_event_rebuild.py`, `test_completion_workflows.py`, `test_ports_and_configuration.py`, `test_platform_status.py`, `test_git_saga.py` — loop/rebuild/evidence/reconcile/SDK delivery ও recovery boundary পরীক্ষা।
  - `README.md`, `docs/scope.md`, `docs/implementation.md`, `docs/architecture.md`, `docs/adr/` — বর্তমান command, architecture, সিদ্ধান্ত ও measured সীমা।
  - `docs/architecture/render_architecture.py`, `project-architecture.svg`, `project-architecture.png`, `project-architecture.excalidraw` — বর্তমান full visual architecture; supplied problem diagrams বদলাইনি।
  - `docs/evidence/2026-12-05-completion/` — final test/build/browser, real model/signals, outage/failover এবং source/fixture hash।
- **কীভাবে চালাব / টেস্ট করব:** Full local profile বর্তমানে `bash run.sh --full --model swift-local:latest` দিয়ে চলছে; browser `http://localhost:5173`, API docs `http://localhost:8000/docs`, readiness `curl http://localhost:8000/ready`। অন্য machine-এ নিজের installed model-এর নাম ব্যবহার করতে হবে; Docker/nginx ছাড়া `bash run.sh --single` ব্যবহার করা যায়। Launcher চালানোর আগে আগের নিজের project server বন্ধ করুন। শুরু করার আগে বর্তমান database-এর SQLite backup `/tmp/sentinal-before-full-20261205-080755.db`-এ রেখেছি; demo reset করিনি।

  যাচাই: `OTEL_TRACES_EXPORTER=none .venv/bin/python -m pytest -q -ra` → **183 passed, 10 skipped**; deprecation warning আছে। `npm --prefix frontend run lint`, `npm --prefix frontend run build`, `.venv/bin/python -m pip check`, `uvx ruff check --select F backend tests scripts docs/architecture/render_architecture.py`, `uvx --from shellcheck-py shellcheck run.sh` pass। Browser: `npm --prefix frontend run test:e2e` (প্রথমবার `cd frontend && npx playwright install chromium`)। Real model: `OTEL_TRACES_EXPORTER=none .venv/bin/python scripts/verify_model_api.py --model swift-local:latest`। Integration: `.venv/bin/python scripts/verify_local_integrations.py discovery`, তারপর একই command-এ `failover`, `model-failure`, `signal-faults`, `audit-logs`; `collector-outage` শুধু নিজের Collector ৯০ সেকেন্ড বন্ধ করে। Rebuild: `.venv/bin/python -m backend.audit --database-path backend/data/demo.db --output /tmp/sentinal-rebuilt.db` (output নতুন file হতে হবে)।

  Live discovery-তে fixture trace seed **শূন্য**, backend থেকে ২০ metric series/৪ log/৪৪ span, ১৮ query পাওয়া গেছে। Collector ৯০ সেকেন্ড outage/recovery, real split sampler/malformed propagation, এক API SIGKILL-এর পর ২০/২০ HTTP200 এবং worker effect commit-এর পর crash/replay-এ একবার mutation যাচাই হয়েছে। Synthetic model endpoint SIGKILL-এর সময় independent action ও readiness সচল ছিল। Actual installed model আলাদা পরীক্ষায় review ও validated L1 proposal দিয়েছে, effect শূন্য। Worker audit log বাস্তবে Collector দিয়ে Loki-তে এবং application spans Tempo-তে পৌঁছেছে।
- **জাজ জিজ্ঞেস করলে:** “Full local incident workflow কার্যকর, কিন্তু cluster effect simulated। Evidence-ভিত্তিক guard ও human checkpoints model-এর বাইরে; database rebuild পুরোনো external action আবার চালায় না। Real backends/model/local Git ও failure checks-এর raw ফল আলাদা করে রাখা আছে।”
- **এখনো বাকি / সমস্যা:** Real GitHub PR/merge, Argo CD target ও production mesh recovery চালানো হয়নি; এগুলোর target/credentials এবং deployment verification দরকার। JSONL producer integration, organiser-ground-truth calibration, positive exemplar-delivery fault matrix ও sustained load/SLA benchmark মাপা হয়নি। J/K-এর supplied evidence পুরো prose cause প্রমাণ করে না; N-তে একটি histogram route আছে। Demo role label authentication নয়; SQLite local store ও process launcher production supervisor নয়। কোনো commit/push করিনি; বর্তমান `Mamun` branch, আগের কাজ ও `problem/` অক্ষত রেখেছি।
