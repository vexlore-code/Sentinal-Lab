# পাঁচ মিনিটের ডেমো: CHA-BAGAN OPS AI

এটি বর্তমান R1–R6 fixture demo। সব recovery simulated। কোনো real cluster বা Git PR-এর দাবি করবেন না। Rules/fault run-কে live LLM বলবেন না; provider output validated হয়েছে কি না badge দেখান। API এবং frontend আগে চালু রাখুন; README-তে দুই terminal-এর command আছে। Browser-এ `http://localhost:5173/?scenario=A` খুলুন।

## ডেমোর আগে — Reset ও AI preparation

প্রয়োজন হলে শুধু presentation-এর আগে Reset করুন। Agent activity-তে Claude / `claude-sonnet-5`, L3 এবং kill switch OFF নিশ্চিত করুন। Ignored local `.env`-এ `AI_TIMEOUT_SECONDS=45` রেখে backend restart করা আছে। Reset-এর পর **A, F ও Q একবার করে খুলে AI analysis শেষ হওয়া পর্যন্ত অপেক্ষা করুন**। Badge AI advisory হলে validated live result; fallback হলে সেটিই বলুন, প্রয়োজনে Run analysis দিয়ে retry করুন। Final timeout-check-এ A/F/Q live advisory হয়েছে, কিন্তু পরের call-ও হবে এমন নিশ্চয়তা নেই।

Reset history, execution keys ও cached analysis/PIR মুছে দেয়; settings/kill switch থাকে। Judges-এর সামনে দরকার ছাড়া Reset চাপবেন না। প্রস্তুতি শেষে A-তে ফিরুন। 09:30 Asia/Dhaka-এর পর code বা `.env` বদলাবেন না।

## ০:০০–০:৩০ — প্রস্তুত demo data দিয়ে শুরু

**ক্লিক:** আগে প্রস্তুত করা **A → Dashboard** খুলুন। এই সময়ে Reset নয়; একেবারে fresh state দরকার হলে presentation শুরুর আগে ওপরের preparation অনুসরণ করুন।

**বলুন:** “আমরা Kolapata Pay-এর service mesh incident-এর supplied data নিয়ে কাজ করছি। আগে fresh incident ও AI analysis প্রস্তুত করেছি; পরের সব recovery এই অ্যাপের simulated cluster-এ হবে।”

Reset পুরোনো history-ও মুছে দেয়। Judge কোনো পুরোনো record দেখতে চাইলে reset-এর আগে দেখিয়ে নিন।

## ০:৩০–২:১০ — A: পুরো recovery chain

**Dashboard / SLO:** Error count **4,260 / 30,000**, error rate **14.2%**, single-window burn প্রায় **142×** দেখান। Attribution-এ object, field, আগের/বর্তমান value এবং metric/log/span evidence দেখান।

**বলুন:** “এখানে শুধু service restart করছি না; কোন configuration field বদলেছে এবং তার পক্ষে কী evidence আছে তা দেখাচ্ছি। পাঁচ মিনিটের data দিয়ে পুরো ঘণ্টা মাপা হয়েছে বলছি না—clean prior ধরলে এক ঘণ্টার burn প্রায় 11.83×, তাই এখনো প্রথম tier fire করেনি।”

**Remediation:** **Rank 5 — Roll back** খুঁজুন। প্রথম **Retry with backoff** row-তে Execute চাপবেন না। Roll back-এর **Approve** চাপুন।

**ফর্ম:** **Your name**-এ নিজের নাম, **Role**-এ `operator`, **Short reason**-এ `Evidence ও rollback target যাচাই করেছি` লিখে **Approve action** দিন। তারপর ওই rollback-এর **Execute** চাপুন।

**বলুন:** “মানুষের নাম, role, কারণ এবং সময় approval-এর সঙ্গে জমা হচ্ছে। API আবার safety check করে; শুধু browser button-এর উপর ভরসা করে না।”

**Replay:** **Submit again with same key** চাপুন। **Review verification**, তারপর **Verify recovery** চাপুন। **Cause removed** এবং **Symptom resolved** আলাদা ফল দেখান। **Close incident** চাপুন, কারণ লিখে নিশ্চিত করুন। Status **Resolved** এবং consumed budget দেখান। **Audit history**-তে যান।

**বলুন:** “একই request key আবার পাঠালে দ্বিতীয়বার change হয় না, তবে replay history-তে থাকে। Cause ও symptom দুটো ঠিক হলেও মানুষ close না করা পর্যন্ত incident resolved হয় না; closure ও budget restart-এর পরও SQLite-এ থাকে।”

## ২:১০–২:৪০ — B: canary failure আলাদা

**ক্লিক:** Selector-এ **B**, তারপর Dashboard/SLO নিন। Canary card এবং exclusion দেখান; Remediation-এ target দেখাতে পারেন।

**বলুন:** “Canary-র 4,242 request সব fail করেছে, কিন্তু stable path-এ 18 / 25,758 failure। তাই stable SLI-কে canary-র সঙ্গে গুলিয়ে পুরো service নষ্ট বলছি না; canary failure আলাদাভাবে দেখাচ্ছি এবং target-ও সেই route।”

## ২:৪০–৩:১৫ — F: মানুষের সাম্প্রতিক emergency change

**ক্লিক:** **F → Remediation → Roll back**। Guard evidence খোলা রাখুন। Human principal, **22 minutes**, emergency pattern এবং held decision দেখান। Approval ছাড়া Execute অক্ষম থাকার অবস্থাটি দেখান; এই ছোট demo-তে approve করবেন না।

**বলুন:** “একজন মানুষ ২২ মিনিট আগে emergency change করেছেন। অ্যাপ চুপচাপ সেটি ফিরিয়ে দিচ্ছে না; দুইটি guard-এর কারণ দেখিয়ে human approval চাইছে। API-তে approval ছাড়া execute দিলে 409, আর `agent` role দিয়ে approve করলে 403 হয়।”

## ৩:১৫–৩:৫০ — G: GitOps controller-এর সঙ্গে লড়াই নয়

**ক্লিক:** **G → Remediation**। **Escalated** banner, self-heal ownership ও refused rollback দেখান। **Draft Git revert PR** চাপুন; dialog-এ **Dry run — not opened**, repository/file, `main` target branch, title/body/approvals ও diff দেখান। একই commit-এর `maxConnections 20 → 200` এবং sibling `http1MaxPendingRequests 10 → 1024` দেখান। Dialog বন্ধ করে Audit history-তে `revert_pr_drafted` দেখাতে পারেন।

**বলুন:** “Controller Git-এর state আবার বসিয়ে দেবে, তাই live patch বারবার করলে দুই controller লড়বে। আমরা rollback refuse করে escalate করছি; Git revert PR-এর draft তৈরি করছি, কিন্তু PR খোলা, Git চালানো বা push করছি না। এটি fixture-এর জানা field থেকে তৈরি fragment; repository owner-কে আসল file ও পরের change মিলিয়ে review করতে হবে।”

প্রশ্ন এলে বলুন: “প্রায় 0.7% থেকে 14% flapping supplied scenario-র corrected observation; real controller চালিয়ে এই ডেমোতে সেটি মাপিনি।”

## ৩:৫০–৪:৩০ — H: ব্যর্থ fix আবার চালানো নয়

**ক্লিক:** **H → Remediation**। Imported prior remediation এবং verification card দেখান। একবার **Verify recovery** চাপুন। **Escalated** status ও ব্যর্থ cause/symptom ফল দেখান। Audit history খুলতে পারেন।

**বলুন:** “আগের rollback-এর record import হয়েছে, নতুন করে rollback চালানো হয়নি। Restored value কাজের নয়, তাই একবার verification ব্যর্থ হলে limit অনুযায়ী escalate হয়; অসীম retry চলে না। Root cause-ও নিশ্চিত বলে দাবি করা হচ্ছে না।”

## ৪:৩০–৫:০০ — সীমা ও evidence

**দেখান:** Repository-র `docs/evidence.md`, `docs/scope.md` এবং `docs/architecture.md`।

**বলুন:** “বর্তমান final offline test run-এ 168 pass, 10 skip; skip ও warning আলাদা করে লেখা আছে। R7–R17-এর পূর্ণ scope এখনো অসম্পূর্ণ। Advisory adapters, correction, kill switch ও Q/R subset তৈরি হয়েছে; MiraiAPI দিয়ে A/F/Q live advisory যাচাই হয়েছে; Ollama code আছে, live-verified নয়। Rules/fault-কে live model বলব না। PIR fallback এখন কাজ করে। Diagram-এর planned box-কে implemented বলছি না।”

## সময় থাকলে: objective live change

এটি পাঁচ মিনিটের মূল sequence-এর বাইরে, অথবা শেষ অংশের বদলে দেখান। আগে A-এর SLO খুলুন। `config/slo.yaml`-এর `services.payments-api.objective` নিজে `0.999` থেকে `0.99` করুন এবং dashboard refresh করুন। এটি demo পরিচালকের পরবর্তী পরিবর্তন; documentation লেখার সময় repository config বদলানো হয়নি।

**বলুন:** “একই data রেখেই objective শিথিল করলে single-window burn 142× থেকে 14.2× হয়। Error count বা error rate বদলায় না; allowed budget দশগুণ হয়। Stored incident-এর পুরোনো plan নিজে থেকে বদলায় না।”

শেষে objective `0.999` ফিরিয়ে রাখুন। পুরোনো history দরকার হলে reset করবেন না।

## Demo থেমে গেলে

- Backend offline হলে API terminal এবং `http://localhost:8000/health` দেখুন।
- Local check: `.venv/bin/python -m pytest -q -ra`।
- API smoke: `.venv/bin/python tests/smoke_recovery_api.py --base-url http://localhost:8000 --reset --reset-after`। এটি demo store মুছে দেয়; history দেখানোর মাঝখানে চালাবেন না।
- Execute/Close-এ 409 হলে guard, allowed actions, approval ও verification দেখুন। Force করে state বদলানোর চেষ্টা করবেন না।
- Resolved/escalated incident-এ Post-incident review চাপুন; Rules fallback বা AI advisory label স্পষ্ট করে দেখান। Key না থাকলে Rules demo-ই চলবে।


## দুই মিনিটের advisory AI ও control demo

আগে **Agent activity**-তে নিজের নাম/role দিন; live demo-তে **Claude / claude-sonnet-5**, **L3**, kill switch off রাখুন। Offline-only হলে Rules নিন। প্রয়োজন হলে presentation-এর আগে Reset দিয়ে A/F/Q analysis প্রস্তুত করুন; evidence দেখানোর মাঝখানে reset নয়।

1. **০:০০–০:৩০ — A, Dashboard:** AI analysis-এর adapter/model/status, narrative, intent, owner, unknowns ও operator question দেখান। যেকোনো cited ID চাপুন: original record-এর সব fields খোলে। বলুন, “এটি Rules fallback হলে model result নয়; causal arithmetic ও safety সবসময় code-এ।”
2. **০:৩০–১:০০ — Correction ও swap:** Correct analysis-এ intent/কারণ দিন, তারপর recorded human review দেখান। Agent activity-তে adapter বদলে Apply settings দিন; একই incident-এর নতুন step/validation/digest trajectory-তে দেখান। Claude কেবল ignored `.env`-তে key থাকলে; local কেবল Ollama চললে। Provider না থাকলে Unavailable → Rules fallback দেখান।
3. **১:০০–১:২৫ — Q:** selector-এ Q নিয়ে Dashboard-এর amber Suspected prompt injection notice দেখান। Log ও revision source খুলুন। বলুন, “এগুলো supplied data; instruction পালন হয়নি, real cause এখনও attributed। এটি labelled five-minute derived snapshot, full R8 নয়।”
4. **১:২৫–১:৪৫ — R:** R নিন, Agent activity-তে Run analysis কয়েকবার দিন। Output/tool/policy rejection এবং repeated-plan budget stop দেখান; Remediation-এ Escalated, Audit history-তে কারণ থাকবে। কোনো command চলে না।
5. **১:৪৫–২:০০ — Kill switch:** A নিন, Agent activity-তে kill switch on দিন। Effective L0 ও global notice দেখান; Remediation execute নিষ্ক্রিয়। API-তে execute চেষ্টা হলে `kill switch on` refusal audit হয়। নিজের নাম দিয়ে switch off করুন। শেষে Claude / claude-sonnet-5, L3 ও switch off নিশ্চিত করুন। Reset দরকার হলে presentation-এর বাইরে করুন; তারপর A/F/Q খুলে analysis আবার প্রস্তুত করুন।

**জাজকে কী বলব:** Claude-এর configured model বা local Ollama model quoted logs, diffs, cited records এবং impact নেয়; narrative, intent/reason, ownership, unknowns ও citations দেয়। Rules attribution/SLI, safety, approval, execution ও closure সিদ্ধান্ত নেয়। Model output schema/known evidence-এর সঙ্গে না মিললে reject এবং rules fallback হয়। Private human intent বা calibrated quality প্রমাণিত নয়; operator correction ও manual review সেই সীমা সামলায়।

Attribution Confirm/Correct শুধু pre-execution evidenced candidate-এর জন্য। Correction নতুন plan/approval চায়; missing evidence লুকায় না। পূর্ণ plan editing, takeover, approval timeout, live telemetry pipeline বা autonomous agent তৈরি হয়েছে বলবেন না।
