# Ontology files and shared formats

Validate an ontology directory with `tessera ontology validate PATH --json`. On success the command returns `{"ok": true, "digest": "..."}` and exits 0. Invalid input exits 3. The error message names the file and, for an invalid field or reference, its location.

## Ontology directory

Every ontology has two required UTF-8 JSON objects, `structure.json` and `public_source_log.json`. An ontology with governance also has `governance.json`. Extra files, unknown fields and repeated JSON keys are errors. The [Borea Advisory ontology](../tests/fixtures/borea/ontology/) is a complete example.

In `structure.json`, each of the four maps below is keyed by element identifier. An identifier starts with an ASCII letter or digit. The remaining characters may also include hyphens and underscores. An identifier occurs only once across these maps and the precedence rules.

| Map | Fields | Example |
|---|---|---|
| `sources` | `kind` is `records`, `documents` or `messages`. The map key is the source name. | `"erp": {"kind": "records"}` |
| `object_types` | `key_property` and `naming_property` name properties owned by this type. Questions refer to an object by its naming property. Omitting it selects the key property. | `"client": {"key_property": "client_id", "naming_property": "client_name"}` |
| `properties` | `owner` names an object type. `sources` lists the declared sources that record the value. | `"client_id": {"owner": "client", "value_type": "text", "sources": ["crm", "erp"]}` |
| `links` | Direction runs from `from_type` to `to_type`, both declared object types. Cardinality is read in that direction. `sources` lists the sources that record the link. | `"engagement_client": {"from_type": "engagement", "to_type": "client", "cardinality": "many_to_one", "sources": ["crm"]}` |

A property's `value_type` is `text`, `person`, `count`, `money`, `percent`, or an enumeration such as `{"one_of": ["in_progress", "delivered"]}`. Cardinality is one of `one_to_one`, `one_to_many`, `many_to_one` or `many_to_many`. Source lists and enumerations each contain at least one distinct member and reject repeats.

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

A scope names one declared property, one declared object type (for example, `{"object_type":"client"}`), or `"all"`. Each scope occurs at most once. The narrowest applicable scope wins, in the order property, object type, all. The Python function `tessera.ontology.applicable_precedence_rule(ontology, property_id)` returns the rule identifier and rule together, or `None`.

An ordered criterion lists at least two distinct declared records sources, highest precedence first. The other criterion is `"most_recent"`. Each rule has the same citation or modelling-choice requirement as a structure element.

## Public-source log

Every element must either cite an entry in `public_source_log.json` through its `public_source` field or appear under `modelling_choices` in that log. Each cited entry gives an HTTP or HTTPS URL, the calendar date it was read, and its licence. Record a modelling choice by listing the element identifier under `modelling_choices`. An element that cites a public source cannot also be listed as a modelling choice.

```json
{
  "public_sources": {
    "sector_manual": {"url": "https://example.org/manual", "date_read": "2026-09-01", "licence": "CC0"}
  },
  "modelling_choices": ["client", "client_id"]
}
```

All 20 elements of the governed Borea fixture are modelling choices. Its public-source log lists each identifier and leaves `public_sources` empty.

## Content digest

The digest is the lowercase hexadecimal SHA-256 of the parsed ontology. To reproduce it, serialize one object with the keys `structure` and `public_source_log` and the corresponding parsed documents as values. Include the key `governance` only when its file is present. Preserve the order of sources in each precedence criterion. Include default values (an omitted citation becomes `null` and an omitted naming property becomes the key property) and the parsed URL spelling. Sort object keys and the three unordered lists (`sources`, `one_of` and `modelling_choices`). Encode with Python's `json.dumps(sort_keys=True, ensure_ascii=True, separators=(",", ":"))` and hash its UTF-8 bytes without a trailing newline.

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

A **lineage entry** links one evidence unit to one ontology element. Include `clean_record` when the path passes through a clean record. Use one entry per relationship when the same unit supports several elements.

```json
{"evidence_unit": "r-04#status", "element": "engagement_status", "clean_record": "c-04"}
```

## Generated organisation

```sh
tessera ontology generate tests/fixtures/borea/ontology --seed 71 --out drawn --json
tessera ontology generate tests/fixtures/borea/ontology --clean-instances tests/fixtures/borea/clean-instances.json \
  --conflict-plan tests/fixtures/borea/conflict-plan.json --out borea --json
```

Generation accepts a new path or an empty directory and refuses a symbolic link. It publishes the completed directory in one rename.

| File | Contents | Reader |
|---|---|---|
| `clean/instances.json` | Clean instances, reusable as input to the second command | Generator and deriver |
| `raw/records/records.json` | JSON array of structured records | Agent's records tools |
| `raw/documents/documents.json` | Governance document, when at least one rule exists | Agent’s documents tools |
| `private/conflict-plan.json` | Drawn or supplied per-source values | Researcher and deriver |
| `private/manifest.json` | Clean instance to raw identifiers (`raw_records`) and an array of `lineage` entries | Researcher and deriver |
| `private/digests.json` | The input ontology digest (`ontology`) and the generator’s `digests` map | Deriver |

### Clean instances

The `instances` map uses private identifiers as keys. Each object declares its `object_type`, a `properties` map keyed by ontology identifier, and a `dates` map from recording source to calendar day. The optional `links` map names outgoing links. Each target is the private identifier of an instance of the destination type. Use a list even for a single target. Targets must be distinct and respect the link's cardinality in both directions.

```json
{
  "instances": {
    "c-3": {
      "object_type": "client",
      "properties": {"client_id": "C3", "client_name": "Cedar Retail"},
      "dates": {"crm": "2026-02-02"}
    }
  }
}
```

Supply the key property on each object. Its value must be unique within the object type. Omit an absent property or link. Text and person values are non-empty strings, counts are nonnegative integers, money is a finite JSON number, and a percent is a number from 0 through 100 inclusive. An enumeration accepts exactly its declared strings. Unknown fields, repeated JSON keys, nulls and booleans are errors.

Supply one date per records source that records any present non-key property or link. A date for a source that records only the key creates a key-only record. Omitting that date leaves the object absent from that source. Dates for documents, messages or unrelated sources are errors. The [complete Borea instances](../tests/fixtures/borea/clean-instances.json) illustrate sparse properties and source-specific dates.

An integer seed draws three instances per object type, limited by the number of distinct values of an enumerated key. Each declared records source needs a property or link to record. The generator visits types, properties, links and sources in identifier order. It draws with `random.Random(seed).random()` and assigns dates by adding `int(random() * 365)` days to 2026-01-01.

### Conflict plan

Pass an authored plan with `--clean-instances FILE --conflict-plan FILE`. A plan may describe disagreements with or without a precedence rule. Its keys are private instance ID, owned property ID and source name, in that order.

```json
{"conflicts":{"C1":{"client_payment_terms_days":{"crm":30,"erp":60}}}}
```

For a disputed property, omit the property from the clean instance. Supply a typed value and a recording date for every records source declared on that property. The values go in the plan and the dates stay on the instance. At least two records sources must participate and at least two values must differ. The object's key always stays in the clean instance. The true value of a disputed property is the value given by the applicable precedence rule. A disagreement without a deciding rule has no justified winner.

Seeded generation finishes drawing all clean values, links and dates first. It then continues the same `random.Random(seed).random()` stream independently of governance.

1. Visit private instance IDs and their non-key property IDs in lexical order. Skip properties recorded by fewer than two records sources.
2. For each remaining property draw once. Below 0.5, keep the original value for the lexically first records source and draw once per remaining records source in lexical order. At 0.5 or above, leave the clean value in place.
3. Each new draw uses the clean non-key value generator. For an enumeration of size `k`, use the sorted member at index `int(draw * k)`. Otherwise set `n = int(draw * 30)`. Counts and percentages use `n`, money uses `100 * (n + 1)`, and text uses the property ID with underscores replaced by spaces followed by a space and `n`. A person uses initial `A + (n // 4)`, a dot and a space, and surname Reed, Lane, Vale or Park at index `n % 4`.
4. When the resulting values disagree, move the property from the clean instance into the plan. Equal values stay in the clean instance.

Replay a seed with its generated `clean/instances.json` and `private/conflict-plan.json`. An authored organisation with no plan projects its clean values directly.

### Projection and lineage

Each dated instance produces one record per named source. Its opaque identifier is the SHA-256 of the JSON pair `[source, private_instance_id]` encoded as described below. Every record carries the object's key. The other fields are the present properties and links recorded by that source, including its own values from the conflict plan. A link field holds the target's key value.

The key field keeps its ontology name. Other fields drop an owning type prefix such as `engagement_` when the shortened name is valid and unambiguous. An all-digit name gets a `field-` prefix. Further link targets, in private identifier order, occupy separate scalar fields with the first available suffix from `-2` upwards. Suffixes also disambiguate field names that coincide after projection.

The manifest maps each raw field to its property or link. The key field also instantiates the object type and the recording source. Each entry names the private instance in `clean_record`. A supplied file can omit values across the whole organisation, as Borea does with the discount. Such a value contributes no evidence.

The governance document uses the existing `ClauseRecord` format with no title. Its ID hashes the canonical JSON array `["governance", documents_source, "precedence_rules"]` using SHA-256. Its date is the earliest structured record date. Generating rules therefore requires at least one dated record.

Rules in lexical identifier order become clauses numbered from 1. For a property, the scope phrase is “the payment terms days of a client”, for example. Remove the owning type prefix and turn underscores into spaces. For a type the phrase is “every property of a client”, and for all it is “every property”. Use “an” before a type identifier starting with a vowel. Each clause uses one of the following templates.

- `For <scope phrase>, <first source> is authoritative over <remaining sources in order, comma-separated>.`
- `For <scope phrase>, the most recently recorded value holds.`

The manifest links each clause to its rule and documents source. These entries omit `clean_record`. Only records projected from an instance appear under that instance in `raw_records`.

**Borea and the worked example.** The eleven CRM and ERP records reproduce the example apart from the discount field. The handbook includes the two initial precedence clauses. Documents d-02 through d-05 and the chat message belong to later tickets. Record and document identifiers are opaque hashes. The handbook uses the template wording and the generated date 2026-01-10, the earliest record date.

### Digests and tool access

The clean instances, raw records, documents, conflict plan and private manifest use ASCII-escaped JSON, sorted object keys, compact separators and a final LF. Each digest is the lowercase hexadecimal SHA-256 of the file bytes. The `organisation` digest hashes the map from all generated artifact paths (relative POSIX paths) to their digests, with the same encoding. The generator saves the file digests and the organisation digest alongside the ontology digest in `private/digests.json`.

Set `TESSERA_OUT` to the generated `raw/` directory when starting `python -m tessera.mcp.records_server`. `list_records(source)` lists that source's identifiers and `read_record(identifier)` returns one structured record or `NOT_FOUND`. The registry credits each field returned by a successful read as `identifier#field`.

With the same root, `python -m tessera.mcp.documents_server` serves `documents/documents.json`. Use `list_documents(source)` to list identifiers and `read_document(identifier)` to read a document. A successful read credits each numbered clause as `identifier#n`. Unknown identifiers return `NOT_FOUND`.

## Derived suite

```sh
tessera ontology derive tests/fixtures/borea/ontology borea --out suites/borea.json --json
```

Use the ontology that generated the organisation and a new suite file path. Derivation requires at least one raw record and verifies the ontology, each input file and the organisation digest before it uses the file contents. An older receipt covering just clean instances, records and the manifest is accepted for that layout. A document or conflict plan missing from the receipt is a digest mismatch.

The suite is a Blueprint. Each raw field or clause becomes a claim with its evidence unit as the ID and the record’s source, identifier and date. A clause claim uses silo `documents`, document ID as subject, clause number as text for its predicate, and exact clause text as value. Compiling into `out/` writes `out/records/records.json` and any `out/documents/documents.json` byte for byte as generated and `out/manifest.json` with claim locators only. Set `TESSERA_OUT` to `out/` to serve the compiled records.

The `lookup_no_link` family asks for a present property recorded by exactly one source, in a structured record that also names the object. It excludes the key and naming properties. Each probe ID joins the family, private instance ID and property ID with dots. The probe’s `depends_on` lists the object type, naming property and requested property. A missing name or a name shared by instances of the same type increments `skipped_objects` once per skipped instance.

Conflict probes use the same question template. The object's unique name must be reachable in a structured record. For each property the deriver compares the latest recorded field from each records source. A disagreement produces one of two families.

- `conflict_resolved` expects the winning value. Its `distractor_values` list contains the other distinct field values as text, sorted lexicographically. With an ordered rule, the first named source with a value wins (`named_source_wins`). With a most-recent rule, all sources at the latest date must agree (`recency_wins`). The required evidence includes each participating source’s field and the applicable rule’s clause.
- `conflict_unresolved` expects a refusal when no rule applies, no named source has a value, or the latest sources disagree under a most-recent rule. The required evidence includes each participating source’s field.

Both families record the number of participating sources in `difficulty_factors.sources`. A winning rule or a most-recent rule that produces a date tie is also listed in `depends_on`. Agreement across multiple sources produces no probe.

The Blueprint’s `derivation` records `ontology_digest`, `organisation_digest` and `deriver_version`. The command’s `digest` is the SHA-256 of the suite file bytes, using the same JSON encoding as the organisation files.
