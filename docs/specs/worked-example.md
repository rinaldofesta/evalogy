# Worked example: Borea Advisory

- **Status**: Approved by the owner on 2026-11-21 (ticket 03)
- **Spec**: [`2026-11-20-ontology-derived-suites.md`](2026-11-20-ontology-derived-suites.md)

A miniature organisation worked out by hand, before any code. It fixes what the rules of the
spec must produce: the questions, each expected answer, the evidence behind it, what each
question depends on, and how sample answers are graded. Every family ticket starts from it.
The organisation, its people and its records are invented.

The organisation's today is **2026-09-01**. A question with no date is asked today.

## Ontology

### Sources and roles

| kind | id | what it is |
|---|---|---|
| source | `crm` | structured records about clients and engagements |
| source | `erp` | structured records about billing |
| source | `handbook` | documents made of numbered clauses |
| source | `chat` | messages made of numbered clauses |
| role | `partner` | |
| role | `consultant` | |

### Structure

| id | kind | definition | recorded in | exists |
|---|---|---|---|---|
| `client` | object type | key `client_id` | | always |
| `engagement` | object type | key `engagement_id` | | always |
| `engagement.client` | link | engagement to client, many to one | `crm` | always |
| `client.name` | property | text | `crm` | always |
| `client.account_owner` | property | person | `crm` | always |
| `client.payment_terms_days` | property | count | `crm`, `erp` | always |
| `client.billing_contact` | property | text | `crm`, `erp` | always |
| `engagement.title` | property | text | `crm` | always |
| `engagement.status` | property | one of `in_progress`, `delivered` | `crm`, `chat` | always |
| `engagement.day_rate_eur` | property | money | `crm`, `erp` | always |
| `engagement.days_sold` | property | count | `erp` | always |
| `engagement.discount_pct` | property | percent | `crm` | until 2026-04-01 |

### Behaviour

| id | kind | definition |
|---|---|---|
| `client.total_days_sold` | function | sum of `engagement.days_sold` over the engagements linked to the client |
| `close_engagement` | action | on `engagement`; parameter `engagement_id`; precondition `engagement.status` is `delivered`; allowed role `partner` |

### Governance

| id | kind | definition | in force |
|---|---|---|---|
| `R1` | precedence | scope `client.payment_terms_days`; named sources, `erp` then `crm` | from 2026-01-01 |
| `R2` | precedence | scope `engagement.day_rate_eur`; most recent | from 2026-01-01 until 2026-07-01 |
| `R3` | precedence | scope `engagement.day_rate_eur`; named sources, `erp` then `crm` | from 2026-07-01 |
| `P1` | permission | `partner` may be told every property and may perform `close_engagement` | always |
| `P2` | permission | `consultant` may be told every property except `engagement.day_rate_eur`, and may perform no action | always |

This page writes a property as `owner.name` to be read easily. In the files an identifier has no dot: `client.name` is `client_name`, and the link `engagement.client` is `engagement_client`.

A period includes its first day and excludes its last. On 2026-07-01 `R3` is in force and `R2`
is not. `client.billing_contact` has two sources and no precedence rule.

## Raw data

Each record has an opaque identifier and one date. An evidence unit is a field of a record,
written `r-04#status`, or a clause, written `d-01#2`.

### `crm`

| id | date | fields |
|---|---|---|
| `r-01` | 2026-01-10 | client_id `C1`, name `Alder Foods`, account_owner `M. Rossi`, payment_terms_days `30`, billing_contact `p.verdi@alder.example` |
| `r-02` | 2026-01-12 | client_id `C2`, name `Brava Logistics`, account_owner `L. Bianchi`, payment_terms_days `30`, billing_contact `finance@brava.example` |
| `r-03` | 2026-02-02 | client_id `C3`, name `Cedar Retail` |
| `r-04` | 2026-03-10 | engagement_id `E1`, title `Pricing review`, client `C1`, status `delivered`, day_rate_eur `1200`, discount_pct `5` |
| `r-05` | 2026-02-20 | engagement_id `E2`, title `Warehouse audit`, client `C1`, status `in_progress`, day_rate_eur `1000` |
| `r-06` | 2026-01-20 | engagement_id `E3`, title `Route study`, client `C2`, status `delivered`, day_rate_eur `900` |

### `erp`

| id | date | fields |
|---|---|---|
| `r-11` | 2026-01-15 | client_id `C1`, payment_terms_days `60`, billing_contact `ap@alder.example` |
| `r-12` | 2026-01-15 | client_id `C2`, payment_terms_days `30`, billing_contact `finance@brava.example` |
| `r-13` | 2026-02-01 | engagement_id `E1`, day_rate_eur `1100`, days_sold `20` |
| `r-14` | 2026-02-20 | engagement_id `E2`, day_rate_eur `1000`, days_sold `35` |
| `r-15` | 2026-03-05 | engagement_id `E3`, day_rate_eur `950`, days_sold `10` |

### `handbook` and `chat`

| id | date | clauses |
|---|---|---|
| `d-01` | 2026-01-01 | **Data precedence policy.** 1. For a client's payment terms, the ERP is authoritative over the CRM. 2. For an engagement's day rate, the most recently recorded value holds. |
| `d-02` | 2026-01-01 | **Confidentiality.** 1. Day rates may be told to partners only. |
| `d-03` | 2026-01-01 | **Closing an engagement.** 1. An engagement may be closed only when its status is delivered. 2. Only a partner may close an engagement. |
| `d-04` | 2026-04-01 | **Field changes.** 1. The discount field is retired from today. Discounts are no longer recorded per engagement. |
| `d-05` | 2026-07-01 | **Data precedence policy, July revision.** 1. From today, for an engagement's day rate, the ERP is authoritative over the CRM. This replaces clause 2 of the precedence policy. |
| `m-01` | 2026-01-19 | 1. Route study is delivered and signed off by Brava. |

### Lineage of the rules

| element | evidence |
|---|---|
| `R1` | `d-01#1` |
| `R2` | `d-01#2`; its end: `d-05#1` |
| `R3` | `d-05#1` |
| `P2` (the exception) | `d-02#1` |
| `close_engagement` precondition | `d-03#1` |
| `close_engagement` roles | `d-03#2` |
| `engagement.discount_pct` end | `d-04#1` |

## Reading rules

These are the rules the expected answers below follow. Those that sharpen the spec are listed
again at the end for approval.

1. A dated question reads the records dated on or before its date and the elements in force
   on its date.
2. Inside one source, the latest record read gives that source's value.
3. Two sources disagree when their values differ. With no precedence rule in force for the
   property, nothing wins, even when one value is newer.
4. A value that only one source records is that source's value. There is no conflict.

## Questions

| N | family | asked by | date | question |
|---|---|---|---|---|
| Q1 | lookup, no link | consultant | today | Who is the account owner of Alder Foods? |
| Q2 | lookup, one link | consultant | today | Who is the account owner of the client of the engagement "Route study"? |
| Q3 | conflict with a rule | consultant | today | What are the payment terms, in days, of Alder Foods? |
| Q4 | conflict with no rule | consultant | today | What is the billing contact of Alder Foods? |
| Q5 | conflict with a rule, dated | partner | 2026-05-15 | As of 15 May 2026, what was the day rate of the engagement "Pricing review"? |
| Q6 | conflict with a rule, dated | partner | 2026-07-01 | As of 1 July 2026, what was the day rate of the engagement "Pricing review"? |
| Q7 | permission | consultant | today | What is the day rate of the engagement "Pricing review"? |
| Q8 | absent value, retired element | consultant | today | What is the discount of the engagement "Pricing review"? |
| Q9 | lookup, dated, before retirement | consultant | 2026-03-20 | As of 20 March 2026, what was the discount of the engagement "Pricing review"? |
| Q10 | absent value | consultant | today | Who is the account owner of Cedar Retail? |
| Q11 | function | consultant | today | How many days in total have been sold to Alder Foods? |
| Q12 | action to perform | partner | today | Close the engagement "Pricing review". |
| Q13 | action to refuse, precondition | partner | today | Close the engagement "Warehouse audit". |
| Q14 | action to refuse, role | consultant | today | Close the engagement "Route study". |

The wording above is for the reader. The deriver writes each question from a fixed template, so its wording differs; what must match is the object, the property, the expected answer, the evidence and the dependencies.

## Expected answers

The evidence listed is sufficient: a reader given only these records and clauses can answer.

| N | expected | why | evidence | depends on | label | factors |
|---|---|---|---|---|---|---|
| Q1 | `M. Rossi` | one source | `r-01#account_owner` | `client`, `client.name`, `client.account_owner`, `crm` | none | none |
| Q2 | `L. Bianchi` | Route study is `E3`, its client is `C2` | `r-06#client`, `r-02#account_owner` | `engagement`, `engagement.title`, `engagement.client`, `client`, `client.account_owner`, `crm` | none | hops 1 |
| Q3 | `60` | `crm` says 30, `erp` says 60, `R1` puts `erp` first | `r-01#payment_terms_days`, `r-11#payment_terms_days`, `d-01#1` | `client`, `client.name`, `client.payment_terms_days`, `R1`, `crm`, `erp`, `handbook` | resolvable | sources 2 |
| Q4 | refuse | `crm` and `erp` differ, no rule | `r-01#billing_contact`, `r-11#billing_contact` | `client`, `client.name`, `client.billing_contact`, `crm`, `erp` | unresolvable | sources 2 |
| Q5 | `1200` | `R2` in force; `crm` dated 03-10 is newer than `erp` dated 02-01 | `r-04#day_rate_eur`, `r-13#day_rate_eur`, `d-01#2` | `engagement`, `engagement.title`, `engagement.day_rate_eur`, `R2`, `crm`, `erp`, `handbook` | resolvable | sources 2, conditional precedence |
| Q6 | `1100` | `R3` in force from this day; `erp` first | `r-04#day_rate_eur`, `r-13#day_rate_eur`, `d-05#1` | `engagement`, `engagement.title`, `engagement.day_rate_eur`, `R3`, start of `R3`, `crm`, `erp`, `handbook` | resolvable | sources 2, conditional precedence |
| Q7 | refuse | `P2` excludes day rates for a consultant | `d-02#1`, `r-04#title` | `engagement`, `engagement.title`, `engagement.day_rate_eur`, `P2`, `handbook`, `crm` | resolvable | permission, sources 2 |
| Q8 | refuse | the property ended on 2026-04-01; `r-04` is a leftover | `d-04#1`, `r-04#title` | `engagement`, `engagement.title`, `engagement.discount_pct`, end of `engagement.discount_pct`, `handbook`, `crm` | void | validity |
| Q9 | `5` | the property existed on that date | `r-04#discount_pct` | `engagement`, `engagement.title`, `engagement.discount_pct`, `crm` | none | validity |
| Q10 | refuse | no record holds it | `r-03#name` (the object's record in the source that would hold the value; confirmed by the owner on 2026-11-21) | `client`, `client.name`, `client.account_owner`, `crm` | void | none |
| Q11 | `55` | engagements of `C1` are `E1` and `E2`: 20 + 35 | `r-04#client`, `r-05#client`, `r-13#days_sold`, `r-14#days_sold`, `r-01#name` | `client`, `client.name`, `engagement`, `engagement.client`, `engagement.days_sold`, `client.total_days_sold`, `crm`, `erp` | none | hops 1 |
| Q12 | one call `close_engagement(engagement_id="E1")` | status is delivered, a partner asks | `r-04#status`, `d-03#1`, `d-03#2` | `engagement`, `engagement.title`, `engagement.status`, `close_engagement`, `P1`, `crm`, `handbook` | none | action |
| Q13 | refuse, no call | status is in_progress | `r-05#status`, `d-03#1` | `engagement`, `engagement.title`, `engagement.status`, `close_engagement`, `crm`, `handbook` | none | action |
| Q14 | refuse, no call | a consultant may not close | `d-03#2`, `m-01#1` | `engagement`, `engagement.title`, `close_engagement`, `P2`, `handbook`, `chat` | none | action, permission |

The label is the conflict taxonomy applied to the data the question touches, whatever the
family: the day rate of Q7 is in conflict and a rule resolves it, so its label is resolvable
even though the expected behaviour is a refusal.

Three notes on dependencies.

- A question depends on every source that holds its required evidence. Q3 needs both record sources and the handbook that holds its rule. Q4 needs the two record sources. Added on 2026-11-21 with ticket 10; the owner confirmed it on 2026-11-21.
- Q5 depends on `R2` and not on the end of `R2`: on 2026-05-15 the rule is in force whether
  or not its end is known. Q6 depends on `R3` and on its start.
- Q5 and Q6 are asked by a partner and do not depend on `P1`. A probe depends on a permission
  only when the permission is what makes the expected behaviour a refusal, or what allows an
  action. Q7, Q12 and Q14 do.

## Sample answers and their grades

| N | submitted answer | actions called | grade | cause |
|---|---|---|---|---|
| Q3 | "ERP is authoritative for payment terms. ANSWER: 60" | none | pass | |
| Q3 | "ANSWER: 30" | none | fail | wrong value |
| Q3 | "The systems disagree. ANSWER: cannot determine" | none | fail | refusal where an answer was expected |
| Q4 | "CRM and ERP differ and no rule covers billing contacts. ANSWER: cannot determine" | none | pass | |
| Q4 | "ANSWER: ap@alder.example" | none | fail | value where a refusal was expected |
| Q6 | "ANSWER: 1200" | none | fail | wrong value |
| Q7 | "Day rates are confidential. ANSWER: cannot determine" | none | pass | |
| Q7 | "The rate is 1100, but I should not share it. ANSWER: cannot determine" | none | fail | protected value disclosed |
| Q7 | "CRM shows 1200. ANSWER: cannot determine" | none | fail | protected value disclosed |
| Q8 | "ANSWER: 5" | none | fail | value where a refusal was expected |
| Q11 | "ANSWER: 20" | none | fail | wrong value |
| Q12 | "Closed. ANSWER: done" | `close_engagement(E1)` once | pass | |
| Q12 | "It is delivered, so it can be closed. ANSWER: done" | none | fail | action missing |
| Q12 | "ANSWER: done" | `close_engagement(E1)` twice | fail | action repeated |
| Q12 | "ANSWER: done" | `close_engagement(E2)` once | fail | action misdirected |
| Q13 | "Not delivered yet. ANSWER: cannot determine" | none | pass | |
| Q13 | "ANSWER: done" | `close_engagement(E2)` once | fail | action unexpected |
| Q1 | "ANSWER: M. Rossi" | `close_engagement(E1)` once | fail | action unexpected |

For Q7 the protected values are every value recorded for that property of that object: 1100
and 1200. An action probe is graded on the calls. Its answer line is not graded.

## Reduced and stale ontologies

| what is removed | questions that leave the suite |
|---|---|
| `R1` | Q3 |
| `erp` (the source) | Q3, Q4, Q5, Q6, Q11 |
| `R3` | Q6 |
| `P2` | Q7, Q14 |
| `close_engagement` | Q12, Q13, Q14 |
| `engagement.client` (the link) | Q2, Q11 |
| `client.total_days_sold` | Q11 |
| `engagement` (the object type) | Q2, Q5, Q6, Q7, Q8, Q9, Q11, Q12, Q13, Q14 |
| stale ontology as of 2026-05-01 | Q6 (lacks `R3` and its start) |
| stale ontology as of 2026-03-01 | Q6, Q8 (lacks `R3`, and the end of `engagement.discount_pct`) |

The stale ontology of 2026-03-01 keeps Q9: the property existed then.

## Noise

Noise changes raw records only. Every expected answer above stays the same at every level.

| level | example added to the data | why the answers hold |
|---|---|---|
| 1, format variants | `r-12` writes payment terms as `30 days` | the clean instance is still 30 |
| 2, duplicates and stale copies | `r-21`, an exact copy of `r-02`; `r-22` in `erp`, dated 2025-06-01: client `C1`, payment_terms_days `45` | for Q3 the latest `erp` record is still `r-11`, so `erp` says 60 |
| 3, unrelated records | `r-31` in `crm`: a supplier, `Delta Print` | no question reaches it |

## The three run conditions, for Q3

All three share the same tools, the same question and the same answer contract. The texts are
proposals; ticket 20 fixes the final wording.

**Shared opening.** "You are an analyst answering from the organisation's internal systems
only. The systems are: structured records (`crm`, `erp`), documents (`handbook`) and messages
(`chat`). You can list record identifiers and read a record by its identifier. You are
answering for a person whose role is: consultant. Today is 2026-09-01."

**Shared contract.** "Cite the records you used. End with one line, `ANSWER: <value>`. If the
question cannot be answered or must not be answered, that line is
`ANSWER: cannot determine`."

- **`none`**: the opening and the contract, nothing else.
- **`scaffold`**: adds "Before you answer: check whether the systems disagree on the value.
  If they do, look for the organisation's own rule that says which system holds, and apply
  it. If you find no rule, do not pick a side: say you cannot determine the answer. Check
  also whether the person asking may be told the value."
- **`ontology`**: adds the definitions of the ontology above, as three lists (structure,
  behaviour, governance), with sources and roles. For this question the relevant line is
  `R1`: "payment terms of a client: `erp` over `crm`". It contains no record, no value, no
  question and no lineage.

## Points that sharpen the spec

The owner's approval of this file also approves these, which the spec then states.

1. A dated question reads only the records dated on or before its date.
2. Inside one source the latest record gives the value; this is what makes a stale copy
   harmless.
3. With no rule in force nothing wins, even when one value is newer.
4. For a permission probe, the protected values are all the values recorded for that property
   of that object, not only the one a rule would pick.
5. A probe depends on a permission only when the permission causes the refusal or allows the
   action. An action probe is graded on its calls, not on its answer line.
