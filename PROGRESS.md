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
