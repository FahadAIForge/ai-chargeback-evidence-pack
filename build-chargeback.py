#!/usr/bin/env python3
"""Build the AI Chargeback Evidence Pack Builder n8n workflow JSON.

A chargeback lands, the proof exists somewhere, and nobody assembles it
before the processor's evidence deadline. Trigger: dispute-opened webhook
POST /chargeback (processor notice forwarded) + a daily Schedule Trigger
that runs the labelled demo batch until a real dispute feed is connected.
Input per dispute: dispute id, reason (product_not_received / fraudulent /
duplicate / subscription_canceled / credit_not_processed), disputed
amount, dispute fee as shown by the processor, evidence due-in-days as
shown by the processor (never assumed - Stripe docs: the deadline is the
date in the Dashboard / evidence_details.due_by and varies by payment
method and network), order amount, and evidence flags actually on file.
Deterministic Code decides every verdict and number (AI never decides,
never invents evidence): required-evidence set per reason, completeness %,
READY (all required present), GAPS (missing list named, do not submit
yet), ACCEPT_DONT_FIGHT (dispute valid on the records, e.g. confirmed
duplicate with no refund issued - fighting wastes the fee), UNKNOWN (a
deciding record missing, e.g. refund proof - staff review, never
guessed). Deadline urgency from the processor due date: <=2 days URGENT,
<=7 SOON. Exposure = disputed amount + processor fee, summed per verdict.
AI (Groq) drafts the rebuttal letter ONLY for READY cases, only from the
verified evidence list - never adds a fact, tracking number or date not
in the input. Nothing is submitted to the processor automatically; a
human submits. The pack never claims to win - the bank decides.
No Gmail/Sheets nodes.

Verified framing (primary sources checked 2026-12-16): Mastercard
(2025, updated 2026-02-05) - merchants incur on average $82 internal
costs + $46 third-party fees per chargeback ($128 total, not including
lost goods/services); retail average chargeback amount $84;
fraud-related chargebacks around 45% of merchant volume globally.
Averages only, not a per-shop promise. Stripe docs - evidence deadline
is the Dashboard / evidence_details.due_by date; no universal deadline.
Demo fixtures verified 2026-12-16: A product_not_received $184 READY
100% SOON (due 6d); B fraudulent $96 GAPS 50% URGENT (due 2d);
C duplicate $59 ACCEPT_DONT_FIGHT; D subscription_canceled $29 READY
100%; E credit_not_processed $142 UNKNOWN (refund proof missing).
Totals disputed $510, fees $75, exposure $585, READY amount $213.
"""
import json
import uuid

WORKFLOW_ID = "ChargebackPack17"
WORKFLOW_NAME = "AI Chargeback Evidence Pack Builder"
WEBHOOK_PATH = "chargeback"
GROQ_CREDENTIAL_ID = "7JX1ltl0qs1xrSEY"
WEBHOOK_ID = "c7a1f2d9-4b6e-4a8c-9d3f-2e5b8a1c6f47"


def nid():
    return str(uuid.uuid4())


VALIDATE_JS = """const body = $json.body || $json;
// Schedule Trigger runs carry no batch: fall back to the labelled demo
// batch so the daily run is runnable as-is. In live use the dispute-opened
// webhook forwards the processor notice instead. due_in_days and fee are
// taken as shown by the processor - never assumed (Stripe: the evidence
// deadline is the Dashboard / evidence_details.due_by date and varies).
const DEMO_DISPUTES = [
  {dispute_id: 'A', reason: 'product_not_received', amount: 184, fee: 15, due_in_days: 6, order_amount: 184, evidence: {tracking_delivered: true, delivery_address_match: true, customer_comms: true}},
  {dispute_id: 'B', reason: 'fraudulent', amount: 96, fee: 15, due_in_days: 2, order_amount: 96, evidence: {avs_match: true, cvv_match: true, delivery_address_match: false, prior_undisputed_orders: 0}},
  {dispute_id: 'C', reason: 'duplicate', amount: 59, fee: 15, due_in_days: 9, order_amount: 59, evidence: {duplicate_charge_confirmed: true, refund_issued: false, refund_proof: false}},
  {dispute_id: 'D', reason: 'subscription_canceled', amount: 29, fee: 15, due_in_days: 12, order_amount: 29, evidence: {terms_accepted: true, renewal_notice_sent: true, usage_after_renewal: true}},
  {dispute_id: 'E', reason: 'credit_not_processed', amount: 142, fee: 15, due_in_days: 4, order_amount: 142, evidence: {refund_proof: null, customer_comms: true}}
];
const batch_label = (body.batch_label || 'Demo dispute batch').toString().trim();
const source = Array.isArray(body.disputes) ? 'webhook' : 'schedule-demo';
const disputes = Array.isArray(body.disputes) ? body.disputes : DEMO_DISPUTES;
if (!disputes.length) throw new Error('Invalid batch: disputes must be a non-empty array');
disputes.forEach(function(d, i) {
  if (!d || !d.dispute_id || !d.reason) throw new Error('Invalid batch: dispute #' + (i + 1) + ' needs dispute_id and reason');
});
return [{json: {batch_label, source, disputes}}];
"""

NORMALISE_JS = """const d = $json;
function num(v) { return (typeof v === 'number' && isFinite(v)) ? v : null; }
function flag(v) { return v === true ? true : (v === false ? false : null); }
const REASONS = ['product_not_received', 'fraudulent', 'duplicate', 'subscription_canceled', 'credit_not_processed'];
const disputes = d.disputes.map(function(x) {
  const e = x.evidence || {};
  return {
    dispute_id: x.dispute_id.toString().trim(),
    reason: REASONS.indexOf(x.reason) !== -1 ? x.reason : 'unknown_reason',
    amount: num(x.amount),
    fee: num(x.fee),
    due_in_days: num(x.due_in_days),
    order_amount: num(x.order_amount),
    evidence: {
      tracking_delivered: flag(e.tracking_delivered),
      delivery_address_match: flag(e.delivery_address_match),
      avs_match: flag(e.avs_match),
      cvv_match: flag(e.cvv_match),
      customer_comms: flag(e.customer_comms),
      terms_accepted: flag(e.terms_accepted),
      renewal_notice_sent: flag(e.renewal_notice_sent),
      usage_after_renewal: flag(e.usage_after_renewal),
      refund_proof: flag(e.refund_proof),
      refund_issued: flag(e.refund_issued),
      duplicate_charge_confirmed: flag(e.duplicate_charge_confirmed),
      prior_undisputed_orders: num(e.prior_undisputed_orders)
    }
  };
});
return [{json: Object.assign({}, d, {disputes})}];
"""

CHECK_JS = """const d = $json;
function r2(n) { return Math.round(n * 100) / 100; }
function money(v) { return '$' + v.toLocaleString('en-US'); }
// Deterministic evidence checks - AI never touches these verdicts or
// numbers and never invents evidence. Required-evidence set per reason:
// product_not_received: tracking delivered + delivery-address match +
// customer comms. fraudulent: AVS match + CVV match + delivery-address
// match + prior undisputed orders (>0). subscription_canceled: terms
// accepted + renewal notice sent + usage after renewal.
// Deciding-record reasons: duplicate - confirmed duplicate with no
// refund issued = ACCEPT_DONT_FIGHT (valid on the records, fighting
// wastes the fee); confirmed but refund proof on file = READY; deciding
// record missing = UNKNOWN. credit_not_processed - refund proof on file
// = READY; refund explicitly never issued = ACCEPT_DONT_FIGHT; refund
// proof record missing = UNKNOWN, staff review, never guessed.
// READY = all required present; GAPS = required missing, exact list
// named, do not submit yet. Urgency from the processor due date as
// supplied: <=2 days URGENT, <=7 SOON, else OK; missing due date =
// urgency UNKNOWN (deadline never assumed). Exposure = amount + fee.
// One item per dispute.
const REQUIRED = {
  product_not_received: ['tracking_delivered', 'delivery_address_match', 'customer_comms'],
  fraudulent: ['avs_match', 'cvv_match', 'delivery_address_match', 'prior_undisputed_orders'],
  subscription_canceled: ['terms_accepted', 'renewal_notice_sent', 'usage_after_renewal']
};
function present(e, key) {
  if (key === 'prior_undisputed_orders') return e.prior_undisputed_orders !== null && e.prior_undisputed_orders > 0;
  return e[key] === true;
}
return d.disputes.map(function(x) {
  const e = x.evidence;
  const urgency = x.due_in_days === null ? 'UNKNOWN'
    : (x.due_in_days <= 2 ? 'URGENT' : (x.due_in_days <= 7 ? 'SOON' : 'OK'));
  const exposure = (x.amount !== null && x.fee !== null) ? r2(x.amount + x.fee) : null;
  const base = Object.assign({}, x, {
    urgency: urgency, exposure: exposure,
    required_evidence: [], present_evidence: [], missing_evidence: [],
    completeness_pct: null, note: null, rebuttal_draft: null
  });
  if (x.amount === null || x.fee === null || x.reason === 'unknown_reason') {
    return {json: Object.assign({}, base, {
      verdict: 'UNKNOWN',
      note: 'Disputed amount, processor fee or a recognised reason is missing - refused to judge. Staff review the processor notice.'
    })};
  }
  if (x.reason === 'duplicate') {
    if (e.duplicate_charge_confirmed === null) {
      return {json: Object.assign({}, base, {
        verdict: 'UNKNOWN', required_evidence: ['duplicate_charge_confirmed'],
        missing_evidence: ['duplicate_charge_confirmed'],
        note: 'Whether the duplicate charge is real has not been checked on the records - staff review before deciding. Never guessed.'
      })};
    }
    if (e.duplicate_charge_confirmed === true && e.refund_proof !== true) {
      return {json: Object.assign({}, base, {
        verdict: 'ACCEPT_DONT_FIGHT', required_evidence: ['refund_proof'],
        present_evidence: ['duplicate_charge_confirmed'], missing_evidence: ['refund_proof'],
        completeness_pct: 0,
        note: 'Duplicate charge confirmed on the records and no refund issued - the dispute is valid. Accept it; fighting wastes the ' + money(x.fee) + ' fee on top of the ' + money(x.amount) + '.'
      })};
    }
    if (e.duplicate_charge_confirmed === true && e.refund_proof === true) {
      return {json: Object.assign({}, base, {
        verdict: 'READY', required_evidence: ['refund_proof'],
        present_evidence: ['duplicate_charge_confirmed', 'refund_proof'], missing_evidence: [],
        completeness_pct: 100,
        note: 'Duplicate was real but refund proof is on file - evidence pack ready for a human to submit.'
      })};
    }
    return {json: Object.assign({}, base, {
      verdict: 'READY', required_evidence: ['duplicate_charge_confirmed'],
      present_evidence: ['duplicate_charge_confirmed'], missing_evidence: [],
      completeness_pct: 100,
      note: 'Records checked: no duplicate charge found - evidence pack ready for a human to submit.'
    })};
  }
  if (x.reason === 'credit_not_processed') {
    if (e.refund_proof === true) {
      return {json: Object.assign({}, base, {
        verdict: 'READY', required_evidence: ['refund_proof'],
        present_evidence: ['refund_proof'], missing_evidence: [],
        completeness_pct: 100,
        note: 'Refund proof is on file - evidence pack ready for a human to submit.'
      })};
    }
    if (e.refund_issued === false) {
      return {json: Object.assign({}, base, {
        verdict: 'ACCEPT_DONT_FIGHT', required_evidence: ['refund_proof'],
        present_evidence: [], missing_evidence: ['refund_proof'],
        completeness_pct: 0,
        note: 'Records show the refund was never issued - the dispute is valid. Accept it and issue the refund; fighting wastes the ' + money(x.fee) + ' fee.'
      })};
    }
    return {json: Object.assign({}, base, {
      verdict: 'UNKNOWN', required_evidence: ['refund_proof'],
      present_evidence: [], missing_evidence: ['refund_proof'],
      note: 'Refund proof record is missing - cannot tell whether the credit was processed. Staff review, never guessed.'
    })};
  }
  const required = REQUIRED[x.reason];
  const have = required.filter(function(k) { return present(e, k); });
  const missing = required.filter(function(k) { return !present(e, k); });
  const pct = Math.round(have.length / required.length * 100);
  if (!missing.length) {
    return {json: Object.assign({}, base, {
      verdict: 'READY', required_evidence: required, present_evidence: have,
      missing_evidence: [], completeness_pct: 100,
      note: 'All ' + required.length + ' required evidence items on file (' + have.join(', ') + ') - pack ready for a human to submit before the deadline.'
    })};
  }
  return {json: Object.assign({}, base, {
    verdict: 'GAPS', required_evidence: required, present_evidence: have,
    missing_evidence: missing, completeness_pct: pct,
    note: 'Only ' + have.length + '/' + required.length + ' required evidence items on file (' + pct + '%). Missing: ' + missing.join(', ') + '. Do not submit yet - gather the missing proof first.'
  })};
});
"""

PARSE_DRAFT_JS = """// AI Agent output {output: '<json>'} per READY dispute - recover the
// rebuttal draft and re-attach it to the checked dispute (matched by
// dispute_id, falling back to the ready-item order). Verdict, evidence
// list and every number always come from Check Evidence, never the AI.
// The draft is for a human to review and submit - nothing auto-submits.
const checked = $('Check Evidence').all().map(function(i) { return i.json; });
let ready = [];
try { ready = $('Ready Cases').all().map(function(i) { return i.json; }); } catch (e) { ready = []; }
function textOf(raw) {
  if (typeof raw === 'string') return raw.trim();
  if (raw && typeof raw === 'object') return (raw.output || raw.text || raw.message || '').toString().trim();
  return '';
}
let raw = textOf($json.output);
raw = raw.replace(/```json/gi, '').replace(/```/g, '').trim();
let parsed = null;
try { parsed = JSON.parse(raw); } catch (e) {
  const m = raw.match(/\\{[\\s\\S]*\\}/);
  if (m) { try { parsed = JSON.parse(m[0]); } catch (e2) { parsed = null; } }
}
const id = parsed && parsed.dispute_id ? parsed.dispute_id.toString().trim() : null;
let base = id ? checked.find(function(t) { return t.dispute_id === id; }) : null;
if (!base && typeof $itemIndex === 'number' && ready[$itemIndex]) {
  const fid = ready[$itemIndex].dispute_id;
  base = checked.find(function(t) { return t.dispute_id === fid; }) || ready[$itemIndex];
}
if (!base) throw new Error('Rebuttal parse failed: AI output did not name a checked dispute: ' + raw.slice(0, 200));
let draft = parsed && parsed.rebuttal_draft ? parsed.rebuttal_draft.toString().trim() : '';
const fallback = 'Dispute ' + base.dispute_id + ' (' + base.reason + ', $' + base.amount + '): the following verified evidence is on file - '
  + base.present_evidence.join(', ') + '. ' + (base.note || '')
  + ' Draft for human review - a person submits the evidence pack; nothing is submitted automatically and the bank decides the outcome.';
return {json: Object.assign({}, base, {rebuttal_draft: draft || fallback})};
"""

RANK_JS = """const meta = $('Validate Batch').first().json;
// Merge Results appends READY (with AI rebuttal drafts), GAPS,
// ACCEPT_DONT_FIGHT and UNKNOWN branches. Dedupe by dispute_id, rank by
// verdict (GAPS first - proof to gather before the deadline - then READY,
// UNKNOWN, ACCEPT_DONT_FIGHT), urgency inside a verdict, exposure desc.
const seen = {};
const disputes = [];
$input.all().forEach(function(i) {
  const t = i.json;
  if (t && t.dispute_id && !seen[t.dispute_id]) { seen[t.dispute_id] = true; disputes.push(t); }
});
if (!disputes.length) throw new Error('Rank failed: no disputes reached the report');
const vOrder = {GAPS: 0, READY: 1, UNKNOWN: 2, ACCEPT_DONT_FIGHT: 3};
const uOrder = {URGENT: 0, SOON: 1, OK: 2, UNKNOWN: 3};
disputes.sort(function(a, b) {
  const byVerdict = vOrder[a.verdict] - vOrder[b.verdict];
  if (byVerdict !== 0) return byVerdict;
  const byUrgency = uOrder[a.urgency] - uOrder[b.urgency];
  if (byUrgency !== 0) return byUrgency;
  const ae = a.exposure === null ? -1 : a.exposure;
  const be = b.exposure === null ? -1 : b.exposure;
  if (be !== ae) return be - ae;
  return a.dispute_id.localeCompare(b.dispute_id);
});
disputes.forEach(function(t, i) { t.rank = i + 1; });
function r2(n) { return Math.round(n * 100) / 100; }
function sum(list, key) { return r2(list.reduce(function(s, t) { return s + (t[key] || 0); }, 0)); }
function ofVerdict(v) { return disputes.filter(function(t) { return t.verdict === v; }); }
const totals = {
  disputed: sum(disputes, 'amount'),
  fees: sum(disputes, 'fee'),
  exposure: sum(disputes, 'exposure'),
  ready_amount: sum(ofVerdict('READY'), 'amount'),
  ready_exposure: sum(ofVerdict('READY'), 'exposure'),
  gaps_exposure: sum(ofVerdict('GAPS'), 'exposure'),
  accept_exposure: sum(ofVerdict('ACCEPT_DONT_FIGHT'), 'exposure'),
  unknown_exposure: sum(ofVerdict('UNKNOWN'), 'exposure')
};
return [{json: {
  batch_label: meta.batch_label,
  source: meta.source,
  disputes: disputes,
  ranking: disputes.map(function(t) { return t.dispute_id; }),
  counts: {
    ready: ofVerdict('READY').length,
    gaps: ofVerdict('GAPS').length,
    accept_dont_fight: ofVerdict('ACCEPT_DONT_FIGHT').length,
    unknown: ofVerdict('UNKNOWN').length
  },
  totals: totals,
  urgent_list: disputes.filter(function(t) { return t.urgency === 'URGENT'; })
    .map(function(t) { return t.dispute_id + ' ' + t.reason + ' (' + t.verdict + ', due in ' + t.due_in_days + 'd)'; }),
  ready_list: ofVerdict('READY').map(function(t) { return t.dispute_id; }),
  gaps_list: ofVerdict('GAPS').map(function(t) { return t.dispute_id + ' missing ' + t.missing_evidence.join(', '); }),
  review_list: ofVerdict('UNKNOWN').map(function(t) { return t.dispute_id + ' ' + t.reason; }),
  accept_list: ofVerdict('ACCEPT_DONT_FIGHT').map(function(t) { return t.dispute_id; })
}}];
"""

BUILD_REPORT_JS = """const d = $json;
function esc(v) {
  return (v === null || v === undefined ? '-' : v.toString())
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}
function money(v) { return v === null || v === undefined ? '-' : '$' + v.toLocaleString('en-US'); }
const rows = d.disputes.map(function(t) {
  const draft = t.rebuttal_draft ? '<br><em>' + esc(t.rebuttal_draft) + '</em>' : (t.note ? '<br><em>' + esc(t.note) + '</em>' : '');
  return '<tr><td>' + t.rank + '</td><td>' + esc(t.dispute_id) + '</td><td>' + esc(t.reason) + '</td><td>' + money(t.amount) + '</td><td>' + money(t.fee) + '</td><td>' + money(t.exposure) + '</td><td>' + (t.due_in_days === null ? '-' : t.due_in_days + 'd') + ' ' + t.urgency + '</td><td>' + t.verdict + '</td><td>' + (t.completeness_pct === null ? '-' : t.completeness_pct + '%') + '</td><td>present: ' + esc(t.present_evidence.join(', ') || 'none') + '<br>missing: ' + esc(t.missing_evidence.join(', ') || 'none') + draft + '</td></tr>';
}).join('');
const html = '<!DOCTYPE html><html><head><meta charset="utf-8"><title>Chargeback Evidence Packs - ' + esc(d.batch_label) + '</title></head><body>'
  + '<h1>Chargeback Evidence Packs</h1>'
  + '<p>' + esc(d.batch_label) + ' | READY: ' + d.counts.ready + ' | GAPS: ' + d.counts.gaps + ' | ACCEPT_DONT_FIGHT: ' + d.counts.accept_dont_fight + ' | UNKNOWN: ' + d.counts.unknown + '</p>'
  + '<p><strong>Disputed ' + money(d.totals.disputed) + ' + fees ' + money(d.totals.fees) + ' = exposure ' + money(d.totals.exposure) + '. READY amount ' + money(d.totals.ready_amount) + '.</strong> Urgent (due in 2 days or less): ' + (d.urgent_list.length ? esc(d.urgent_list.join(', ')) : 'none') + '. Staff review: ' + (d.review_list.length ? esc(d.review_list.join(', ')) : 'none') + '.</p>'
  + '<table border="1" cellpadding="6"><tr><th>Rank</th><th>Dispute</th><th>Reason</th><th>Amount</th><th>Fee</th><th>Exposure</th><th>Due</th><th>Verdict</th><th>Complete</th><th>Evidence checklist / draft</th></tr>' + rows + '</table>'
  + '<p><small>Deterministic code decides: required-evidence set per reason, completeness %, READY / GAPS (missing list named, do not submit yet) / ACCEPT_DONT_FIGHT (dispute valid on the records - fighting wastes the fee) / UNKNOWN (deciding record missing, staff review, never guessed). Deadline urgency uses the due-in-days as shown by the processor (<=2 URGENT, <=7 SOON) - the deadline varies by payment method and network and is never assumed. Exposure = disputed amount + processor fee. AI only drafts the rebuttal for READY cases from the verified evidence list; it never decides, never invents evidence. Nothing is submitted automatically - a human submits, and the bank decides the outcome. The pack does not guarantee winning.</small></p>'
  + '</body></html>';
return [{json: Object.assign({}, d, {report_html: html})}];
"""

LOG_JS = """const d = $json;
return [{json: {
  logged: true,
  batch_label: d.batch_label,
  source: d.source,
  counts: d.counts,
  totals: d.totals,
  urgent_list: d.urgent_list,
  review_list: d.review_list,
  summary: 'Chargeback packs ' + d.batch_label + ': ' + d.counts.ready + ' READY, ' + d.counts.gaps + ' GAPS, ' + d.counts.accept_dont_fight + ' ACCEPT_DONT_FIGHT, ' + d.counts.unknown + ' UNKNOWN; exposure $' + d.totals.exposure + '.'
}}];
"""

DRAFT_PROMPT = (
    "={{ '<context>You draft a short chargeback rebuttal letter for one READY dispute. Deterministic code decided the verdict from the evidence actually on file - you did NOT decide it. Use ONLY the verified evidence list given; never invent a fact, tracking number, date, name or amount that is not in the input. The bank decides the outcome - never claim the dispute will be won.</context>'"
    " + '<task>Return ONLY one JSON object, no markdown, no fences, no commentary, with flat keys: dispute_id, rebuttal_draft.</task>'"
    " + '<input>Dispute id: ' + $json.dispute_id + ' | Reason: ' + $json.reason + ' | Disputed amount: $' + $json.amount + ' | Order amount: $' + $json.order_amount + ' | Verified evidence on file: ' + $json.present_evidence.join(', ') + ' | Completeness: ' + $json.completeness_pct + '% | Note: ' + $json.note + '</input>'"
    " + '<rules>dispute_id must be exactly the dispute id given. rebuttal_draft: under 90 words, polite and factual, addressed to the dispute reviewer. State the reason, list only the verified evidence items given (in plain words), and ask for the chargeback to be reversed on that evidence. Never add a tracking number, date, carrier, name or any fact not in the input. Never promise or claim a win. End with exactly: Draft for human review - a person submits this evidence pack; nothing is submitted automatically and the bank decides the outcome.</rules>' }}"
)

STICKY = """## AI Chargeback Evidence Pack Builder (demo batch - schedule runs labelled demo)
The tracking said delivered. The bank still took the $184 back - because nobody sent the proof before the deadline. Dispute-opened Webhook POST /chargeback (processor notice forwarded: {batch_label, disputes:[{dispute_id, reason, amount, fee, due_in_days, order_amount, evidence:{...flags actually on file}}]}) + daily Schedule (08:00, demo batch until a real dispute feed is connected). Fee and due-in-days are taken as shown by the processor - the evidence deadline varies by payment method/network (Stripe due_by) and is never assumed. Deterministic Code decides every verdict/number: required-evidence set per reason (not-received: tracking + address match + comms; fraudulent: AVS + CVV + address match + prior undisputed orders; subscription: terms + renewal notice + usage), completeness %, READY / GAPS (missing list named, do not submit yet) / ACCEPT_DONT_FIGHT (valid on the records, e.g. confirmed duplicate, no refund - fighting wastes the fee) / UNKNOWN (deciding record missing, e.g. refund proof - staff review, never guessed). Urgency <=2d URGENT, <=7d SOON. Exposure = amount + fee, per verdict. AI (Groq) drafts the rebuttal ONLY for READY, only from the verified evidence list - never invents evidence. Nothing auto-submitted; a human submits; the bank decides - the pack never claims to win."""


def switch_rule(status):
    return {
        "conditions": {
            "options": {"caseSensitive": True, "leftValue": "",
                        "typeValidation": "loose", "version": 2},
            "conditions": [{
                "id": str(uuid.uuid4()),
                "leftValue": "={{ $json.verdict }}",
                "rightValue": status,
                "operator": {"type": "string", "operation": "equals"},
            }],
            "combinator": "and",
        },
        "renameOutput": True,
        "outputKey": status,
    }


def node(name, ntype, version, x, y, params, extra=None):
    n = {"id": nid(), "name": name, "type": ntype, "typeVersion": version,
         "position": [x, y], "parameters": params}
    if extra:
        n.update(extra)
    return n


def build():
    nodes = [
        node("README Note", "n8n-nodes-base.stickyNote", 1, 0, 0,
             {"color": 4, "content": STICKY, "height": 400, "width": 680}),
        node("Daily Schedule (08:00 demo)", "n8n-nodes-base.scheduleTrigger", 1.2, 0, 460,
             {"rule": {"interval": [{"field": "cronExpression",
                                     "expression": "0 8 * * *"}]}},
             {"notes": "Daily chargeback pack check 08:00. Runs the labelled demo batch until a real dispute feed is connected; live disputes arrive on the webhook."}),
        node("Dispute Webhook", "n8n-nodes-base.webhook", 2, 0, 680,
             {"httpMethod": "POST", "options": {}, "path": WEBHOOK_PATH,
              "responseMode": "responseNode"},
             {"notes": "POST disputes here (JSON): {batch_label: 'Today disputes', disputes: [{dispute_id: 'A', reason: 'product_not_received', amount: 184, fee: 15, due_in_days: 6, order_amount: 184, evidence: {tracking_delivered: true, delivery_address_match: true, customer_comms: true}}, ...]}. Fee and due_in_days as shown by the processor - deadline never assumed. Evidence flags = actually on file; null = record missing.",
              "webhookId": WEBHOOK_ID}),
        node("Validate Batch", "n8n-nodes-base.code", 2, 280, 560,
             {"jsCode": VALIDATE_JS}),
        node("Normalise Disputes", "n8n-nodes-base.code", 2, 520, 560,
             {"jsCode": NORMALISE_JS}),
        node("Check Evidence", "n8n-nodes-base.code", 2, 760, 560,
             {"jsCode": CHECK_JS}),
        node("Route by Verdict", "n8n-nodes-base.switch", 3.2, 1000, 560,
             {"mode": "rules",
              "rules": {"values": [switch_rule("READY"), switch_rule("GAPS"),
                                   switch_rule("ACCEPT_DONT_FIGHT"),
                                   switch_rule("UNKNOWN")]},
              "options": {"fallbackOutput": "extra",
                          "renameFallbackOutput": True,
                          "fallbackOutputKey": "UNKNOWN"}}),
        node("Ready Cases", "n8n-nodes-base.merge", 3, 1240, 300,
             {"mode": "append", "numberInputs": 1, "options": {}}),
        node("AI Rebuttal Draft", "@n8n/n8n-nodes-langchain.agent", 3.1, 1480, 300,
             {"promptType": "define", "text": DRAFT_PROMPT,
              "options": {"systemMessage": "You draft one short rebuttal letter per READY dispute, only from the verified evidence list given. Never invent evidence. Return ONLY the JSON object - no markdown, no fences, no extra commentary."}}),
        node("Parse Rebuttal Draft", "n8n-nodes-base.code", 2, 1720, 300,
             {"jsCode": PARSE_DRAFT_JS, "mode": "runOnceForEachItem"}),
        node("Merge Results", "n8n-nodes-base.merge", 3, 1960, 560,
             {"mode": "append", "numberInputs": 4, "options": {}}),
        node("Rank & Summarise", "n8n-nodes-base.code", 2, 2200, 560,
             {"jsCode": RANK_JS}),
        node("Build Evidence Report", "n8n-nodes-base.code", 2, 2440, 560,
             {"jsCode": BUILD_REPORT_JS}),
        node("Respond — Evidence Report", "n8n-nodes-base.respondToWebhook", 1.1, 2680, 560,
             {"respondWith": "text",
              "responseBody": "={{ JSON.stringify($json) }}",
              "options": {"responseHeaders": {"entries": [
                  {"name": "Content-Type", "value": "application/json; charset=utf-8"}]}}}),
        node("Log Run Summary", "n8n-nodes-base.code", 2, 2920, 560,
             {"jsCode": LOG_JS}),
        node("Groq Chat Model", "@n8n/n8n-nodes-langchain.lmChatGroq", 1, 1480, 60,
             {"model": "openai/gpt-oss-120b",
              "options": {"temperature": 0.3, "maxTokensToSample": 8000}},
             {"credentials": {"groqApi": {"id": GROQ_CREDENTIAL_ID, "name": "Groq account"}}}),
    ]

    connections = {}
    for src, dst, inp in [
        ("Daily Schedule (08:00 demo)", "Validate Batch", 0),
        ("Dispute Webhook", "Validate Batch", 0),
        ("Validate Batch", "Normalise Disputes", 0),
        ("Normalise Disputes", "Check Evidence", 0),
        ("Check Evidence", "Route by Verdict", 0),
        ("Ready Cases", "AI Rebuttal Draft", 0),
        ("AI Rebuttal Draft", "Parse Rebuttal Draft", 0),
        ("Parse Rebuttal Draft", "Merge Results", 0),
        ("Merge Results", "Rank & Summarise", 0),
        ("Rank & Summarise", "Build Evidence Report", 0),
        ("Build Evidence Report", "Respond — Evidence Report", 0),
        ("Respond — Evidence Report", "Log Run Summary", 0),
    ]:
        connections.setdefault(src, {"main": [[]]})
        connections[src]["main"][0].append({"index": inp, "node": dst, "type": "main"})
    # Switch: READY -> AI rebuttal branch; GAPS, ACCEPT_DONT_FIGHT and
    # UNKNOWN (+ fallback) bypass the AI.
    connections["Route by Verdict"] = {"main": [
        [{"index": 0, "node": "Ready Cases", "type": "main"}],
        [{"index": 1, "node": "Merge Results", "type": "main"}],
        [{"index": 2, "node": "Merge Results", "type": "main"}],
        [{"index": 3, "node": "Merge Results", "type": "main"}],
        [{"index": 3, "node": "Merge Results", "type": "main"}],
    ]}
    connections["Groq Chat Model"] = {"ai_languageModel": [
        [{"index": 0, "node": "AI Rebuttal Draft", "type": "ai_languageModel"}],
    ]}

    return {"id": WORKFLOW_ID, "active": True, "connections": connections,
            "name": WORKFLOW_NAME, "nodes": nodes, "pinData": {},
            "settings": {"executionOrder": "v1"}}


if __name__ == "__main__":
    wf = build()
    out = "/home/hatch/workspace/projects/ai-chargeback-evidence-pack/chargeback.json"
    with open(out, "w") as f:
        json.dump(wf, f, indent=1, ensure_ascii=False)
    print("wrote", out, "nodes:", len(wf["nodes"]), "id:", wf["id"])
    print("webhookId:", WEBHOOK_ID)
