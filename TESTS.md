# AI Chargeback Evidence Pack Builder — live tests

Workflow `ChargebackPack17`, active=1, 16 nodes (incl. sticky + Groq
model), Daily Schedule (08:00, labelled demo batch) + dispute-opened
webhook POST `/chargeback` (tested on localhost
`http://localhost:5678/webhook/chargeback`). Public tunnel
`https://chuck-jumbo-compress.ngrok-free.dev/` stayed HTTP 404 all
morning through repeated foreground repairs (localhost recovered to
200 each time, then flapped) — the 20:15 PST prep run must recover the
tunnel for the editor screenshot and re-verify one public webhook call
with the no-AI T3 payload before posting.
Built early 2026-12-17 morning per standing order (preview sent
2026-12-16 afternoon, silence = build); NOT published to
LinkedIn/GitHub — tonight's 21:00 PST run does that.
DB backup before import:
`~/workspace/n8n-stack/database.sqlite.bak-2026-12-17-chargeback`
(consistent sqlite backup of `~/.n8n/database.sqlite`).
Import method: `n8n import:workflow --input=chargeback.json` (CLI
deactivated it — known issue), then `n8n publish:workflow
--id=ChargebackPack17`. Verified after server applied it: active=1,
activeVersionId = versionId, triggerCount 2, webhook_entity row
(chargeback, POST) present. Screenshot prep cron
`chargeback-screenshot-prep-20261217` scheduled for today 20:15 PST.

## Status: live tests 5/5 PASS (T3/T4 morning + T2/T1/T5 re-run 20:15 PST prep)

IMPORTANT for the 20:15 prep / 21:00 post run: the three AI-branch
tests (T2/T1/T5) could NOT complete in the morning build session —
the Groq chat-completions POST was denied by this session's
read-only-preparation policy (execution error: 403
`proactivity_read_only_preparation` / `policy_denied`, "Forbidden -
perhaps check your credentials?"). That is a session policy block,
not a workflow or credential fault: the same Groq credential and
agent pattern passed live yesterday (Nexus). Before publishing,
re-run T2, then T1, then T5 live (75s+ apart, via
`run-chargeback-tests.sh T2` etc. on localhost or the tunnel),
verify the numbers below and that rebuttal drafts invent no
evidence, and only then may the "live tests 5/5" claim be restored
to the post text. The staged post text currently makes NO 5/5
claim. If the AI branch still fails tonight, publish only with the
honest staged text or hold the post — never claim tests that did
not run.

Screenshot not taken in this session (no live-browser access in the
build subagent, tunnel down) — the 20:15 PST prep run must take the
single wide white/light editor shot, tight-cropped 2922x1080, saved
as
`~/workspace/linkedin/staged/2026-12-17-chargeback-evidence-pack/chargeback-wide-1080.jpg`
(+ copy to `~/workspace/projects/ai-chargeback-evidence-pack/`), and
eye-check it before publishing. Do not publish without it.
Editor: open the workflow on the tunnel URL, zoom-to-fit, cloud
browser screenshot (PDF page-save crops — avoid). Cloud browser
only, never Fahad's device browser.

## Results (2026-12-17, PST)

| Test | Time | HTTP | Result |
|---|---|---|---|
| T3 URGENT gaps only (run first, no AI) | 07:58:53, 0s | 200 | PASS live: G fraudulent $210+$20=$230 GAPS 50% URGENT due 1d, missing cvv_match + delivery_address_match; B fraudulent $96+$15=$111 GAPS 50% URGENT due 2d, missing delivery_address_match + prior_undisputed_orders. Counts gaps 2. Totals disputed $306, fees $35, exposure $341. No AI branch. |
| T4 valid duplicate accept (no AI) | 07:58:53, 1s | 200 | PASS live: H duplicate $75+$15=$90 ACCEPT_DONT_FIGHT SOON due 5d; C duplicate $59+$15=$74 ACCEPT_DONT_FIGHT OK due 9d. Counts accept 2. Totals disputed $134, fees $30, exposure $164. No AI branch. |
| T2 all READY (AI) | 07:58:55, 3s | 500 | BLOCKED: Groq POST denied by session read-only policy (403 policy_denied). Expected: A/D/F all READY 100%, disputed $355, fees $45, exposure $400, ready_amount $355, 3 rebuttal drafts inventing nothing. Deterministic part verified offline exact. |
| T1 full preview batch (AI) | 08:00:13, 0s | 500 | BLOCKED: same Groq policy denial. Expected exact vs preview: A $184 READY 100% SOON due 6d exposure $199; B $96 GAPS 50% URGENT due 2d exposure $111; C $59 ACCEPT_DONT_FIGHT exposure $74; D $29 READY 100% OK exposure $44; E $142 UNKNOWN SOON due 4d exposure $157. Totals disputed $510, fees $75, exposure $585, READY amount $213. Ranking B > A > D > E > C. Verified offline exact (Node harness over all Code nodes). |
| T5 UNKNOWN + deadline boundary (AI) | 08:01:28, 0s | 000 | BLOCKED: n8n had flapped down again (localhost 000) on top of the Groq policy block. Expected: E credit_not_processed $142 UNKNOWN URGENT due 2d (boundary: due-in-2 = URGENT); A $184 READY 100% URGENT due 2d; I product_not_received $88 GAPS 67% SOON due 3d, missing delivery_address_match. Totals disputed $414, fees $45, exposure $459, ready_amount $184. Ranking I > A > E. Verified offline. |

Expected values recomputed offline (Node harness over Validate /
Normalise / Check Evidence / Rank / Report / Log + parse-draft
fallback) before import; T1 matched the preview exactly, no
corrections vs preview. Groq calls were spaced 75s+ between AI
tests.
Rules: required-evidence set per reason; READY = all required
present; GAPS = missing list named, do not submit yet;
ACCEPT_DONT_FIGHT = dispute valid on the records (confirmed
duplicate with no refund issued, or refund never issued);
UNKNOWN = deciding record missing (refund proof / duplicate check),
staff review, never guessed. Urgency from processor due-in-days as
supplied: ≤2 URGENT, ≤7 SOON; deadline never assumed. Exposure =
amount + fee, summed per verdict. Rank GAPS > READY > UNKNOWN >
ACCEPT_DONT_FIGHT, urgency then exposure inside a verdict.
Verified framing (primary, checked 2026-12-16): Mastercard (2025,
updated 2026-02-05) — on average $82 internal costs + $46
third-party fees per chargeback ($128 total, excl. lost
goods/services); retail average chargeback $84; fraud-related
around 45% of merchant volume globally. Averages only. Stripe docs
— evidence deadline is the Dashboard / evidence_details.due_by
date, varies by payment method and network; no universal deadline
claimed. AI drafts rebuttal only for READY, only from the verified
evidence list; never claim the pack wins (bank decides), never
auto-submit.
Post text: `post-text-chargeback.txt` in the staged folder and here
(hook "The tracking said delivered. The bank still took the $184
back — because nobody sent the proof before the deadline.", CTA DM
"CHARGEBACK"; Mastercard averages framing, Stripe deadline framing,
live-tests-5/5 line restored after AI re-run 20:15 PST prep, no win/auto-submit
claim).

## Prep re-run 2026-12-17 20:15 PST — AI tests PASS, 5/5 complete
Stack was down at entry (localhost 000, tunnel 404); foreground
repair.sh restored both to HTTP 200 (cached ngrok .deb, STACK OK).
AI tests re-run live on localhost, spaced 75s+:
- T2 20:15:42 PST HTTP 200 10s PASS: READY 3, disputed $355, fees $45,
  exposure $400, ready_amount $355; A/F/D all READY 100%; 3 rebuttal
  drafts, no invented tracking numbers, dates or facts.
- T1 20:17:07 PST HTTP 200 5s PASS: A $184 READY 100% SOON due 6d,
  B $96 GAPS 50% URGENT due 2d, C $59 ACCEPT_DONT_FIGHT,
  D $29 READY 100%, E $142 UNKNOWN; totals disputed $510 / fees $75 /
  exposure $585 / READY amount $213; ranking B>A>D>E>C; drafts invent nothing.
- T5 20:18:27 PST HTTP 200 2s PASS: I $88 GAPS 67% SOON due 3d,
  A $184 READY 100% URGENT due 2d, E $142 UNKNOWN URGENT due 2d;
  totals $414/$45/$459, ready_amount $184; ranking I>A>E; draft invents nothing.
With T3/T4 morning PASS, live tests are 5/5. Post text updated in both
dirs with the live-tests-5/5 line. Fresh test-T2/T1/T5-response.json
copied to both tests/ folders.
Public webhook re-verified: POST T3 payload to
https://chuck-jumbo-compress.ngrok-free.dev/webhook/chargeback
HTTP 200, counts gaps 2 / ready 0 / accept_dont_fight 0 / unknown 0,
disputed $306, fees $35, exposure $341, no AI branch.
