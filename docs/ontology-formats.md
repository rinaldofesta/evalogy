# Ontology files and shared formats

Validate an ontology directory with `tessera ontology validate PATH --json`. On success the command returns `{"ok": true, "digest": "..."}` and exits 0. Invalid input exits 3. The error message names the file and, for an invalid field or reference, its location.

## Ontology directory

The directory contains two UTF-8 JSON objects, `structure.json` and `public_source_log.json`. Both are required. Extra files, unknown fields and repeated JSON keys are errors. The [Borea Advisory fixture](../tests/fixtures/borea/) is a complete example.

In `structure.json`, each of the four maps below is keyed by element identifier. An identifier starts with an ASCII letter or digit. The remaining characters may also include hyphens and underscores. An identifier occurs only once across the four maps.

| Map | Fields | Example |
|---|---|---|
| `sources` | `kind` is `records`, `documents` or `messages`. The map key is the source name. | `"erp": {"kind": "records"}` |
| `object_types` | `key_property` names a declared property owned by this object type. | `"client": {"key_property": "client_id"}` |
| `properties` | `owner` names an object type. `sources` lists the declared sources that record the value. | `"client_id": {"owner": "client", "value_type": "text", "sources": ["crm", "erp"]}` |
| `links` | Direction runs from `from_type` to `to_type`, both declared object types. Cardinality is read in that direction. `sources` lists the sources that record the link. | `"engagement_client": {"from_type": "engagement", "to_type": "client", "cardinality": "many_to_one", "sources": ["crm"]}` |

A property's `value_type` is `text`, `person`, `count`, `money`, `percent`, or an enumeration such as `{"one_of": ["in_progress", "delivered"]}`. Cardinality is one of `one_to_one`, `one_to_many`, `many_to_one` or `many_to_many`. Source lists and enumerations each contain at least one distinct member and reject repeats.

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

All 18 elements of the Borea fixture are modelling choices. Its public-source log lists each identifier and leaves `public_sources` empty.

## Content digest

The digest is the lowercase hexadecimal SHA-256 of the parsed ontology. To reproduce it, serialize one object with the keys `structure` and `public_source_log` and the corresponding parsed documents as values. Include default values (an omitted citation becomes `null`) and the parsed URL spelling. Sort object keys and the three unordered lists (`sources`, `one_of` and `modelling_choices`). Encode with Python's `json.dumps(sort_keys=True, ensure_ascii=True, separators=(",", ":"))` and hash its UTF-8 bytes without a trailing newline.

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
