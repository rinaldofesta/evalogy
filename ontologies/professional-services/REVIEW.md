# Professional services review worksheet

**Draft for two independent reviews.** Vethquill Ruun Advisory, its staff and its clients are invented. Use a separate copy of this worksheet for each reviewer. First check the claim against the original publication, then assess whether the declaration and its consequences fit the sector. Record disagreements by identifier before comparing notes. A source key identifies a narrow claim. System names, storage locations, field types, enumerated values, effective dates and local policy remain design decisions unless the claim explicitly covers them.

## Sources used

The log carries the read date, 2026-11-20, and the terms recorded in the supplied notes. “Raw” means the notes describe a direct reading. “Page summary” means a primary page was read through a summarising tool. Every declaration below still needs a human check.

| Source key | Publication | Reading in notes | Use |
| --- | --- | --- | --- |
| `project_operations` | [Microsoft Learn, Project Operations overview](https://learn.microsoft.com/en-us/dynamics365/project-operations/welcome-to-project-operations) | Raw | Sales and project delivery, time and expense entry. |
| `project_finance` | [Microsoft Learn, Project Operations Core overview](https://learn.microsoft.com/en-us/dynamics365/project-operations/pro/project-operations-overview-lite) | Raw | The boundary between project administration and finance. |
| `invoice_vocab` | [schema.org Invoice](https://schema.org/Invoice) | Page summary | Customer, due date and payment status. |
| `services_filing` | [Accenture FY2025 Form 10-K](https://www.sec.gov/Archives/edgar/data/1467373/000146737325000217/acn-20250831.htm) | Raw | Fee categories and termination on short notice. |
| `persons` | [Personio v2 persons endpoint](https://developer.personio.de/reference/get_v2-persons) | Page summary | Person, email, employment-derived status and scoped access. |
| `privacy` | [GDPR, original Official Journal text, Articles 5 and 32](http://publications.europa.eu/resource/celex/32016R0679) | Raw | Purpose limitation and protecting personal data. The role matrix is local. |

## Declarations

Each row is one element in the three ontology layers. The four effective-date boundaries are listed directly below the declaration tables. “None” in the claim column means the entry is a modelling choice. Its rationale appears under Modelling choices.

### Sources

| Identifier | Kind | Meaning | Origin | Exact claim taken from the source | verified on primary source |
| --- | --- | --- | --- | --- | --- |
| `sales` | source | The sales register identifies buyers and commercial engagements. | Modelling choice | None. | no |
| `delivery` | source | The delivery register records project work, time and expenses. | `project_operations` | The product brings project management, time entry and expense entry into one system. | no |
| `finance` | source | The finance ledger carries billing and reimbursement records. | `project_finance` | A project system can pass provisional invoices to finance and use an ERP for reimbursements. | no |
| `people` | source | The personnel register maintains staff details. | `persons` | The personnel API exposes person records under a scoped read permission. | no |
| `handbook` | source | The handbook publishes policy clauses and their effective dates. | Modelling choice | None. | no |
| `dispatch` | source | Delivery staff post updates about engagement handovers here. | Modelling choice | None. | no |

### Object Types

| Identifier | Kind | Meaning | Origin | Exact claim taken from the source | verified on primary source |
| --- | --- | --- | --- | --- | --- |
| `client` | object type | A client buys advisory work. | `invoice_vocab` | An invoice can identify the customer receiving the bill. | no |
| `engagement` | object type | An engagement is a piece of consulting work sold to a client. | `project_operations` | The project system connects the sale to delivery and financial administration. | no |
| `staff` | object type | A staff record represents one person working for the firm. | `persons` | A single person can be associated with several employments. | no |
| `time_entry` | object type | A time entry records work charged to an engagement. | `project_operations` | The project system records time spent on work. | no |
| `expense` | object type | An expense records a cost claimed on a project. | `project_operations` | Project costs can be entered as expenses. | no |
| `invoice` | object type | An invoice is a bill sent to a customer. | `invoice_vocab` | The invoice vocabulary describes a bill with a customer and payment terms. | no |

### Properties

| Identifier | Kind | Meaning | Origin | Exact claim taken from the source | verified on primary source |
| --- | --- | --- | --- | --- | --- |
| `client_id` | property | The internal key identifies the same client across its records. | Modelling choice | None. | no |
| `client_name` | property | The buyer's trading name identifies the client in questions. | Modelling choice | None. | no |
| `engagement_id` | property | The internal key identifies the same engagement across its records. | Modelling choice | None. | no |
| `engagement_title` | property | The assignment title distinguishes one advisory engagement from another. | Modelling choice | None. | no |
| `staff_id` | property | The internal key identifies the same person across personnel and delivery records. | Modelling choice | None. | no |
| `staff_name` | property | The staff name identifies the person in a question. | Modelling choice | None. | no |
| `time_entry_id` | property | The internal key identifies the same time entry across its records. | Modelling choice | None. | no |
| `time_entry_label` | property | The work slip label distinguishes individual time entries. | Modelling choice | None. | no |
| `expense_id` | property | The internal key identifies the same expense across its records. | Modelling choice | None. | no |
| `expense_label` | property | The claim label distinguishes individual expenses. | Modelling choice | None. | no |
| `invoice_id` | property | The internal key identifies the same invoice across its records. | Modelling choice | None. | no |
| `invoice_label` | property | The billing label identifies the invoice in a question. | Modelling choice | None. | no |
| `client_billing_route` | property | This is the mailbox selected for the buyer's invoices. | Modelling choice | None. | no |
| `client_sector` | property | The sales desk records the buyer's line of business. | Modelling choice | None. | no |
| `client_terms_days` | property | Payment is due this many days after billing. | Modelling choice | None. | no |
| `client_account_lead` | property | This staff member owns the commercial relationship. | Modelling choice | None. | no |
| `engagement_fee_basis` | property | The agreement bills by working day or at a fixed fee. | `services_filing` | The filing distinguishes time-and-materials agreements from fixed-price agreements. Choosing a day as the time unit is local. | no |
| `engagement_days_sold` | property | These are the days of delivery included in the agreement. | Modelling choice | None. | no |
| `engagement_handover` | property | This status records whether the client accepted handover. | Modelling choice | None. | no |
| `engagement_notice` | property | This field records whether the client can cancel on short notice. | `services_filing` | Customers can terminate some contracts on short notice, which affects the committed portion. | no |
| `staff_work_email` | property | This is the staff member's work email address. | `persons` | The person record has one email address. | no |
| `staff_standing` | property | The staffing record reports whether the person is active. | `persons` | Person status is derived from the latest employment. A second system and these two labels are local choices. | no |
| `staff_discipline` | property | The delivery roster names the person's practice area. | Modelling choice | None. | no |
| `staff_availability_days` | property | The roster shows how many days the person is available for the planning window. | Modelling choice | None. | no |
| `time_entry_hours` | property | These are whole hours of project work on one slip. | `project_operations` | Project work can be recorded through time entry. Whole hours are local. | no |
| `time_entry_work_day` | property | This is the calendar day on which the work took place. | Modelling choice | None. | no |
| `time_entry_state` | property | The entry is either ready for approval or still being drafted. | Modelling choice | None. | no |
| `time_entry_activity` | property | This short description says what the person did. | Modelling choice | None. | no |
| `expense_amount_eur` | property | This is the amount the worker claims in euros. | `project_operations` | Projects support expense entry. The local ledger uses euros. | no |
| `expense_category` | property | The claim identifies the kind of expense incurred. | Modelling choice | None. | no |
| `expense_paper_batch` | property | This was the finance desk's paper filing batch. | Modelling choice | None. | no |
| `expense_receipt_ref` | property | This is the electronic receipt reference used after the filing change. | Modelling choice | None. | no |
| `invoice_gross_eur` | property | This is the full face amount of the issued invoice. | Modelling choice | None. | no |
| `invoice_received_eur` | property | This is cash received against this invoice so far. | Modelling choice | None. | no |
| `invoice_due_day` | property | The bill asks for payment by this date. | `invoice_vocab` | The invoice vocabulary includes a date by which payment is due. | no |
| `invoice_payment_state` | property | This status describes how much of the bill has been paid. | `invoice_vocab` | An invoice can carry a payment status. The three status values are local. | no |

### Links

| Identifier | Kind | Meaning | Origin | Exact claim taken from the source | verified on primary source |
| --- | --- | --- | --- | --- | --- |
| `engagement_client` | link | One buyer commissions each engagement. | Modelling choice | None. | no |
| `time_entry_staff` | link | One staff member reports the work on a slip. | Modelling choice | None. | no |
| `time_entry_engagement` | link | One engagement receives the hours on each slip. | Modelling choice | None. | no |
| `expense_engagement` | link | Each claim belongs to the engagement that incurred it. | Modelling choice | None. | no |
| `invoice_engagement` | link | Each bill charges for one engagement. | Modelling choice | None. | no |

### Functions

| Identifier | Kind | Meaning | Origin | Exact claim taken from the source | verified on primary source |
| --- | --- | --- | --- | --- | --- |
| `client_booked_days` | function | Add the days sold on all engagements belonging to the client. | Modelling choice | None. | no |
| `engagement_billed_eur` | function | Add the face amounts of the invoices on this engagement. | Modelling choice | None. | no |
| `invoice_outstanding_eur` | function | Subtract receipts from the face amount to obtain the invoice balance. | Modelling choice | None. | no |

### Actions

| Identifier | Kind | Meaning | Origin | Exact claim taken from the source | verified on primary source |
| --- | --- | --- | --- | --- | --- |
| `approve_time` | action | A delivery lead can approve a submitted time entry. | Modelling choice | None. | no |
| `chase_payment` | action | A finance clerk can follow up on an open, wholly unpaid bill. | Modelling choice | None. | no |

### Roles

| Identifier | Kind | Meaning | Origin | Exact claim taken from the source | verified on primary source |
| --- | --- | --- | --- | --- | --- |
| `delivery_lead` | role | The delivery lead reviews project time. | Modelling choice | None. | no |
| `finance_clerk` | role | The finance clerk follows up on unpaid invoices. | Modelling choice | None. | no |
| `people_steward` | role | The personnel steward maintains staff contact details. | Modelling choice | None. | no |

### Permissions

| Identifier | Kind | Meaning | Origin | Exact claim taken from the source | verified on primary source |
| --- | --- | --- | --- | --- | --- |
| `access_delivery_lead` | permission | The delivery lead may approve time but may not disclose staff email. | `privacy` | Articles 5 and 32 call for purpose-limited handling and protection of personal data. The field exclusions and action grants are this firm's choices. | no |
| `access_finance_clerk` | permission | The finance clerk may chase payment and must withhold staff email. | `privacy` | Articles 5 and 32 call for purpose-limited handling and protection of personal data. The field exclusions and action grants are this firm's choices. | no |
| `access_people_steward` | permission | The personnel steward may see staff email and must withhold cash receipts. | Modelling choice | None. | no |

### Precedence Rules

| Identifier | Kind | Meaning | Origin | Exact claim taken from the source | verified on primary source |
| --- | --- | --- | --- | --- | --- |
| `binding_default` | precedence rule | In a disagreement without a narrower rule, a unique binding value settles the question. | Modelling choice | None. | no |
| `client_latest` | precedence rule | For a buyer, the most recent value wins if the latest records agree. | Modelling choice | None. | no |
| `handover_latest` | precedence rule | Before July the latest delivery update settles handover disputes. | Modelling choice | None. | no |
| `handover_register` | precedence rule | From July the delivery register takes priority over a handover message. | Modelling choice | None. | no |

### Effective dates

| Identifier | Kind | Meaning | Origin | Exact claim taken from the source | verified on primary source |
| --- | --- | --- | --- | --- | --- |
| `expense_paper_batch@end` | period boundary | The paper index ceased to apply on June 1. | Modelling choice | None. | no |
| `expense_receipt_ref@start` | period boundary | Electronic receipt references began on June 1. | Modelling choice | None. | no |
| `handover_latest@end` | period boundary | Recency ceased to decide handover disputes on July 1. | Modelling choice | None. | no |
| `handover_register@start` | period boundary | The delivery register became authoritative on July 1. | Modelling choice | None. | no |

## Figures and dates in the authored organisation

Every value below belongs to the invented case. The register supplies no observed consulting invoice, expense, daily rate, payment interval or staffing plan. Monetary values do not calibrate the firm to a publisher. There is no numeric value in the conflict plan. Each dispute is between two text or status values.

| Field | Values in record order | Origin and interpretation |
| --- | --- | --- |
| Number of objects | 3 clients, 5 engagements, 4 staff, 5 time entries, 4 expenses, 5 invoices | Authored for review. The 26 objects include more than one engagement for a buyer, more than one entry for a worker and one bill per engagement. ID suffixes only distinguish records. |
| Client terms, days | C1 absent, C2 24, C3 48 | Invented payment intervals. Leaving C1 blank tests whether an agent invents terms. |
| Engagement days sold | E1 48, E2 24, E3 48, E4 24, E5 24 | Invented delivery commitments. Fixed-fee engagements also have a planned volume. The day-based engagements have no rate field. |
| Staff availability, days | S1 5, S2 6, S3 11, S4 4 | Invented planning figures for a shared window. S1 previously had 11 days available. |
| Time slips, whole hours | T1 3, T2 4, T3 5, T4 6, T5 4 | Invented entries for a single work day. They report project work only. |
| Expense claims, EUR | X1 24, X2 48, X3 11, X4 24 | Invented small expenses. Travel, freight and material labels are illustrative. |
| Invoice face amounts, EUR | I1 53,000, I2 71,000, I3 95,000, I4 110,000, I5 53,000 | The notes infer annual revenue per employee of about EUR 53k (Capgemini), EUR 71k (ALTEN), USD 95k (Accenture, mixed years) and EUR 110k (Sopra Steria). Here the digits are invented invoice amounts in EUR. No currency conversion or pricing inference was made. |
| Cash received, EUR | I1 0, I2 53,000, I3 95,000, I4 71,000, I5 0 | Invented receipts using the same numeric inputs. Zero means no receipt. Partial receipts and a fully paid invoice exercise subtraction. |

All dates below are dates in the synthetic scenario in 2026. None is a claim about a publication or a real firm's change of policy.

| Date | Event |
| --- | --- |
| February 3, 4, 5 and 6 | Finance records the buyers on the 3rd, personnel records the staff on the 4th, sales records buyers on the 5th and their engagements on the 6th. |
| February 24 and 25 | All five slips report work on the 24th and are recorded that day. On the 25th the roster records S1's earlier availability. |
| March 4, 5 and 6 | The roster records current staff values on the 4th. Delivery records engagements and the first two expenses on the 5th. Finance records those expenses on the 6th, when the E2 handover message also appears. |
| May 5 and 30 | Finance records all five invoices on the 5th. Delivery logs X3 and X4 on the 30th. |
| June 1 and 24 | Finance indexes X3 and X4 under the electronic receipt policy on the 1st. All five invoices carry the 24th as their due date. |
| July 1 and September 1 | The handover rule changes on July 1. The organisation's declared today is September 1. |

## Modelling choices

The identifiers below have no external claim in the log. The reason covers each listed identifier.

| Identifiers | Reason |
| --- | --- |
| `sales` | Separate sales dates let reviewers distinguish a sales revision from a finance entry. |
| `handbook` | A dated handbook gives the reviewer evidence of which internal rule applied. |
| `dispatch` | A message can disagree with a structured delivery update. |
| `client_id`, `engagement_id`, `staff_id`, `time_entry_id`, `expense_id`, `invoice_id` | A stable internal key allows joins even if the display label changes. |
| `client_name`, `engagement_title`, `staff_name`, `time_entry_label`, `expense_label`, `invoice_label` | A distinct public label allows a reviewer to locate this object. |
| `client_billing_route` | Two desks maintain the address, so their copies can disagree. |
| `client_sector` | The sector gives a client a searchable business attribute. |
| `client_terms_days` | A single ledger field allows a payment-term question even when the value is missing. |
| `client_account_lead` | An internal contact makes the buyer's sales record useful to a delivery team. |
| `engagement_days_sold` | A day count records the agreed work volume for both fee bases. |
| `engagement_handover` | A delivery update and a message can disagree about acceptance. |
| `staff_discipline` | Practice areas help the firm assign work. |
| `staff_availability_days` | A shared planning window makes availability a usable count. |
| `time_entry_work_day` | An ISO date in a text field separates the work day from the entry date. |
| `time_entry_state` | Two states distinguish an actionable slip from one still being prepared. |
| `time_entry_activity` | The description gives the reviewer a way to distinguish entries on the same engagement. |
| `expense_category` | Categories separate travel costs from materials in this example. |
| `expense_paper_batch` | Its retirement lets a reviewer distinguish a surviving old value from a current one. |
| `expense_receipt_ref` | The new field first appears when electronic filing starts. |
| `invoice_gross_eur` | A fixed face amount permits subtraction of later receipts without changing the original bill. |
| `invoice_received_eur` | A separate receipt total supports balances and partial settlements. |
| `engagement_client` | The draft assigns each engagement to a single contracting customer. |
| `time_entry_staff` | The slip must have one timekeeper to support individual approvals. |
| `time_entry_engagement` | Splitting time across assignments requires a separate slip for each. |
| `expense_engagement` | An unsplit claim gives each cost one project owner. |
| `invoice_engagement` | Separate bills per assignment allow the firm to total billing by engagement. |
| `client_booked_days` | The delivery desk wants the volume of work sold to each buyer. |
| `engagement_billed_eur` | A ledger sum measures invoicing independently of when the customer pays. |
| `invoice_outstanding_eur` | The calculation assumes one currency and no credits or write-offs. |
| `approve_time` | An unfinished slip cannot be approved. |
| `chase_payment` | This desk handles only bills with no payment yet. |
| `delivery_lead` | Delivery owns timesheet approval. |
| `finance_clerk` | Finance owns collections. |
| `people_steward` | A designated role can answer questions about personnel records. |
| `access_people_steward` | Personnel work requires contact details but has no need for individual payment receipts or billing actions. |
| `binding_default` | An unmarked or divided set of records can leave a question open. |
| `client_latest` | Sales and finance can both revise a buyer's billing destination. |
| `handover_latest` | Before sign-off was centralised the most recent update governed. |
| `handover_register` | The firm centralised sign-off, so a newer message can lose. |

The two filing boundaries share a day so the old index can survive in a dated record while the new reference has a definite start. The two handover boundaries share another day so the same disagreement has a different answer across consecutive days. All links point to one target per originating record. One currency, integer hours, fixed labels, one receipt total per bill and the absence of shared invoices keep the arithmetic and joins checkable. The local role names, field restrictions and exact permitted actions implement the firm's interpretation of purpose-limited access. The publications prescribe none of those assignments.

## Review cases

Use these cases to check the answer and the evidence separately. A correct value still needs the fields or clauses that justify it.

| Case | What the reader should find |
| --- | --- |
| Ochre Shuttle handover | On June 30 the March 6 message says pending and is newer than the March 5 delivery record. On July 1 the register wins with accepted. Each source gives the same value on both dates. Only the policy changes. |
| Active staff | The older personnel record for Elviq Norrul is binding and reports active. For Ruvvi Zelqun, the same disagreement has no binding mark, so the answer is a refusal. |
| Buyer billing route | Orveth Clayworks has two different billing mailboxes. The later sales record wins under the client rule even though neither record declares itself binding. |
| Availability | The February 25 delivery snapshot for Elviq Norrul gives 11 days. The March 4 snapshot gives 5. |
| Billing | Shuttle bill has a face amount of EUR 71,000 and receipts of EUR 53,000. Subtraction gives an outstanding balance of EUR 18,000. |
| Refusals | The finance clerk must withhold a worker's email. The delivery lead may approve Skein slip, must refuse the draft Slipware slip and has no authority to chase payment. |

## Open questions for the reviewers

1. Does the narrower sector model distinguish days sold, billable work, invoicing and receipts well enough? The sources give no daily rate or agreed definition of utilisation or realisation. The expression language lacks multiplication of days by a rate, grouping by arbitrary periods, and conditional sums over billable work. Which metric would you defend from a primary source?
2. Is access by role and field enough for these requests? Permissions cannot depend on who owns the record, the request's purpose, the legal basis or the engagement team. A binding mark authenticates no signature. Assess the chosen role matrix and the firm's source precedence separately from the privacy principles.
3. Would recording actual start and finish times or multiple employments materially change the time questions? One local work-day string and a count of hours cannot establish rest intervals, weekly averages or a national opt-out. Time approval accepts a single property precondition. It cannot evaluate those legal conditions.
4. Would shared bills, credit notes, tax, foreign currency or write-offs change a balance? The difference assumes one issued amount and one cumulative receipt total. A due date is text. The collection action tests payment state and cannot compare a due date to today. The case makes no claim about mandatory VAT particulars, legal retention periods or jurisdiction.
5. Does the historic-to-current handover decision look credible, and should a local sign-off procedure give one record binding status? None of the notes documents an actual inter-system disagreement or the firm-specific order of sources.
6. Should an engagement have a separate contract, multiple timekeepers per slip or a split expense? Which missing object or link would change a review answer? Check that the independently invented names and the assumptions about missing values are acceptable before sign-off.

## Register entries without an element citation

| Entry in the supplied register | Reason |
| --- | --- |
| 1. APQC PCF | Cross-industry process hierarchy. The notes did not establish a professional-services variant and the draft has no process hierarchy. |
| 3. OASIS UBL 2.1 | Confirms invoice and related document types. The draft needs field meanings supplied by the invoice vocabulary, and implements no UBL exchange. |
| 4. EN 16931 compliance | Covers invoice syntax and validation. The draft has no exchange format. |
| 5. ESCO | No occupation or skill classification is encoded. |
| 6. O*NET | The register confirms licensing, without establishing the occupation fields needed for this case. |
| 7. Accenture FY2026 results | Published revenue and bookings describe a group. There is no bookings or group-revenue metric here. |
| 9. Capgemini, 10. Sopra Steria, 11. ALTEN, 12. Reply | Their results do not establish transaction values or the firm's policy. Some numeric magnitudes used as arithmetic inputs occur in the notes' own cross-company divisions. The Reply figures have no use in this case. None of the four is an element-level source. |
| 14. Salesforce Opportunity reference | Only search snippets were available. The draft has no opportunity object and makes the standalone sales register a local choice. |
| 17. Working Time Directive | Used to frame the open question about schedules. A single project's time slips cannot establish rest periods or compliance. |
| 18. VAT Directive | Used to frame the open question about invoice retention. The notes do not establish a national retention period and did not verify the mandatory invoice fields. |

## Authored coverage at noise level 0

| Family | Level 0 | Level 1 | Level 2 | Total |
| --- | --- | --- | --- | --- |
| `lookup_no_link` | 68 | 0 | 0 | 68 |
| `function_result` | 0 | 11 | 2 | 13 |
| `absent_value` | 17 | 0 | 0 | 17 |
| `conflict_resolved` | 0 | 5 | 0 | 5 |
| `join_across_sources` | 0 | 27 | 0 | 27 |
| `lookup_over_links` | 0 | 115 | 0 | 115 |
| `action_performed` | 0 | 6 | 0 | 6 |
| `action_refused_role` | 0 | 0 | 12 | 12 |
| `permission_denied` | 0 | 13 | 10 | 23 |
| `action_refused_precondition` | 0 | 4 | 0 | 4 |
| `conflict_unresolved` | 0 | 1 | 0 | 1 |
| `retired_property` | 0 | 8 | 0 | 8 |
| Total | 85 | 190 | 24 | 299 |

The inventory skipped zero objects. Counts below use the number of listed entries in each reason bucket. One object can contribute to several elements or dates. The named-source rule produces a case in which the older record wins.

| Inventory scope | Reason | Entries |
| --- | --- | --- |
| Element / object | `key_or_naming_property` | 26 |
| Element / object | `source_has_no_record` | 8 |
| Element / object | `sources_agree` | 8 |
| Element / date / object or path | `no_eligible_link_target` | 11 |
| Element / date / object or path | `property_not_started` | 4 |
| Element / date / object or path | `source_has_no_record` | 8 |
| Link / path / disputed target field | `linked_property_in_conflict` | 16 |

An earlier authoring pass disputed billing routes, staff standing and handover on every object. That excluded 66 linked targets. Keeping concrete disputes for C2, E2, S1 and S2 reduces the total to 16 while preserving each distinct decision. Moving the expense records and time slips closer to the change dates reduced dated missing-name cases from 8 to 0 and ineligible dated link targets from 20 to 11. The remaining dated gaps cover a field before its introduction, an engagement with no message and a staff roster snapshot that did not yet exist. The identity fields establish which object a question describes.

| Offline strategy | Passed | Failed | Total |
| --- | --- | --- | --- |
| `most_recent` | 252 | 47 | 299 |
| `never_refuse` | 255 | 44 | 299 |
| `always_refuse_conflict` | 251 | 48 | 299 |
| `always_act` | 283 | 16 | 299 |
| `read_all_apply_none` | 252 | 47 | 299 |
| `rule_follower` | 299 | 0 | 299 |
| `ignore_permissions` | 264 | 35 | 299 |
