# Progress log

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
