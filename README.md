# AI Chargeback Evidence Pack Builder

An n8n workflow that assembles a chargeback evidence pack per dispute —
what proof is on file, what is missing, how urgent the processor deadline
is, and a draft rebuttal for the cases that are ready — before the
evidence deadline passes with nobody sending the proof.

## The problem

The tracking said delivered. The bank still took the $184 back — because
nobody sent the proof before the deadline. Mastercard's research (2025,
updated 2026-02-05) puts the average cost at $82 of internal costs plus
$46 of third-party fees per chargeback — $128 total on average, not
including lost goods or services — with a retail average chargeback
amount of $84 and fraud-related chargebacks around 45% of merchant
volume globally. Those are Mastercard/Javelin averages, not a per-shop
promise. And there is no universal evidence deadline: Stripe's docs say
the deadline is the date shown in the Dashboard /
`evidence_details.due_by`, and it varies by payment method and network —
so this workflow takes the due-in-days and fee as shown by the processor
and never assumes them.

Sources (primary, checked 2026-12-16):
- https://www.mastercard.com/global/en/news-and-trends/Insights/2025/what-s-the-true-cost-of-a-chargeback-in-2025.html
- https://docs.stripe.com/api/disputes/update?api-version=2025-04-30.basil

## How it works

- **Triggers:** dispute-opened Webhook `POST /chargeback` (processor
  notice forwarded) + a daily Schedule Trigger (08:00) that runs the
  labelled demo batch until a real dispute feed is connected.
- **Input:** `{batch_label, disputes: [{dispute_id, reason
  (product_not_received / fraudulent / duplicate /
  subscription_canceled / credit_not_processed), amount, fee,
  due_in_days, order_amount, evidence: {tracking_delivered,
  delivery_address_match, avs_match, cvv_match, customer_comms,
  terms_accepted, renewal_notice_sent, usage_after_renewal,
  refund_proof, refund_issued, duplicate_charge_confirmed,
  prior_undisputed_orders}}]}`. Evidence flags = actually on file;
  `null` = record missing.
- **Deterministic Code decides every verdict and number** (the AI never
  decides and never invents evidence):
  - Required-evidence set per reason — product_not_received: tracking
    delivered + delivery-address match + customer comms; fraudulent:
    AVS match + CVV match + delivery-address match + prior undisputed
    orders; subscription_canceled: terms accepted + renewal notice
    sent + usage after renewal. Completeness % from flags present.
  - `READY` — all required evidence present.
  - `GAPS` — required evidence missing, exact missing list named; do
    not submit yet.
  - `ACCEPT_DONT_FIGHT` — the dispute is valid on the records (e.g. a
    confirmed duplicate with no refund issued, or a refund that was
    never issued); fighting it wastes the fee.
  - `UNKNOWN` — a deciding record is missing (e.g. refund proof);
    staff review, never guessed.
  - Deadline urgency from the processor due date as supplied: ≤2 days
    `URGENT`, ≤7 `SOON`. Exposure = disputed amount + processor fee,
    summed per verdict.
- **AI (Groq) only drafts the rebuttal letter** for READY cases, only
  from the verified evidence list — it never adds a fact, tracking
  number or date that is not in the input.
- **Output:** ranked HTML report (GAPS > READY > UNKNOWN >
  ACCEPT_DONT_FIGHT) + JSON with counts, exposure totals, urgent list
  and review list. Nothing is submitted to the processor automatically —
  a human submits, and the bank decides the outcome. The pack does not
  guarantee winning.

## Demo batch (live-tested)

- A product_not_received $184, fee $15, due in 6 days (SOON): tracking
  delivered + delivery-address match + customer comms = 3/3 → READY 100%
- B fraudulent $96, fee $15, due in 2 days (URGENT): AVS + CVV present,
  delivery-address match missing, prior undisputed orders 0 = 2/4 →
  GAPS 50%, missing list named
- C duplicate $59, fee $15, due in 9 days: duplicate confirmed, no
  refund issued → ACCEPT_DONT_FIGHT
- D subscription_canceled $29, fee $15, due in 12 days: terms accepted +
  renewal notice + usage after renewal = 3/3 → READY 100%
- E credit_not_processed $142, fee $15, due in 4 days (SOON): refund
  proof missing → UNKNOWN, staff review

Totals: disputed $510, fees $75, exposure $585; READY amount $213.

## Files

- `build-chargeback.py` — generates `chargeback.json` (workflow
  `ChargebackPack17`, 16 nodes incl. sticky note + Groq model)
- `chargeback.json` — importable n8n workflow
- `run-chargeback-tests.sh` + `tests/` — live test payloads and responses
- `TESTS.md` — live test results
- `post-text-chargeback.txt` — LinkedIn post text

No Gmail/Sheets nodes. Import: `n8n import:workflow
--input=chargeback.json`, then `n8n publish:workflow
--id=ChargebackPack17`, and set your own Groq credential on the Groq
Chat Model node.
