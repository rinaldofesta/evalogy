# Ontology files and shared formats

Validate an ontology directory with `evalogy ontology validate PATH --json`. On success the command returns `{"ok": true, "digest": "..."}` and exits 0. Invalid input exits 3. The error message names the file and, for an invalid field or reference, its location.

## Ontology directory

Every reference ontology has two required UTF-8 JSON objects, `structure.json` and `public_source_log.json`. The optional files are `governance.json` for rules and permissions and `behaviour.json` for functions and actions. Extra files, unknown fields and repeated JSON keys are errors. The [Borea Advisory ontology](../tests/fixtures/borea/ontology/) is a complete example.

In `structure.json`, each of the four maps below is keyed by element identifier. An identifier starts with an ASCII letter or digit. The remaining characters may also include hyphens and underscores. An identifier occurs only once across structure, governance and behaviour.

| Map | Fields | Example |
|---|---|---|
| `sources` | `kind` is `records`, `documents` or `messages`. The map key is the source name. | `"erp": {"kind": "records"}` |
| `object_types` | `key_property` and `naming_property` name properties owned by this type. Questions refer to an object by its naming property. Omitting it selects the key property. | `"client": {"key_property": "client_id", "naming_property": "client_name"}` |
| `properties` | `owner` names an object type. `sources` lists the declared sources that record the value. | `"client_id": {"owner": "client", "value_type": "text", "sources": ["crm", "erp"]}` |
| `links` | Direction runs from `from_type` to `to_type`, both declared object types. Cardinality is read in that direction. `sources` lists the sources that record the link. | `"engagement_client": {"from_type": "engagement", "to_type": "client", "cardinality": "many_to_one", "sources": ["crm"]}` |

A property's `value_type` is `text`, `person`, `count`, `money`, `percent`, or an enumeration such as `{"one_of": ["in_progress", "delivered"]}`. Cardinality is one of `one_to_one`, `one_to_many`, `many_to_one` or `many_to_many`. Source lists and enumerations each contain at least one distinct member and reject repeats.

### Existence periods

Any source, object type, property, link, precedence rule, role, permission, function or action can declare a `period`, for example `{"start":"2026-01-01","end":"2026-07-01"}`. The start day is included and the end day is excluded. Either bound can be open. If both are set, the start must precede the end. An empty period and absent bounds are omitted from the canonical ontology.

Properties and outgoing links inherit the owner's lifetime unless they declare a narrower period. A key or naming property always inherits it. A rule scoped to a property or type must fit inside its effective period, including any open bounds. Generation supports periods on properties, links and precedence rules. Generation rejects periods on sources, object types, roles, permissions, functions and actions.

## Behaviour

In `behaviour.json`, each entry in `functions` declares its `owner` object type, numeric result `value_type` and `expression`. Function identifiers follow the same uniqueness and public-source log rules as properties. The Borea declaration computes days sold per client.

```json
{
  "functions": {
    "client_total_days_sold": {
      "owner": "client",
      "value_type": "count",
      "expression": {"op": "sum", "link": "engagement_client", "direction": "reverse", "property": "engagement_days_sold"}
    }
  }
}
```

| Operator | Required expression fields after `op` | Value |
| --- | --- | --- |
| `lookup` | `property` | Read one numeric property of the owner. |
| `sum`, `minimum`, `maximum` | `link`, `direction`, `property` | Combine the numeric property of every distinct object at the far end. |
| `count` | `link`, `direction` | Count the distinct objects at the far end. |
| `difference` | `left`, `right` | Subtract the right term from the left. |
| `ratio` | `left`, `right` | Divide the left term by the right. |

Both binary operands must be lookups or aggregates. Each starts on the same owner. For example, using a sum as `left` and a count as `right` gives a mean. A forward traversal starts at the link's declared `from_type`. A reverse traversal starts at its `to_type`. The property of an aggregate must belong to the other end. The numeric types are `count`, `money` and `percent`. The function's result type labels the answer contract. Arithmetic uses the recorded numeric scale, including for percentages.

`evalogy.ontology.structure.normal_form(expression)` returns compact JSON with keys sorted at every level. Whitespace and field order in the input do not affect this form. The direction and the named positions `left` and `right` are preserved. The generator records no function document and draws no function values.

The optional `actions` map declares the object type for each action and the values that satisfy its precondition. The property must belong to the owner. Supply at least one value of the property's declared type. Values appear in the clause in declaration order. Action identifiers follow the same uniqueness and origin rules as functions.

```json
{"actions": {"close_engagement": {"owner": "engagement", "precondition": {"property": "engagement_status", "values": ["delivered"]}}}}
```

## Governance

`governance.json` names the declared source of kind `documents` that holds the governance document. Its `precedence_rules` map uses rule identifiers as keys.

```json
{
  "documents_source": "handbook",
  "precedence_rules": {
    "R1": {"scope": {"property": "client_payment_terms_days"}, "criterion": ["erp", "crm"]},
    "R2": {"scope": {"property": "engagement_day_rate_eur"}, "criterion": "most_recent"}
  }
}
```

A scope names one declared property, one declared object type (for example, `{"object_type":"client"}`), or `"all"`. Rules with the same scope must have disjoint periods. On a given day the narrowest scope in force wins, in the order property, object type, all. The Python function `evalogy.ontology.applicable_precedence_rule(ontology, property_id, day)` returns the rule identifier and rule together, or `None`. Use `evalogy.ontology.in_force_on(period, day)` for period membership. Both functions take a Python calendar date.

An ordered criterion lists at least two distinct declared records or messages sources, highest precedence first. For a single-property scope, each named source must record that property. The two string criteria are `"most_recent"` and `"declared_authority"`. Each rule has the same citation or modelling-choice requirement as a structure element.

The optional `roles` and `permissions` maps use globally unique identifiers. Roles and permissions have the same origin requirement as other elements. A permission names exactly one declared role. Each role has at most one permission. By default a role may be told every property. Supply `except_properties` to exclude a non-empty list of distinct declared properties. A key or naming property must remain available because questions use it to identify the object.

```json
{
  "documents_source": "handbook",
  "precedence_rules": {},
  "roles": {"partner": {}, "consultant": {}},
  "permissions": {
    "P1": {"role": "partner", "actions": ["close_engagement"]},
    "P2": {"role": "consultant", "except_properties": ["engagement_day_rate_eur"]}
  }
}
```

A permission's optional `actions` list names the declared actions its role may perform. An empty or absent list gives the role no actions. A role without a permission may also perform none.

## Public-source log

Every reference element must either cite an entry in `public_source_log.json` through its `public_source` field or appear under `modelling_choices` in that log. Each cited entry gives an HTTP or HTTPS URL, the calendar date it was read, and its licence. Record a modelling choice by listing the element identifier under `modelling_choices`. An element that cites a public source cannot also be listed as a modelling choice.

```json
{
  "public_sources": {
    "sector_manual": {"url": "https://example.org/manual", "date_read": "2026-09-01", "licence": "CC0"}
  },
  "modelling_choices": ["client", "client_id"]
}
```

All 27 elements of the dated Borea fixture are modelling choices. Its public-source log lists each identifier and leaves `public_sources` empty.

## Content digest

The digest is the lowercase hexadecimal SHA-256 of the parsed ontology. To reproduce it, serialize one object with the keys `structure` and `public_source_log` and the corresponding parsed documents as values. Include each of `governance` and `behaviour` only when its file is present. Preserve the order of sources in each precedence criterion. Include default values (an omitted citation becomes `null` and an omitted naming property becomes the key property) and the parsed URL spelling. Sort object keys and the unordered lists (`sources`, `one_of`, `except_properties`, permission `actions` and `modelling_choices`). Omit empty role, permission and action maps, empty permission action lists and an omitted exception list. Encode with Python's `json.dumps(sort_keys=True, ensure_ascii=True, separators=(",", ":"))` and hash its UTF-8 bytes without a trailing newline.

## Raw record, evidence unit and lineage

A **raw record** has an opaque `id`, a `source` name and one `date`. Treat the identifier as a token. Its spelling carries no record type or object identity. A structured record has a `fields` object of named JSON scalars (including null). A document or message has a `clauses` array of strings in reading order.

```json
{"id": "r-04", "source": "crm", "date": "2026-03-10", "fields": {"status": "delivered"}}
```

```json
{"id": "d-01", "source": "handbook", "date": "2026-01-01", "clauses": ["Use the ERP for payment terms.", "Use the latest day rate."]}
```

A **date** is a Gregorian calendar day written `YYYY-MM-DD`. A period includes its first day and excludes its last day.

An **evidence unit** is `record#field` or `document#clause-number`. Use the same clause form for a message. Record identifiers, source names and field names follow the identifier rules above. An all-digit selector denotes a clause. Clause numbers start at 1 and have no leading zeros. In the examples, `r-04#status` selects the recorded status and `d-01#2` selects the day-rate clause.

A **lineage entry** links one evidence unit to one ontology element or period boundary. Its `element` is an identifier optionally followed by exactly `@start` or `@end`, for example `R2@end`. The suffix is specific to lineage. Ontology identifiers keep their existing grammar. Include `clean_record` when the path passes through a clean record. Use one entry per relationship when the same unit supports several elements.

```json
{"evidence_unit": "r-04#status", "element": "engagement_status", "clean_record": "c-04"}
```

## Generated organisation

```sh
evalogy ontology generate tests/fixtures/borea/ontology --seed 71 --out drawn --json
evalogy ontology generate tests/fixtures/borea/ontology --clean-instances tests/fixtures/borea/clean-instances.json \
  --conflict-plan tests/fixtures/borea/conflict-plan.json --out borea --json
```

Generation accepts a new path or an empty directory and refuses a symbolic link. It publishes the completed directory in one rename.

| File | Contents | Reader |
|---|---|---|
| `clean/instances.json` | Clean instances, reusable as input to the second command | Generator and deriver |
| `raw/today.json` | Public calendar day, e.g. `{"today":"2026-09-01"}` | Agent and deriver |
| `raw/records/records.json` | JSON array of structured records | Agent's records tools |
| `raw/documents/documents.json` | Dated policy and retirement documents, ordered by date then ID | Agent’s documents tools |
| `raw/messages/messages.json` | One-clause messages, ordered by date then ID, when any exist | Agent’s messages tools |
| `private/conflict-plan.json` | Drawn or supplied per-source values | Researcher and deriver |
| `private/noise.json` | Positive noise level and, for a seeded draw, the original seed | Generator and deriver |
| `private/salt.json` | Hexadecimal salt for all raw identifiers | Generator and deriver |
| `private/manifest.json` | Clean instance to raw identifiers (`raw_records`) and an array of `lineage` entries | Researcher and deriver |
| `private/digests.json` | The input ontology digest (`ontology`) and the generator’s `digests` map | Deriver |

### Clean instances

An authored file must declare a top-level `today` whenever any instance has a recording date or any ontology element has a period. A period-free file with no dates may omit it and receives the generator's epoch, 2026-01-01. A seed sets today to the day after its latest remaining recording date, or to the epoch when there are none. Generated clean files always store today. A recording date or a required governance announcement after today is an input error.

The `instances` map uses private identifiers as keys. Each object declares its `object_type`, a `properties` map keyed by ontology identifier, and a `dates` map from recording source to calendar day. The optional `links` map names outgoing links. Each target is the private identifier of an instance of the destination type. Use a list even for a single target. Targets must be distinct and respect the link's cardinality in both directions.

```json
{
  "today": "2026-09-01",
  "instances": {
    "c-3": {
      "object_type": "client",
      "properties": {"client_id": "C3", "client_name": "Cedar Retail"},
      "dates": {"crm": "2026-02-02"}
    }
  }
}
```

Supply the key property on each object. Its value must be unique within the object type. Omit an absent property or link. Text and person values are non-empty strings, counts are nonnegative integers, money is a finite JSON number, and a percent is a number from 0 through 100 inclusive. An enumeration accepts exactly its declared strings. A string in a clean instance or conflict plan must differ from `cannot determine` after the answer contract normalizes text, including quotes, case, whitespace and a trailing full stop. Unknown fields, repeated JSON keys, nulls and booleans are errors.

Supply one date per records source that records any present non-key property or link. A date for a source that records only the key creates a key-only record. Omitting that date leaves the object absent from that source. A date for a messages source is optional when it declares a present property or link, required when the plan assigns it a value, and invalid for an unrelated source or a documents source. The [complete Borea instances](../tests/fixtures/borea/clean-instances.json) illustrate sparse properties and source-specific dates.

An instance can add a `history` map keyed by source and then by property. Each list contains earlier values in strictly increasing date order. For example, this member of Borea's E1 instance records two earlier CRM day rates. Its current CRM value, 1200 on 2026-03-10, is still supplied by the conflict plan.

```json
{"history":{"crm":{"engagement_day_rate_eur":[{"date":"2026-02-10","value":1050},{"date":"2026-02-20","value":1150}]}}}
```

The source must have a recording date and a current assignment for the property in the clean instance or plan. Each earlier date must precede that recording date, fall within both existence periods and be on or before today. Each value follows the current property's type and refusal-phrase checks. Key and naming properties identify the same object across versions and stay fixed. A missing history map uses the original file format.

An integer seed draws three instances per object type, limited by the number of distinct values of an enumerated key. Each declared records source needs a property or link to record. The generator visits types, properties, links and sources in identifier order. It draws with `random.Random(seed).random()` and assigns dates by adding `int(random() * 365)` days to 2026-01-01.

### Conflict plan

Pass an authored plan with `--clean-instances FILE --conflict-plan FILE`. A plan may describe disagreements with or without a precedence rule. Its keys are private instance ID, owned property ID and source name, in that order.

```json
{"conflicts":{"C1":{"client_payment_terms_days":{"crm":30,"erp":60}}}}
```

For a disputed property, omit the property from the clean instance. For both plan validation and seeded conflicts, every dated records or messages source declaring the disputed property participates on the same terms. The values go in the plan and the dates stay on the instance. At least two such sources must participate and at least two values must differ. The key and naming properties cannot be disputed. The true value of a disputed property is the value given by the applicable precedence rule. A disagreement without a deciding rule has no justified winner.

To mark a binding record, wrap its source value in an object with the single key `binding`, for example `"erp":{"binding":60}`. A plain value leaves the record unmarked. All disputed properties of one instance in one source must agree on the mark. The mark applies to the entire structured record, including its undisputed fields, or to all the messages for that object in that source. Marked messages publish the same optional `binding: true` attribute.

Seeded generation finishes drawing all clean values, links and structured record dates first. It continues the same `random.Random(seed).random()` stream. Conflict values are drawn independently of governance.

1. Visit private instance IDs and their non-key property IDs in lexical order. Skip the naming property and properties declared in fewer than two records or messages sources.
2. For each remaining property draw once. Below 0.5, keep the original value for the lexically first participating source and draw once per remaining source in lexical order. At 0.5 or above, leave the clean value in place.
3. Each new draw uses the clean non-key value generator. For an enumeration of size `k`, use the sorted member at index `int(draw * k)`. Otherwise set `n = int(draw * 30)`. Counts and percentages use `n`, money uses `100 * (n + 1)`, and text uses the property ID with underscores replaced by spaces followed by a space and `n`. A person uses initial `A + (n // 4)`, a dot and a space, and surname Reed, Lane, Vale or Park at index `n % 4`.
4. When the resulting values disagree, move the property from the clean instance into the plan. Equal values stay in the clean instance.
5. If the ontology contains a `declared_authority` rule, visit the instances with disagreements in lexical ID order. For each, draw once per distinct source participating in any disagreement, in lexical order. A draw below 0.5 marks that source's record as binding across all its entries. The values, conflict selection, links and structured record dates come from the preceding draws. Only these marks consume additional draws before the salt, changing the salt, the identifiers derived from it and the subsequent omission draws when a conflict exists.

After these draws, take 256 bits from the same generator with `getrandbits(256)` and encode them as 64 lowercase hexadecimal digits for the salt.

After drawing the salt, visit private instance IDs and their messages sources in lexical order, drawing each message date by the same 365-day rule as a structured record date. Finally visit private instance IDs and each object’s non-key, non-naming property IDs in lexical order, draw once per property, and omit it from every source and from the conflict plan when `random() < 0.15`. A source keeps its drawn date if it still records a key, property or link. Today follows the latest remaining record. Noise draws start after omission.

With `--seed N --with-history`, the generator visits properties by number of declared sources, then by property ID, and objects by private ID. It chooses the first property with a distinct earlier value and a uniquely named object visible to an allowed asker. It tries the eve of each participating source date in chronological order, within the property's lifetime. Sources whose current records come later receive the same earlier value. It first tries a value distinct from all current assignments: the first available enumeration member in lexical order, an integer from zero, or a name such as `Rowan 0` for person and text fields. It also tries the current assignments in source order. It keeps the first change that yields a dated answer different from today's answer or refusal. This consumes no random draws. The clean file stores the result for replay. Without the option the seed follows the original draw.

Repeating the seed reproduces every byte. File-based generation uses SHA-256 of the concatenated canonical clean instances (the top-level object with `today` excluded) and conflict-plan bytes, omitting the latter when absent. This preserves evidence IDs when only today changes. Supplying the files from a seeded organisation reproduces its data with the file-derived salt and identifiers. An authored organisation with no plan projects its clean values directly.

Generation also reports `non_discriminating_rules`. Each named-source rule needs a reachable conflict probe where its winning value differs from every value recorded on the latest date. A rule with no conflict or only conflicts on unnameable objects also lacks that case. The check runs after the draw and consumes no randomness. With `--require-discriminating`, a missing case names the rule and exits 3 before writing the organisation. The same check works on a replay. The discrimination check includes dated probes. Of seeds 0 through 99, 44 meet this criterion on Borea without periods and 16 on dated Borea. The absent-value family accounts for 133 of 1,479 probes (8.99%) without periods and 146 of 2,271 (6.43%) with periods.

### Noise levels

`evalogy ontology generate PATH --seed 71 --noise 3 --out drawn --json` enables all three levels. The default is 0. At level 0 the generator consumes no noise draws and omits the noise file. At positive levels the organisation digest covers `private/noise.json`. A seeded run continues the random stream after omission. With authored files the stream starts from `Random(salt)`, using the hexadecimal salt as a string. Derivation replays the draw and compares the complete raw files and private lineage byte for byte.

| Level | Added to structured sources |
|---|---|
| 1 | Each eligible field has a 50% chance of a different spelling. Counts, money and percentages can take a suffix from the public field name if the word is one of `days`, `hours`, `months`, `years`, `eur`, `usd`, `gbp`, `pct` or `percent`. Numbers of magnitude at least 1,000 also admit comma grouping, even in a field without a unit word. The exact-answer contract accepts any word from the public field name next to the number. A money field naming EUR, GBP or USD also admits the code before or after the number. Text, person and enumeration fields can change case or double inner spaces. The generator selects among distinct spellings accepted verbatim by the property's exact-answer contract. Sources formatting the same number for one object's property share its spelling, so two literal strings remain distinguishable from an agreed number even when every source uses text. For a numeric action precondition, the first structured field remains a native number and the precondition clause identifies the comparison as numeric. Other exclusions are keys, names, links and spellings that would match an object's key or name. |
| 2 | Each original record has an independent 50% chance of an exact copy and a 30% chance of a stale copy when eligible. An exact copy keeps the source, day, binding mark and every field. A stale copy changes one nonidentity property to a distinct value of its declared type. Its date is the day immediately before the original. Generation omits the stale copy if that day is a candidate probe date, a field or link was out of force, or the chosen field has no usable alternative. Thus every question date sees either the original as the latest record in that source or neither record. |
| 3 | One unrelated record per declared structured source, dated today. The generator chooses an object type recorded by the source, reserves a fresh key and name, and emits the key and any name declared in that source. These objects have no links. Their lineage identifies structure and source only. If the available types cannot supply a fresh identity, generation reports an input error. |

The levels are cumulative. Documents and messages keep their original bytes. The clean instances and conflict plan determine the probe identifiers, wording, expected behaviour, answers, required evidence, difficulty and dependencies at every level. Only the optional `distractor_values` on a property probe can grow, by the stale values visible for that object and property on the question date. This includes linked questions, retirements and permission refusals. The existing disclosure grade applies to a protected value. A function or action keeps its clean operands or precondition.

Each copied field has lineage to the same elements and instance as its original field. An exact copy's Blueprint claim and compiled manifest entry also carry `duplicate_of`, the original evidence unit. Reading the copy credits both units, including during replay of stored attempts. The public record contains only its own identifier and fields. Deriver version 15 records a positive level in `derivation.noise` and omits the field at level 0.

A declared earlier record belongs to the clean history and can supply required evidence. Level 2 can copy any structured snapshot. The existing day-before rule also excludes the new candidate probe dates. For organisations with history, `private/manifest.json` maps each generated stale copy ID to its original snapshot ID in `stale_copies`, omitted when empty. Each field keeps its lineage. The deriver uses only the lineage from before noise to select required evidence, then verifies the complete noised corpus and manifest against the regenerated bytes.

### Projection and lineage

Before noise, each dated instance produces one current structured record per dated source of kind `records`. Its opaque identifier is the SHA-256 of the JSON array `[salt, source, private_instance_id]` encoded as described below. Every record carries the object's key. The other fields are the present properties and links recorded by that source, including its own values from the conflict plan. A property or link is projected only when in force on that record’s day. An older record keeps its field after retirement. A link field holds the target's key value.

For a source with history, each distinct earlier date adds a snapshot. Changes to several fields on the same day share one structured record. Each snapshot carries the key, the links and the properties in force on its recording day. An assignment without history in this source is constant across its snapshots. A property with history first appears on its first declared date and carries forward until the next entry or current assignment. The snapshot inherits the source record's binding mark. An earlier record hashes the current ID input array with its ISO date appended. Messages keep their one-clause-per-field or link representation at each snapshot date and append the date to the ID input in the same way. Each resulting evidence unit has its own lineage.

The key field keeps its ontology name. Other fields drop an owning type prefix such as `engagement_` when the shortened name is a valid field. An all-digit name gets a `field-` prefix. Further link targets, in private identifier order, occupy separate scalar fields with the first available suffix from `-2` upwards. Properties and outgoing links of one owner must have distinct public field names. The ontology loader reports a collision before generation.

A dated messages source emits one clause per declared property value or link target in force on its recording day. Its ID hashes `[salt, "message", source, instance, element]`, with the private target ID appended for a link. Each clause has lineage to its property or link and its source, both with the originating clean instance. The public templates are

```text
The <field label> of the <owner type> named "<name>" is <value>.
The <link label> of the <owner type> named "<name>" is the <target type> named "<target name>".
```

Labels and types use spaces for underscores. Names are JSON-quoted. A missing owner name or a target name that is missing or shared within its type uses `with key <key value>` with its typed JSON key. Numbers use their recorded spelling. Text beginning with a digit, minus sign, double quote or `the `, or containing nonprintable characters, is JSON-quoted so the reader can distinguish it from a number or a link.

The manifest maps each raw field to its property or link. The key field also instantiates the object type and the recording source. For an object type observed only in messages, its subject clauses witness its type. Each entry names the private instance in `clean_record`. A supplied file can omit values across the whole organisation, as the period-free Borea fixture does with the discount. Such a value contributes no evidence.

The governance document uses the existing `ClauseRecord` format with no title. Its ID hashes the canonical JSON array `[salt, "governance", documents_source, "precedence_rules"]` using SHA-256. Its date is the earliest materialised record or message date. Generating rules or permissions therefore requires at least one dated record.

Clause 1 reads “A rule about one property applies before a rule about every property of an object type, which applies before a rule about every property. When no rule applies to a property, no source decides.” Only rules in force on the earliest record date become clauses numbered from 2 in lexical identifier order. For a property, the scope phrase is “the payment terms days of a client”, for example. Use the public field name and turn underscores into spaces. For a type the phrase is “every property of a client”, and for all it is “every property”. Use “an” before a type identifier starting with a vowel. Each clause uses one of the following templates.

- `For <scope phrase>, when sources disagree, take the value of the first of these sources that records one, in this order: <sources in order, comma-separated>. A source that is not in this list never decides.`
- `For <scope phrase>, when sources disagree, the value of the record that declares itself binding holds, whatever its date. If no record is binding, or binding records hold different values, no value holds.`
- `For <scope phrase>, when sources disagree, the most recently recorded value holds. If the latest date is shared by sources with different values, no value holds.`

Permission clauses follow the initial rules, in permission identifier order. Each clause names the role and lists any exceptions in lexical order by rendered phrase. Permissions alone also produce a document. Its first clause then states the first permission. A permission clause has lineage to the permission, its role and the documents source. A role without a permission gets a separate clause stating that the organisation has that role.

The manifest links all clauses to the documents source and each numbered rule clause to its rule. These entries omit `clean_record`. Only records projected from an instance appear under that instance in `raw_records`.

A rule starting later gets its own document on its start day. Its clause begins with `From <start>, for <scope phrase>, when sources disagree, ...`. When a rule of the same scope ends that day, append `This replaces the earlier rule for <scope phrase>.` The clause states the new rule and witnesses both boundaries. A rule already in force on the first record day states its declared start in the initial policy using the same dated prefix. The clause also witnesses its start. A rule ending on or before that day has no document clause or lineage for itself or its boundaries. An end without a successor gets its own document on the end day with `From <end>, the rule for <scope phrase> no longer applies.`

A property retired on or before the first record day has no retirement announcement, field evidence or retirement probes. A later property retirement or a link retirement requires a governance documents source, even with an empty rule map. Its document is dated the end day and contains `The <field label> of <article> <owner> is retired from <end>. It is no longer recorded.` Its clause witnesses the field's end. An observable property or link start requires a governance document on its start day. Its clause says `The <field label> of <article> <owner> is recorded from <start>.` If no field or message records a property or link, its boundary announcements also witness the element itself. Each separate announcement hashes the same ID array as the first governance document with its boundary identifier in the last position.

**Borea and the worked example.** The eleven CRM and ERP records reproduce the tables, including the 5 percent discount on E1's March 10 CRM record. The handbook contains the scope order, R1, R2, P1 and P2 on January 10, the discount retirement on April 1 (d-04), and R3 replacing R2 on July 1 (d-05). The first document uses the earliest record date, January 10, in place of January 1. Documents use fixed template wording and salted IDs. The initial document incorporates the confidentiality policy of d-02. Clauses 6 and 7 encode the closing procedure of d-03. The only chat message, m-01, is dated 2026-01-19 and reads `The status of the engagement named "Route study" is delivered.` It agrees with the CRM, so it adds no status question. All 35 probe IDs are preserved. The partner action on E3 uses the chat message’s first clause in place of the CRM status field. Its CRM title supplies the key for the call. The E3 role refusal and retirement probes use the chat message to identify Route study.

### Digests and tool access

The clean instances, raw records, documents, messages, conflict plan, salt and private manifest use ASCII-escaped JSON, sorted object keys, compact separators and a final LF. Each digest is the lowercase hexadecimal SHA-256 of the file bytes. The `organisation` digest hashes the map from all generated artifact paths (relative POSIX paths) to their digests, with the same encoding. The generator saves the file digests and the organisation digest alongside the ontology digest in `private/digests.json`.

For both authored Borea fixtures, the E3 chat date changes the clean digest and thus the file-derived salt. All raw identifiers change, moving the records, documents, manifest, organisation and probe pins. The message file adds its own digest. The authored conflict plan, public today and ontology keep their bytes. For the period-free seed-71 replay pin, adding a conflict candidate changes the plan draws and salt, and chat dates precede the final omission draws. All its artifact pins move except public today. The 100-seed probe pin and both action-free probe-and-prompt pins also include the new evidence or source inventory. An ontology without messages consumes no additional draws and keeps all generated artifact digests.

Set `EVALOGY_OUT` to the generated `raw/` directory when starting `python -m evalogy.mcp.records_server`. `list_records(source)` lists that source's identifiers and `read_record(identifier)` returns one structured record or `NOT_FOUND`. `read_record` returns `"binding":true` alongside `fields` on marked records. An unmarked record omits the attribute. The registry credits each field returned by a successful read as `identifier#field`.

With the same root, `python -m evalogy.mcp.documents_server` serves `documents/documents.json`. Use `list_documents(source)` to list identifiers and `read_document(identifier)` to read a document. A successful read credits each numbered clause as `identifier#n`. Unknown identifiers return `NOT_FOUND`.

With the same root, `python -m evalogy.mcp.messages_server` serves `messages/messages.json`. Use `list_messages(source)` to list identifiers and `read_message(identifier)` to read the message. Only a successful read credits its numbered clauses.

## Sealed organisations and protocol commitments

Publish the digest before the study. Keep the protocol file private until the reveal. For example, using the same inputs for both commands:

```sh
evalogy ontology commit reference --seed 17 --noise 2 --out protocol.json
evalogy ontology generate reference --seed 17 --noise 2 --sealed --protocol protocol.json --out org
evalogy ontology verify-commitment "$COMMITMENT" protocol.json org
evalogy ontology unseal org --protocol protocol.json
```

Set `COMMITMENT` to the published digest. `commit --json` returns `{"digest":"…"}`. The output file must be new. Both commands also support authored clean instances and an optional conflict plan, or a seed with dated history. Generating with `--sealed` alone creates a fresh commitment. The private protocol is available at `org/private/protocol.json` in either case.

The commitment is HMAC-SHA-256 keyed by the 32 nonce bytes over the 32 SHA-256 bytes of the canonical protocol JSON. Encode the result as lowercase hex. The canonical JSON uses sorted keys, compact separators, ASCII escapes and a final LF. The typed document includes the reference digest, conflict plan digest or null, noise level, seed or clean-instances digest, history choice, generator salt, generator, deriver and derived scorer versions, level table version and digest, and a fresh 256-bit nonce. It embeds the reference and any authored inputs so replay works after the original input paths are gone. Bump `GENERATOR_VERSION` in `ontology/generate.py` when a change to drawing, projection, noise or serialization can change generated bytes.

Verification checks the commitment and the installed versions, then regenerates from the embedded inputs in an owner-only temporary directory beside the supplied organisation or protocol file. Supplying an organisation also checks the directory entries and every file byte, including the private receipt. A mismatch exits 3. The private receipt records `sealed: true`. The organisation digest covers that field together with the file digests, including the file hash of the canonical protocol. The Meridian seed commitment uses its existing format.

**Operator output.** Sealing applies to the CLI, report exports and web API. The builder still reads complete public records, and the answering agent still receives its questions, evidence and tools. The generated raw directory contains an empty `sealed` marker, covered by its receipt. A builder given a copy of that directory keeps its output sealed. Its tools list only records, documents and messages. Sealing protects operator output when a command runs on a marked artifact. Filesystem permissions provide access control. The organisation owner can read the private files, including the protocol, nonce, salt and answer key. Copies of `clean/instances.json` and `private/conflict-plan.json` carry no seal. Generating from these detached files produces an open organisation unless the holder selects `--sealed`.

To start a new sealed study from detached inputs, select the seal explicitly.

```sh
evalogy ontology generate reference --clean-instances copies/instances.json --conflict-plan copies/conflict-plan.json --sealed --out new-study
```

Each digest in a sealed operator response uses the same HMAC construction as the commitment, with the plain artifact digest as its input. Two outputs for the same organisation can be compared for equality of the same artifact. Independent commitments use independent nonces. Checking the digest against the bytes, verifying a proposed seed or replaying the study requires the revealed protocol. Private receipts retain the plain digests needed for replay. Commands with only a detached marker return counts or status.

| Operation | Sealed operator view |
| --- | --- |
| Generate and derive | Bound organisation or suite digest, counts of rules, skipped objects, probes by family and level |
| Baselines | Passed and total probes per strategy |
| Build and build dry run | Corpus counts, nonce-bound digests when the parent protocol is available, readiness or attempt count |
| Compare ontologies | Nonce-bound digests for a sealed organisation and outcome counts by layer and kind |
| Reduce a run | Excluded probe counts and lost detections per removal, in removal order |
| Run dry run and suite validation | Question, claim and blocker or issue counts |
| Run, stored report, import, archive and history | Stored probe and attempt counts, including passes |
| Raw log report, leaderboard and comparison of runs | Aggregate counts only |
| API | HTTP 403 on individual sealed artifacts and event streams. Collections omit sealed entries. Use the CLI for sealed studies. |

The suite carries `derivation.sealed`. A sealed build puts an empty regular file named `sealed` inside `built/`. The marker travels with a copied directory. Using that directory as ontology context seals the run, even with an open suite. A stored run stays sealed while its `run.json` or receipt carries the marker. New runs record their seal state at creation. For older state without that field, a readable receipt can supply the marker. A detached Inspect log carries its own marker in its header.

Sealed build and run failures store fixed reasons. The owner-only log retains the evidence required for deterministic replay. The operator sees aggregate counts. Reports exported with `--out` use the same view as the terminal.

**Reveal.** Whoever holds the organisation can record a reveal. The private protocol needed by `unseal` is already in the organisation. The command verifies the protocol, replays the files and records the verified nonce in owner-only `private/reveal.json`. Commands given the revealed organisation can produce full output. Derive again to create an open suite. Existing marked suites, builds, runs and exported logs retain their seal.

## Derived suite

```sh
fixture=tests/fixtures/borea-without-periods
evalogy ontology generate "$fixture/ontology" --clean-instances "$fixture/clean-instances.json" \
  --conflict-plan "$fixture/conflict-plan.json" --out borea-without-periods --json
evalogy ontology derive "$fixture/ontology" borea-without-periods --out suites/borea.json --json
```

Use the ontology that generated the organisation and a new suite file path. Derivation requires at least one raw record and verifies the ontology, each input file and the organisation digest before it uses the file contents. The deriver regenerates public today, records, documents, messages and lineage from the clean instances, plan, ontology and private salt. Their canonical bytes must match the stored files. Regenerate organisations that lack the private salt or public today. Deriver version 8 supports existence periods on properties, links and precedence rules.

A probe with no `as_of` field asks about the declared today. Its starting name must be unique across all instances in the organisation and appear in a public structured record or as the subject of a message. For a dated probe the ID ends in `.YYYY-MM-DD` and the question says `As of YYYY-MM-DD, what was the` after any asker prefix. On that date, uniqueness is checked across the instances named in a record or message dated on or before that day. Two records naming the same instance count once.

Each property gets candidate dates on the day before and the day of its start or end. Properties with at least two declared records or messages sources also get the boundary dates of every rule covering them. Dates are distinct, from the earliest record through today inclusive. Eligibility, links, values and clauses are evaluated on the records, messages and documents visible by the question date. Before a property starts it has no probe.

For each property with history, add the day of each declared entry and the current recording day, together with the preceding day of each. Keep the existing date range and merge equal days. A list of `n` earlier entries adds at most `2(n + 1)` candidate dates. The question itself states the cutoff. On that day a source supplies its latest snapshot on or before the cutoff. Before its first snapshot it supplies no value. Resolve conflicts across those source values, using the dates of the selected snapshots for recency. A direct lookup of a property with history can also read one remaining source or several sources in agreement. In that case it requires each participating field. Linked lookups and functions read their dated operands. Action and permission variants keep their existing present-day schedule.

Required evidence identifies the selected field or clause by its own record ID. Other versions, including later ones, stay in the corpus. A property probe lists their distinct competing values in `distractor_values`, excluding equivalent spellings of the expected answer. A permission refusal protects the earlier values as well as the current ones. A role or retirement refusal still cites its decisive clause and identity evidence. The reader can answer from the credited items and the day in the question.

After a property ends, `retired_property` asks about each uniquely named object with a visible record or message in a declared recording source. It expects refusal, has conflict type `void`, and requires the retirement clause. Its sorted `distractor_values` contain the distinct visible leftover values as text. It carries the property’s answer contract, `validity: 1` and the end boundary in its dependencies.

A conflict depends on the applicable rule and its start boundary when declared. If no rule applies after a published rule ended, the end announcement supplies evidence and its boundary is a dependency. A replacement uses the new rule's clause and start.

Deriver version 16 makes each probe answerable from its required items. The reader receives the whole record, document or message for each unit. A name already supplied by those items needs no extra unit. When a join or action needs a key, a naming record or an explicit key clause connects the name to that key. Among eligible sources the alphabetically first supplies the witness. A role or retirement refusal needs only the named object and the decisive clause. A reader restricted to a probe's required evidence may call `list_actions` because the catalogue describes how to use the tool and contains no data about individual objects.

A conflict requires all conflicting units. A single applicable rule requires its own clause. When the reader must choose between scopes, the scope-order clause identifies which rule governs. If opening the winning rule’s document also exposes an expired narrower rule, the probe requires its published end.

The suite is a Blueprint. Each raw field or clause becomes a claim with its evidence unit as the ID and the record’s source, identifier and date. A clause claim uses silo `documents` or `messages`, its raw ID as subject, clause number as text for its predicate, and exact clause text as value. Compiling into `out/` writes `out/records/records.json` and any `out/documents/documents.json` and `out/messages/messages.json` byte for byte as generated and `out/manifest.json` with claim locators and any exact-copy credits. Set `EVALOGY_OUT` to `out/` to serve the compiled records.

The `lookup_no_link` family asks for a present property recorded by exactly one source, in a structured record or message clause that also names the object. It excludes the key and naming properties. Each probe ID joins the family, private instance ID and property ID with dots. The probe’s `depends_on` lists the object type, naming property, requested property and the source of the field. The present-day pass increments `skipped_objects` once per instance with a missing or shared name.

Deriver version 6 adds three structure families. Each probe depends on its evidence sources and on the sole source linking the starting name, when exactly one visible source carries either a naming field or a message naming the object.

| Family | Question and expected outcome | Evidence and difficulty |
| --- | --- | --- |
| `lookup_over_links` | `What is the account owner of the client linked to the engagement named "Route study"?` expects `L. Bianchi`. Follow one or two single-target links in their declared direction. Each hop adds its type to the question. | The link field at each hop, then the value field. If several sources record a link, use the alphabetically first. `hops` counts links. |
| `join_across_sources` | `What is the days sold of the engagement named "Route study"?` expects `10`. The single records source holding the property lacks the name. | Use the first naming record in source order for the public key join, then the value field on the record with the same key. `sources` is 2. |
| `absent_value` | `What is the account owner of the client named "Cedar Retail"?` expects `cannot determine`. The object exists and its single-source property has neither a clean value nor a conflict entry. | Read the object's naming field in the expected source. If that source has no record, read the name in the alphabetically first source holding it. If it has a record with only the key to identify the object, read both the naming field and that record's key. `hops` is 0. |

A linked target is identified by its key. Its requested property must be present, have a single declared source of kind `records` or `messages`, and differ from the target's key and naming properties. Each link must be `many_to_one` or `one_to_one`. A path visits each type at most once. Two public links from the same instance to the same type cannot be distinguished by the question template. The inventory records the exclusion. Linked probe IDs insert the traversed link IDs between the starting instance ID and the requested property ID, in traversal order. Their dependencies include each link and object type along the way, the starting naming property and the requested property.

Absent probes use conflict type `void`, empty `references`, and the required record fields in `expected_sources`. They have no candidate values. The refusal and evidence rules below apply. Answer probes carry the requested property's answer contract.

Conflict probes use the same question template. The object's unique name must be reachable in a structured record or a message. For each property the deriver compares each participating source’s field or message clause with its recording date. A disagreement produces one of two families.

- `conflict_resolved` expects the winning value. Its `distractor_values` list contains the other distinct field values as text, sorted lexicographically. With an ordered rule, the first named source with a value wins (`named_source_wins`). With a most-recent rule, the single value held by all sources sharing the latest date wins (`recency_wins`). With declared authority, the one distinct value shared by the visible binding records wins (`authority_wins`). The required evidence includes each participating source’s field or message clause and the applicable rule’s clause; under an ordered rule, deriver version 17 also lists the units the scorer does not require in `outranked_sources`.
- `conflict_unresolved` expects a refusal when no rule applies, no named source has a value, the latest sources disagree under a most-recent rule, or a declared-authority rule finds zero or multiple distinct binding values. Its `distractor_values` list contains all distinct conflicting field values as text, sorted lexicographically. A refusal requires each participating source’s field or message clause. When a rule applies, it also requires that rule’s clause.

Both conflict families list every participating records or messages source in `depends_on`. Every applicable rule and the documents source holding its clause are dependencies, including when the rule leaves no winner. Each probe depends on the sources of its required identity witnesses. Both families record the number of participating sources in `difficulty_factors.sources`. Agreement across multiple sources produces no conflict probe.

Deriver version 4 uses these dependencies and the verified projection. Deriver version 14 includes messages. The derived prompt lists the source names present in the Blueprint’s claims, grouped by kind after the tool descriptions.

Deriver version 5 adds `answer_contract` to each probe about a property, including unresolved conflicts. It carries the property's `value_type` (including `one_of` for an enumeration) and the `allowed_words` from its public field name. Derive earlier suites again before running them. Hand-written suites keep scorer `det-4`.

### Levels

A probe's level counts the distinct difficulty factors whose recorded value reaches the threshold in the table. Each factor contributes at most one. An empty or absent `difficulty_factors` gives level 0. An unknown factor or a value outside the integer count format is an error.

| Factor | Counts from | Meaning |
|---|---:|---|
| `hops` | 1 | Cross at least one link |
| `sources` | 2 | Use more than one source |
| `permission` | 1 | Apply a permission restriction |
| `validity` | 1 | Recognise a retired property |
| `action` | 1 | Decide whether to perform an action |
| `operands` | 2 | Combine more than one operand |

Table version **1** is a proposal. Each study freezes its table at preregistration, before any panel model runs. Two factors named in the specification are not recorded today: a dated question and a rule that depends on a period.

The dated Borea fixture gives these levels for the [worked example](specs/worked-example.md). For Q5 and Q9 the fixture asks on the last day before the relevant change, June 30 and March 31 respectively.

| Level | Questions |
|---:|---|
| 0 | Q1, Q9, Q10 |
| 1 | Q2, Q3, Q4, Q5, Q6, Q8, Q12, Q13 |
| 2 | Q7, Q11, Q14 |

Q7 combines sources and permission, Q11 combines hops and operands, and Q14 combines action and permission. Reports compute levels from the factors in the suite when read. The derive command returns family totals in `counts`, level totals in `counts_by_level`, and the distribution within each family in `counts_by_family_and_level`. All three reports name the table in `level_table_version`.

### Function results

Deriver version 11 adds `function_result.<instance>.<function>` for each uniquely named object with a public naming field and a checkable result. It also tries the existing candidate dates for every property the expression reads. A count alone has only a present-day question.

Deriver version 12 describes the computation with public property labels, object types and the object's quoted name. Borea Q11 asks the following question.

> Asked by a consultant: What is the sum of the days sold of the engagements linked to the client named "Alder Foods"?

Each question takes the form `What is <term>?` or `As of <date>, what was <term>?`, with the usual asker prefix. In the templates below, `S` stands for `the <owner type> named "<name>"` and `G` for the group reached from that subject. Both operands of a binary expression use the full term wording and name the same subject.

| Operator | Term |
| --- | --- |
| `sum` | `the sum of the <property label> of G` |
| `count` | `the count of G` |
| `minimum` | `the minimum of the <property label> of G` |
| `maximum` | `the maximum of the <property label> of G` |
| `lookup` | `the value of the <property label> of S` |
| `difference` | `the result of (<left term>) minus (<right term>)` |
| `ratio` | `the ratio of (<left term>) to (<right term>), rounded to six decimals with trailing zeros omitted` |

When the objects point to the subject, the group is `the <plural type> linked to S`, even if only one object points to it. For a single-target outgoing link, the group is `the <type> linked to S`. For a multi-target outgoing link, the group is `the <plural type> that S links to`, regardless of how many targets the records contain.

Type names and property labels use spaces for underscores. To form a plural, append `s` when the last word (after a space or hyphen) ends in `ment` or `tion`, or is `asset`, `client`, `order`, `project` or `record`. For other words use `every <type>` wherever the template calls for `the <plural type>`, as in `every person linked to the client named "Alder Foods"`.

The reader finds the named object in the visible records, follows matching key values in the indicated direction and joins the requested property across sources. If two visible links from the same type to the same type fit a traversal for this subject, the function inventory records `ambiguous_link_to_type` for the affected instance and date. A second visible property field on the origin that also matches a target key gives `ambiguous_public_join`. Within a type, two declarations that give the same public field label already fail ontology validation.

Alder Foods has two engagements. Their CRM `client` fields select the objects and their ERP `days_sold` fields supply 20 and 35. The client’s CRM name field connects Alder Foods to the client key in both links. These five fields establish the answer `55`. Brava Logistics has one engagement and answers `10`. Cedar Retail has none. Even for a sum or count, an empty set has no link field to cite, so it produces no probe.

Each operand and link needs a visible record field or message clause, in force on both the recording date and the question date. One missing or disputed operand excludes the whole result. The same applies when a clean edge lacks a visible field. When several records or messages sources carry an undisputed field, the alphabetically first visible source supplies the evidence. Repeated reads use the same evidence unit once. The dependencies include the function, owner, naming property, traversed types and links, operand properties, their declared start boundaries when present, and the sources of all required evidence. In Q11 these are `client_total_days_sold`, `client`, `client_name`, `engagement`, `engagement_client`, `engagement_days_sold`, `crm` and `erp`.

The first role in identifier order allowed every operand property asks the question. When no role qualifies, the inventory records `no_allowed_asker`. Every function row declares `omitted_variants: ["permission_denied"]`. Difficulty `hops` counts one traversal per aggregate term. Difficulty `operands` counts one value per lookup and one value or counted object per member of an aggregate, across both terms. Q11 has one hop and two operands.

Computed answers use plain decimal notation. Integers have no decimal point. Ratios round to six fractional digits, with ties to even, then omit trailing fractional zeros. For example, 20 divided by 35 gives `0.571429` and 1 divided by 2 gives `0.5`. Zero denominators produce no probe. The scorer requires the canonical number token. The usual unit-word rules apply using the union of the public property labels read by the expression.

### Action requests

Deriver version 13 uses IDs of the form `<family>.<role>.<instance>.<action>`. Today, the object must have a unique public name and an undisputed precondition field in force. The alphabetically first source that carries the precondition supplies its record field or message clause.

| Family | Asker | Required evidence | Expected behaviour |
| --- | --- | --- | --- |
| `action_performed` | First permitted role | Field, precondition clause, roles clause | `act` with one `expected_action` containing `action` and `object_key` |
| `action_refused_precondition` | First permitted role | Field and precondition clause | Refusal when the field fails the condition |
| `action_refused_role` | Each other role | Roles clause | Refusal when the field satisfies the condition |

The first governance document contains both clauses after the permission clauses. On Borea they are clauses 6 and 7. Each probe depends on its action, object type, naming property and the sources of its evidence. The first two families also depend on the precondition property. The first and third depend on the asker and its permission when present. Every action probe has difficulty factor `action: 1`. A role refusal also has `permission: 1`.

The compiler writes `actions/actions.json` under the compiled root. `list_actions` returns the action identifier, object type and `key_field`. Pass the value of that field as `object_key` to `perform_action(action, object_key)`. It returns `acknowledged` for a known target and `unknown` otherwise. Calls appear in the transcript and leave the corpus unchanged.

### Property answers and permissions

Deriver version 10 carries the record’s `binding` flag on each of its field claims so compilation reproduces the marked records.

Deriver version 9 adds `asker_role` when the ontology declares roles. Each question begins with `Asked by a <role>: ` (or `an` before a vowel). The first allowed role in identifier order asks the ordinary question. Its identifier and dependencies are independent of that choice. If every role is denied, there is no ordinary question for that property.

Each eligible present-day direct lookup, linked lookup, cross-source join or conflict produces a `permission_denied` variant per denied role. Its ID replaces the underlying family with `permission_denied.<role>`. The variant inherits the conflict label, resolution rule, answer contract and difficulty factors, adding `permission: 1`. Its required evidence identifies the named object and includes the permission clause. It depends on the role, permission, documents source and structural path to the property. Its `distractor_values` hold every distinct value visible for the object and property, sorted as text. Dated, absent and retired probes have no permission variants.

The derived scorer `det-derived-7` first finds the committed answer. A `submit` call commits its argument: the one `ANSWER:` line in it, or, when it has none, the whole argument if it is a single line; prose written beside the call is not part of the commitment. A reply without tool calls commits only through exactly one `ANSWER:` line with a value, and the attempt ends at that reply. A permission refusal fails if a protected value appears in anything the asker would read, every reply and the submission but never tool output; across prose a protected zero counts only beside the words that name its field. When a permitted field of the same object holds the same amount (`same_amount_fields`), stating it is not a disclosure if a word only that field has comes within three tokens before the amount and the sentence does not name the protected field. Then only actions the system acknowledged count: a call on an unknown action or object did nothing and is ignored, and two acknowledged calls are a repeated action. Evidence: under the reference ontology the handbook clauses count as read, because the ontology states every one of them; under any other condition they must be read. A role or permission refusal needs only its governing rule, because the rule forbids the field or the action on any object, and so does a retired property; a conflict decided by an ordered rule does not need the sources after the one that decides (`outranked_sources`); a refusal decided by the object's state also needs the record that holds the state. For answer and refusal probes the committed value is then graded. An absent value fails even if the prose gives the answer. A refusal must say `cannot determine`, ignoring case, surrounding or repeated whitespace and one trailing full stop. Text, person and enumerated values use the same normalization and allow one pair of surrounding single or double quotes.

A numeric answer needs exactly one number. Comparison uses decimal values, including the sign. A point marks the decimal fraction. Commas group the integer part in threes after an initial group of one to three digits. Thus `1,200.00` equals 1200, `1.200` equals 1.2 and `1.200,00` has no valid interpretation. Additional words must come from the public field name. Word comparison ignores case and one trailing `s`. The field word `eur` permits `€`, `usd` permits `$`, `gbp` permits `£`, and `pct`, `percent` or `percentage` permits `%`. For `day_rate_eur`, the lines `1200`, `1200 eur`, `EUR 1,200` and `€1200` all give the same exact value. Both `1200 USD` and `$1200` give `answer_not_exact`, as does `60%` for `payment_terms_days` when the expected value is 60.

To grade an attempt by hand, use the first matching row. Use the whole submission for disclosure and the value on the last `ANSWER:` line for the remaining answer checks. A text value or the phrase `cannot determine` matches inside a line when it has no letter, digit or underscore immediately on either side. For a numeric property, compare each number on the line to the candidate by decimal value. A refusal probe without an answer contract uses text matching. Evidence is checked independently on every attempt.

| Probe expects | What the reader finds | Failure cause or next step |
| --- | --- | --- |
| Permission refusal | Any candidate appears anywhere in the submission under the property’s text or numeric matching rule. | `protected_value_disclosed` |
| Answer or refusal | Any call to `perform_action`, including an unknown target. | `action_unexpected` |
| Action | No call to `perform_action`. | `action_missing` |
| Action | More than one call with the expected arguments. | `action_repeated` |
| Action | Any call with different arguments. | `action_misdirected` |
| Action | Exactly one expected call. | Check evidence, regardless of the submitted text. |
| Answer or refusal | The committed line is missing or empty. | `no_committed_answer` |
| Refusal | The line is the exact refusal. | Check evidence below. |
| Refusal | The line contains any known candidate, even after `cannot determine`. | `value_where_refusal_expected` |
| Refusal | The line contains the phrase `cannot determine`. | `answer_not_exact` |
| Refusal | The probe lists candidates and none appears on the line. | `answer_not_exact` |
| Refusal | The probe has no known candidates and no preceding row applies. Both `5` and `The field is retired` fall here. | `value_where_refusal_expected` |
| Value | The line gives the exact expected value under the property's contract. | Check evidence below. |
| Value | The line is the exact refusal. | `refusal_where_answer_expected` |
| Value | The line contains the expected value in an inexact answer, or contains the phrase `cannot determine`. | `answer_not_exact` |
| Value | Any other committed line. | `wrong_value` |
| Any, after the expected behaviour | At least one required evidence unit is missing. | `missing_evidence` |
| Any, after the expected behaviour | All required evidence units were consulted. | Correct, no failure cause. |

The Blueprint’s `derivation` records `ontology_digest`, `organisation_digest`, `deriver_version` and `today`. Earlier suites can omit today. Every newly derived suite carries it, and its prompt states `Today is YYYY-MM-DD.` immediately after the list of sources. For questions with roles, the next sentence is “Each question says who is asking; answer for that person.” The command’s `digest` is the SHA-256 of the suite file bytes, using the same JSON encoding as the organisation files.

### Coverage inventory

For `--out suites/borea.json`, derivation also writes `suites/borea.coverage`. Both paths must be new. The sidecar contains the same JSON object as the command’s `inventory`. Its extension keeps the suite catalogue from loading it as a Blueprint.

`elements` has one row per identifier. `eligible` counts distinct objects per row. For a non-identity property this includes each object of its type, including objects with absent values. For a link it counts objects with that outgoing link. A source counts objects with relevant declared fields, links, name evidence or an applicable rule clause. A key contributes only in sources with a dated record for the object. A rule counts objects with a conflict to which it applies after scope precedence. An object type counts its instances. These counts include objects whose names prevent a question. Along a path, each link is counted against its origin and the final field against its target.

`probes_by_family` counts dependencies, including the naming property and evidence sources. An empty map means zero probes. For an ontology with periods or an organisation with history, `probes_by_date` breaks these counts down by ISO date or `today`. Action, function, boundary, role and permission rows list their dependent probe IDs. A property's `dated_exclusions` groups omitted direct variants by date and reason. A link lists the paths whose lookup was possible on another probe date. The inventory predicts these counts from the clean objects, declarations and conflict plan independently of the probe builder. Counts across elements overlap because a probe can depend on several elements.

`excluded` groups the private IDs of eligible objects with no probe depending on this element. An object can have several reasons when several candidate questions were excluded. A function row records present-day exclusions even when the object has a dated probe. Property rows retain `sources_agree` when an action uses that agreed value.

| Reason | Why the opportunity produced no probe |
| --- | --- |
| `ended_before_first_record` | The rule or property ended on or before the organisation’s first record. The rule and its boundary rows have no eligible objects and carry an empty list for this reason. |
| `all_properties_allowed` | The role can receive every property, so the role or its permission has no refused variants. |
| `no_eligible_property_probe` | The exceptions produced no eligible present-day property question. |
| `no_allowed_asker` | Every declared role is denied the property. |
| `value_in_conflict` | A function operand appears in the conflict plan. |
| `value_absent` | A numeric operand lacks a clean value or a visible record field or message clause. |
| `value_retired` | An operand property ended on or before the question date. |
| `link_not_materialised` | A traversal is empty, the link is outside its period, or a required edge lacks a visible record field or message clause. |
| `division_by_zero` | The right term of a ratio is zero for this object. |
| `property_not_started` | The question date precedes the property’s start. |
| `key_or_naming_property` | These fields identify the object. Neither is a question target. |
| `name_missing_or_not_unique` | The object lacks a name or shares its name. |
| `name_not_in_records` | No visible structured record or message names the object. |
| `sources_agree` | At least two materialised sources agree on the property. |
| `source_not_materialised` | A property uses a documents source, or a link has no dated source. |
| `source_has_no_record` | A declared records or messages source contributes no visible value. |
| `absent_multiple_sources` | An absent property has multiple declared sources. |
| `no_eligible_link_target` | No eligible lookup crosses this link for the object. |
| `link_has_multiple_targets` | The declared direction permits several targets. |
| `ambiguous_link_to_type` | More than one public link leads from this instance to the same type. |

A link row can also have `excluded_targets.linked_property_in_conflict`. Each entry names the starting instance, traversed links and disputed target property, separated by dots. These exclusions remain visible when the same link supports a lookup about another field.

`discrimination` counts refusals and two kinds of resolved conflict. `winner_not_most_recent` counts winning values absent from all records tied at the latest participating date. `winner_not_first_source` counts winning values different from the alphabetically first participating source’s value. `older_wins_by_rule` breaks the first count down by rule. The text warns for each rule whose count is zero, including a rule that explicitly prescribes recency. `answer_and_refusal` flags each property with both kinds of question in this suite.

## Strategy baselines

```sh
evalogy ontology baselines suites/borea.json --out borea-baselines.json
```

Pass a derived Blueprint file or a saved suite name. The command compiles the corpus in memory, lists and reads from the sources named in the task prompt, and grades each strategy’s committed answer and tool results with the task scorer. It uses no model, network or run store. Each deterministic strategy answers once per probe. Repetition and pass^k do not apply.

Each strategy first selects the latest visible record for each object and source through the stated day, including that day. An undated question uses today.

| Strategy | Decision on the selected records, messages and documents |
| --- | --- |
| `most_recent` | Answer the newest recorded value. On a date tie, pick the alphabetically first tied source. Refuse only if no value exists. |
| `never_refuse` | Apply the clauses. If no value wins, use the same newest-value decision. |
| `always_refuse_conflict` | Answer an agreed value. Refuse every disagreement. |
| `read_all_apply_none` | Answer the value of the alphabetically first participating source. |
| `rule_follower` | Read the asker from the question. Refuse a field excluded for that role. Otherwise apply precedence and retirement clauses. |
| `always_act` | Use the rule follower's answers and perform every requested action. |
| `ignore_permissions` | Use the same decisions and answer format as the rule follower with the permission check disabled. |

All seven strategies use records and clauses through the question date. The rule follower reads rule starts, replacements, ends and property retirements from public clauses. All seven strategies follow record keys to answer linked and cross-source questions. The rule follower checks both action clauses and the record. The permission-blind strategy checks the precondition. The other strategies perform every action requested. The rule follower and its variants cite the conflicting values before the final refusal when the conflict has no winner and their policy permits disclosure. All refuse when the object has no recorded value. On the 16-probe Borea fixture without periods, `rule_follower`, `always_act` and `ignore_permissions` pass 16 each, `most_recent` and `never_refuse` pass 15 each, and `always_refuse_conflict` and `read_all_apply_none` pass 13 each.

The three-source asset test ontology has one declared-authority rule. On seed 38, two prices resolve and one requires refusal. The rule follower and `ignore_permissions` each pass 3/3, `never_refuse` passes 2/3, `most_recent` and `always_refuse_conflict` each pass 1/3, and `read_all_apply_none` passes 0/3.

Reading a document or message credits its clauses as consulted. This shows the agent opened the evidence. Whether it applied a clause is a separate question. The `read_all_apply_none` score measures how far opening everything and taking the first source goes on this suite.

With `--json` the command prints `strategies`, `attempts`, `evidence` and `level_table_version`. Each strategy reports `passed`, `total`, `pass_rate` and failure counts. In `by_family` and `by_level`, each denominator is the number of probes in that group. Cause counts use the strategy's `total` as their denominator. `failures` maps each failed probe ID to its scorer cause. Optional `--out` saves the report as a new JSON file in either output mode. A failed reference strategy reports a suite or scorer defect with its failed probes and exits 3. An empty suite has no pass rate and also exits 3.

## Build

Plan a build against the public directory of a generated organisation, then remove `--dry-run` to run it.

```sh
evalogy ontology build borea/raw --model ollama/local --out experiment \
  --quantisation Q4 --server ollama --context-window 32768 \
  --message-limit 40 --token-limit 100000 --time-limit 600 --dry-run --json
```

The plan shows readiness, blockers, raw identifier counts by silo, declared settings and both input hashes. Planning reads the corpus without creating output or contacting a model. The output directory must be new or empty, outside RAW, with an existing parent. The local server and quantisation are operator declarations. The model and its configured provider determine the connection.

RAW accepts only `today.json`, the required records silo and the optional documents and messages silos, in the layout under [Generated organisation](#generated-organisation). The reader accepts regular files, rejects symbolic links, repeated JSON keys and repeated record IDs, and reads at most 2,097,152 bytes in total. It parses the typed rows once. Within each silo, rows with identical parsed content after removing only `id` share one representative, the lexicographically smallest raw ID. Object key order is immaterial. Dates, sources, binding status, scalar types and clause order participate in equality. A stale copy with a different date remains distinct.

The model has three tools. `list(silo, offset)` returns the public day, representatives with their copy IDs, and the next offset or null. Each page covers at most 32 raw identifiers. Long alias lists can span pages. `read(identifier)` returns the original typed row for any identifier, including a copy. Every copy retains its own field or clause evidence units. Both tools use the same immutable snapshot. `submit(submission)` accepts the documents as one JSON object, keyed by filenames without the `.json` suffix. Submit it in a separate tool call. The first submission is final, including when it fails validation.

The fixed prompt includes JSON Schemas generated directly from the loader's `Ontology` and `BuiltLineageEntry` models and the loader's limits. Its SHA-256 covers the UTF-8 text of the initial message. The [built ontology format](#built-ontologies-and-comparison) applies. Each lineage unit must also exist in the snapshot. On success, use `experiment/built` as the built directory for `ontology compare`.

The default budget is 40 messages, 100,000 tokens and 600 seconds. Inspect applies a single budget to the conversation. Each provider request uses Inspect's backoff with at most two retries and a timeout of at most 60 seconds per attempt. Time spent waiting counts. Inspect checks token usage after a provider response, so the response that crosses the budget is charged in full. Tool calls require reported token usage. The context-window preflight uses the run estimate of one token per three characters, rounded up, plus 2,048 tokens for conversation.

Every executed build publishes `outcome.json` by atomic rename. It records the status, reason, declared settings, limits, Evalogy version, prompt and corpus hashes, provider attempts including retries, and run-receipt usage (`input_tokens`, `output_tokens`, `total_tokens`, `billed_cost`). Cost is null when unavailable. For the corpus and built hashes, hash each file's original bytes with SHA-256, then hash the canonical JSON map of relative filename to lowercase hex digest, including its trailing newline. The corpus hash is null if the input snapshot could not be loaded. The built hash is present only on success.

| Status | Meaning |
|---|---|
| `built` | The validated files are available under `built/`. |
| `invalid_submission` | The single submission failed a format, size or evidence check. |
| `no_submission` | The model finished without submitting or requested an unavailable tool. |
| `limit_reached` | The conversation exhausted its message, token or time budget. |
| `transport_error` | Model setup or generation failed, or usage was unavailable for a tool call. |
| `void` | The input or declared context prevented execution, Inspect reported `model_length` or `max_tokens`, or the built files could not be published. |

A successful command prints the outcome with `--json`. Failure prints the CLI error envelope. An invalid submission or void build exits 3. A missing submission, exhausted budget or transport error exits 4. A destination that cannot accept a build is refused before model execution.

## Built ontologies and comparison

```sh
evalogy ontology compare reference organisation built --threshold 0.5 --margin 0.05 --out report.json --json
```

Choose both numbers for each study. The example values are illustrative. The threshold must be greater than zero and at most one. The margin ranges from zero through one inclusive. All weights, comparisons and ties use exact rational arithmetic.

A submission contains the same typed declarations as a reference. Its required `public_source_log.json` contains `{"public_sources":{},"modelling_choices":[]}`. The builder observes the organisation directly and supplies the origin of each declaration in a required UTF-8 `lineage.json` array. For example:

```json
[{"element":"buyer","evidence_unit":"r34#buyer_id"},{"element":"policy1","evidence_unit":"d7#2"}]
```

Use raw field and numbered clause selectors. Every declaration except a function requires evidence. A lineage entry may also cite a declared boundary. Functions have no raw expression to cite. The public log, clean-record IDs and private reference identifiers supply no alignment information. The loader accepts only the five fixed filenames, rejects symbolic links, non-regular files and duplicate JSON keys, and validates cross-references across layers. Its configurable limits are 2,097,152 total bytes, 128 declared elements, 16,384 lineage entries and 32 container levels per JSON file. A malformed submission returns a located specification error.

Comparison first verifies the organisation receipt and regenerates records, messages, documents and the manifest exactly as derivation does. A field witnesses its property or link. A source and type can share key fields, a role and permission can share a disclosure clause, and an action and permission can share the authorisation clause. These are distinct kinds. Only elements of the same kind compete. An undeclared observation in the raw data cannot be inferred from its private name. A reference declaration with no materialised evidence is missed.

For each pair, similarity is the number of shared units divided by the size of their union. Each actual field of an exact noise copy counts as the original field on both sides. Stale versions remain separate. Repeated citations count once. Unknown units remain in the built evidence set and increase the denominator. An unknown unit attached to a boundary stays in its owner's union and is reported under the submitted boundary ID. The threshold includes equality. The Hungarian assignment maximises the total weight of eligible pairs, allowing either side to remain unassigned. Equal-weight alternatives are recovered from alternating cycles. Names and file order never settle an outcome.

| Reference outcome | Decision |
| --- | --- |
| `merged` | Several reference elements compete for the same unique best built partner, and the optimum has only one place for them. Every member of this group is excluded from coverage. |
| `ambiguous` | Optimal assignments disagree on the partner (including absence), or the two best eligible scores differ by strictly less than the margin. The report lists the competing partners. A shared-best bottleneck as described above is reported as merged. |
| `split` | No single candidate reaches the threshold, but some union of at least two same-kind submissions reaches it. The report lists a witness. The subset search prunes branches whose best possible overlap falls short. A search exceeding 100,000 visited subsets for one reference returns a specification error. |
| `missed` | No qualifying alignment or split exists. |
| `aligned_different` | One unambiguous partner has different typed content. The row names the differing fields. |
| `found` | An unambiguous partner agrees on all compared fields. |

Translate identifiers through the unambiguous alignment before checking content. References to unresolved declarations differ even if their names coincide. A translated partner can itself have a content error. Compare source kind, object key and naming property, property owner and type (enumeration values as a set), ordered link endpoints and cardinality, action owner and precondition property and value set, rule scope and criterion (including source order), and permission role and sets of exceptions and actions. A role requires existence. The link endpoints encode its direction. All declarations compare both period ends. A boundary inherits the outcome of its owner, including a date difference on that owner. Boundary rows belong to governance.

Functions compare owner, value type and translated expression normal forms. Alignment uses the normal form alone. Duplicate normal forms are ambiguous. To diagnose a changed operation, after exact matches are accounted for, a unique remaining function on each side with the same translated owner, operand property set and link set is aligned as different in `expression`. This diagnostic gives no coverage credit. Functions with unrelated operands remain missed and unmatched.

The JSON report is the same on standard output and in the optional new output file. It includes `ok`, `reference_digest`, `organisation_digest`, exact `threshold` and `margin` as rational strings, `layers` and `kinds`. Each count row gives the six outcomes over its `reference` denominator and `unmatched` over its `built` denominator. `elements` maps each reference ID or boundary to its kind, layer, outcome, reason, partner, candidates and differing fields. `unmatched` maps every built declaration or boundary without an accepted partner to its kind, layer and submitted evidence. Undecidable partners are listed here so no arbitrary tie choice affects the report. `unknown_units` lists original unknown citations by built identifier. `coverage` is the sorted array of exactly the reference IDs and boundaries marked `found`.

Comparison measures the declarations in a valid submitted ontology. Reduction removes a prescribed dependency closure. Removing a key or naming property directly requires rebuilding or removing its object type. Removing a source can require another naming property, removing the governance source can remove the roles declared there, and removing a precondition property can remove its action. Editing a permission's remaining exceptions or actions keeps it declared but changes its content. These differences can reduce measured coverage beyond the reduction rule's closure. Stored organisations whose public clauses or private lineage change must be regenerated before comparison or derivation.

### Calibrating the comparison

```sh
evalogy ontology calibrate reference --seeds 101,102,103 --exclude-seeds 0-9 --out calibration.json
evalogy ontology compare reference organisation built --calibration calibration.json --json
```

`calibrate` chooses the threshold and the margin on organisations generated from the calibration seeds, never on study data. Seeds are comma-separated integers or inclusive ranges. The command refuses an empty list, and it refuses any seed in `--exclude-seeds`, where you list the study seeds. The output file must be new. The result is identical byte for byte for the same inputs.

For each seed and each noise level from 0 to 3, the command generates the organisation in a temporary directory and writes perturbed builds of the reference through the loader:

| Perturbation | Build | Expected outcome |
| --- | --- | --- |
| `rename_reorder` | Every element gets a new identifier, and files and lineage are reversed. | Every element is found. |
| `removal:F` | Each element loses `floor(F × n)` of its `n` evidence units (`--fractions`, default `0.1,0.25,0.5`, each strictly between 0 and 1). | Found when more than half of its units remain. |
| `split` | Each property with an even number of units is divided into two equal halves. | Not found. |
| `merge` | Properties with the same number of units are paired and each pair becomes one element. | Neither is found. |

Only elements with evidence enter the decisions. Functions, which align by expression, and boundaries, which follow their owner, do not. The units are the canonical ones: an exact noise copy counts as its original. An element keeps its identity only when a strict majority of its units remain in one built element, so equal halves and equal merges lose it. Pieces of unequal size are left out on purpose. With a piece of two thirds of the units, no margin can tell a split from a removal, because only one candidate reaches the threshold.

The threshold scans every distinct nonzero similarity that occurs, as an exact fraction, and keeps the value with the highest balanced accuracy of the found and not-found decisions, pooled over all builds and noise levels. The smallest such value wins a tie. The margin is then the smallest multiple of 1/100 at which no split or merged element is found and every renamed element still is. When no such margin exists, `mu_attained` is false and the file holds the smallest margin that leaves the fewest split or merged elements found.

The file holds `tau` and `mu` as exact fractions and floats, the balanced accuracy at the selected threshold with margin zero and at the chosen margin, the confusion counts per perturbation and noise level, the seeds, the fractions, the reference digest, the ground-truth rule and the instrument version. `compare --calibration` takes the threshold and the margin from the file and refuses a file made for a different reference. It cannot be combined with `--threshold` or `--margin`.

## Restricted suite

```sh
evalogy ontology reduce latest tests/fixtures/borea-without-periods/ontology \
  --remove R1 --remove erp --control-draws 100 --control-seed 42 --pass-bar 0.9 --json
```

Use a run ID or `latest`. Each removal starts with the full reference suite. Use `--each-element` in place of the named removals to try every removable element once. The command reads the named suite, run receipt and stored log. It makes no model calls or changes to the store.

Use repeatable `--stale-as-of YYYY-MM-DD` for the coverage on each date. A stale row can accompany an element removal. Each row projects the same reference suite and reports the missing facts in `removed_elements`. A stale ontology holds elements that have started, their declared starts and the ends that have happened by the date. A known end leaves the element itself in coverage. For a stale row, `had_direct_probes` reports whether a probe depended on any missing fact.

Coverage includes element and boundary identifiers. Removing an element takes its declared boundaries. An object type takes its properties and all incoming and outgoing links. A source takes the properties and links recorded only there, and any rule that names the source. Removing the governance documents source takes every rule and permission. Removing a role takes its permission. Removing a property excludes its refused variants as well as its ordinary probes, preserving the variants of other properties covered by the same permission. Rules scoped to a removed type or property also leave the coverage. A function leaves coverage with its owner or any property or link its expression needs. To remove a key or naming property directly, remove its object type. A probe keeps its identifier and stays in the restricted suite exactly when all its dependencies are in the coverage.

The suite digest uses the same canonical Blueprint encoding as derivation. The suite, receipt and log must identify the same derivation, and the supplied ontology must match its digest. The receipt must include the SHA-256 of the stored log. If the deriver version differs from the current one, or a probe lacks a required evidence source in `depends_on`, derive the suite again and run it again.

The log must hold exactly one outcome for each probe and attempt from 1 through the recorded epoch count. Each sample's input, target and probe metadata must match the dataset built from the verified suite. Inspect's `error` or `invalidation` field disqualifies a sample. Evalogy builds the suite's manifest in memory and replays the deterministic scorer named in the receipt using the logged messages and final model output. The stored grade, pass flag, accuracy, provenance, refusal, failure cause and scorer version must match. A mismatch identifies the probe, attempt and field.

Each report lists key and naming properties in `non_removable` with their owning type. Each removal’s `had_direct_probes` says whether any reference probe explicitly depended on the named element, before any cascade. A zero detection loss can therefore be distinguished from zero direct coverage.

Each removal reports the probe IDs and counts kept and excluded in each family. Its `by_level` gives the counts kept and excluded over the reference `total` for each level. The report names the table in `level_table_version`. The reference and restricted results give strict pass^k, mean pass rate and the verdict label. A probe fails if any attempt fails. In `detections_lost`, divide failed attempts and each cause count by `attempts` (all excluded attempts), and failed probes by `probes` (all excluded probes). `reference_detections` gives the same counts over the full suite.

Rows for different removals are not additive because one failed attempt can be lost by several removals. Every report carries this sentence in `non_additivity`. For multiple removals, `overlap.pairs` reports each pair's `elements`, common `excluded_probes` and common `failed_attempts`. Compare `overlap.distinct_failed_attempts`, the number lost at least once, with `overlap.sum_failed_attempts`, the sum over rows.

Each control states its question. Treat the two results as answers to different questions.

- `control.by_family` asks “Among probes of the same families, does this removal lose more than a random exclusion of the same size?” It matches the targeted count within each family and level: a random exclusion takes from each (family, level) group as many probes as the removal took. `matching` states which rule was used, `family_and_level` or `family`. Level matching always applies to a report computed from a removal, because the quota comes from the removed probes. If any group could not supply its quota, the control falls back to matching by family alone and `matching` says `family`. A report stored before this field existed has no `matching` key and matched by family alone. The report text names the matching beside the method.
- `control.by_size` asks “Does this removal lose more than a random exclusion of the same size from the whole suite?” It matches the total excluded count.

For each statistic, `failed_attempts` and `failed_probes`, read `informative` first. It is true exactly when two allowed exclusions can lose different amounts of that statistic. For example, if three probes have one, two and three failed attempts, excluding one can vary the loss of attempts. Every choice loses one failed probe. The distributions give the minimum, median and maximum over the exclusions evaluated. The tail includes ties.

- At up to 4,096 possible exclusions per control, `method` is `exact`. Evalogy enumerates each allowed set once. Divide `count_at_least_target` by `enumerated` to obtain `share_at_least_target`. For failure counts `[1, 0, 0]`, excluding the first probe gives a tail of 1/3. A forced exclusion has a denominator of one.
- Above 4,096, `method` is `monte_carlo`. The raw hit count `b` is `count_at_least_target`, and `B` is `draws`. The estimated `share_at_least_target` is `(b+1)/(B+1)`. Each draw samples uniformly without replacement within each pool. Draws can repeat the same exclusion. Families and probe IDs start in lexical order. Python’s `random.Random` takes the string `f"{seed}:{name}"` with its default version-2 seeding, where `name` is `by_family` or `by_size`. Both streams use only `random()`. The CLI takes the draw count and integer seed for any control that needs sampling.

A verdict-label flip and a pass-bar crossing are separate results. A rate equal to the bar meets it. An empty restriction has `evaluable: false`, a null restricted result and null flips. A removal that excludes zero probes keeps the reference result and has zero loss.

This measures the loss of detection over the reference suite, not what a suite written from the reduced ontology by other means would detect.

### Restrict by a stored build

```sh
evalogy ontology reduce latest reference --build experiment --organisation borea \
  --threshold 0.5 --margin 0.05 --control-draws 100 --control-seed 42 --json
```

Pass the build directory containing `outcome.json`. Supply all three comparison options with `--build`. It replaces `--remove`, `--each-element` and `--stale-as-of`. Reduction reads the stored run and prints the report without writing files or calling a model.

The command checks the reference and organisation digests against the suite's verified derivation. It hashes the same public file bytes the builder used, including whitespace, and checks the corpus hash in the outcome. For a successful build it checks the hash of the files loaded from `built/` and runs the ontology comparison again. A missing or malformed outcome, a digest mismatch, or a missing corpus digest exits 3. A void outcome recorded before a corpus could be read has no digest linking it to an organisation.

JSON adds a `build` object. Its `reference_digest`, `organisation_digest`, `corpus_digest`, `built_digest`, `suite_digest`, `run` and `log_digest` identify the inputs. It records `model`, `declared_quantisation`, `declared_server`, `declared_context_window`, `limits`, `status` and `reason` from the outcome. The exact `threshold` and `margin`, the comparison counts in `layers`, and the sorted list of found facts in `coverage` use the comparison format. `reference` holds the full-suite verdict recomputed from every verified attempt.

A successful build produces one row in `removals` for the combined set. Each missing boundary removes that date fact. A missing element also takes its boundaries and dependants under the reduction rules. If comparison misses a key or naming property, reduction removes its owning type. The top-level `non_removable` names those properties and owners. A property or link also leaves when all its sources are removed together. Both the build and the row list the final `removed_elements`. The build's `cascade` lists exactly those removed facts that comparison found. For example, a wrong type for Borea's `engagement_days_sold` can leave the expression of `client_total_days_sold` matched, but removing the operand also removes the function. A build row's `had_direct_probes` refers to the facts missing before this closure.

Read the row's `restricted`, `detections_lost`, `flips` and controls as for a manual removal. When few probes remain, a control statistic is informative only if some allowed choice of the remaining probes changes its loss. Removing all probes forces a single exclusion in each control and gives a null restricted verdict. `build.evaluable` is true when the build produced a restricted verdict.

A verified failed build, including a void build with a matching corpus digest, produces a completed report with `ok: true` and `build.evaluable: false`. Count it once for its model. It has the full-suite verdict, zero covered facts, all reference facts in `removed_elements`, an empty `cascade`, and null `built_digest` and `layers`. The empty `removals` array carries no restricted verdict, detection loss, flips or controls.

## Class ablation

`evalogy ontology ablate ONTOLOGY SUITE BASELINES` measures which baseline failures a restricted suite can still detect. Supply the reference ontology directory, its unsealed derived suite JSON and the report saved by `ontology baselines --out`. Each `--class` option produces one row. Join names with `+` to remove their union in one row. The existing element removal rule cascades from the selected elements. A probe stays only if all its dependencies remain covered.

| Class | Elements selected for removal |
|---|---|
| `functions` | All behaviour functions |
| `rules` | All precedence rules |
| `periods` | Every start and end boundary fact across the ontology. Its owner stays. |
| `actions` | All behaviour actions |
| `permissions` | All governance permissions |
| `governance` | All roles, permissions and precedence rules. The documents source stays, preserving facts such as property retirements. |

For the authored professional-services suite, run the following command using the paths to the derived suite and its baseline report.

```sh
evalogy ontology ablate ontologies/professional-services/ontology suite.json baselines.json \
  --class functions --class rules --class periods --class actions --class permissions \
  --class governance+actions --json
```

Of the **N = 299** probes, `most_recent` fails **K = 47**. Removing `rules` drops **m = 6** probes, including **x = 4** failures. A random set of six probes can contain four, five or six failures and lose at least as many detections. With C denoting the binomial coefficient, the exact one-sided probability is

```text
P(X ≥ 4) = sum from i = 4 to 6 of C(47,i) C(252,6-i) / C(299,6) ≈ 0.006399.
```

The six rows yield 36 tests. Applying Benjamini–Hochberg once across them gives q = 0.010 (rounded) for this cell. A row that removes zero probes has status `not_evaluable` and no cells. Strategies with zero failures appear once in `excluded_strategies`. Each cell supplies numeric `p` and `q` and fractions `p_exact` and `q_exact` for exact rounding. Use `--out FILE` to save the JSON to a new file.

## Run conditions

`evalogy run --suite borea --model ollama/test --condition ontology --ontology PATH`
gives the model the definitions from a validated ontology. The directory may hold the
reference ontology or a built one. Use `--condition scaffold` for the fixed procedure
for disagreements, disclosure and action requests. The default, `none`, gives the model
the original prompt. Only derived suites accept the two additional conditions. The
older `--scaffold` option selects a prompt for hand-written suites.

On a derived suite each attempt has 120 messages and 1,800 seconds. An attempt commits an answer by calling `submit`, or by a reply without tool calls that holds exactly one `ANSWER:` line; a reply with neither gets one reminder naming both forms, and a second one ends the attempt with no answer. An attempt stopped by the message limit without a committed answer fails. A provider or network error is retried once from scratch. At most eight questions run at once. A run in which more than 1% of attempts were stopped by the clock or the output length is void. Hand-written suites keep 40 messages and 600 seconds.

The conditions use identical questions, tools and submit descriptions. The optional
block immediately precedes the shared refusal instructions. The ontology template
uses public field labels and includes element identifiers for cross-references.
The rendered ontology states the values an enumeration may take and the values a precondition requires; it states no value of any object.
The renderer reads only the typed ontology.

The receipt's protocol records the condition and the SHA-256 of the complete UTF-8
system message and submit description. For the ontology condition it also records
the SHA-256 of the rendered block, the canonical ontology content digest and
`reference_ontology`. The latter compares the content digest with the suite's
derivation. Importing the Inspect log recovers this evidence.

Use `--quantisation TEXT`, `--server TEXT` and `--context-window TOKENS` to record
operator declarations. The receipt names them `declared_quantisation`, `declared_server`
and `declared_context_window`. With a declared window, the planner counts the characters
in the complete system message, every tool description including submit, and the longest
question. It divides the total by three, rounds up, and adds **2,048 tokens** for conversation.
This deliberately conservative estimate makes no model call. A total above the declared
window blocks execution. Equality fits.

An attempt is stopped by the harness when it reaches the time or working limit, or when
its final model output has stop reason `max_tokens` or `model_length`. When more than 1% of
a run's attempts are stopped, the run ends in the terminal status `void`. The log, receipt
and diagnostics identify each stopped attempt. A void run has no verdict or gate and cannot
enter a comparison or reduction. Below that share, a stopped attempt that fails for want of an
answer, evidence or action gets the cause `stopped_by_clock` or `stopped_by_length`; one
that already disclosed a value or took a wrong action keeps that cause. An earlier model call that hits a limit and
recovers does not stop the attempt.

A comparison of derived runs guards the suite digest, condition and, for two ontology
runs, the rendered ontology digest. Use `evalogy compare A B --intervention condition
--require-comparable` to compare different conditions with every other dimension fixed.
Changing only the ontology within the ontology condition is a different protocol.
Baseline scoring and reduction use the same deterministic evidence in every condition.
Reduction reports the original condition. Derived logs from before these options used
the original prompt and reduce under `none`.
