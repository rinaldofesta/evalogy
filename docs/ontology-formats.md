# Ontology files and shared formats

Validate an ontology directory with `tessera ontology validate PATH --json`. On success the command returns `{"ok": true, "digest": "..."}` and exits 0. Invalid input exits 3. The error message names the file and, for an invalid field or reference, its location.

## Ontology directory

The directory contains two UTF-8 JSON objects, `structure.json` and `public_source_log.json`. Both are required. Extra files, unknown fields and repeated JSON keys are errors. The [Borea Advisory ontology](../tests/fixtures/borea/ontology/) is a complete example.

In `structure.json`, each of the four maps below is keyed by element identifier. An identifier starts with an ASCII letter or digit. The remaining characters may also include hyphens and underscores. An identifier occurs only once across the four maps.

| Map | Fields | Example |
|---|---|---|
| `sources` | `kind` is `records`, `documents` or `messages`. The map key is the source name. | `"erp": {"kind": "records"}` |
| `object_types` | `key_property` and `naming_property` name properties owned by this type. Questions refer to an object by its naming property. Omitting it selects the key property. | `"client": {"key_property": "client_id", "naming_property": "client_name"}` |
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

The digest is the lowercase hexadecimal SHA-256 of the parsed ontology. To reproduce it, serialize one object with the keys `structure` and `public_source_log` and the corresponding parsed documents as values. Include default values (an omitted citation becomes `null` and an omitted naming property becomes the key property) and the parsed URL spelling. Sort object keys and the three unordered lists (`sources`, `one_of` and `modelling_choices`). Encode with Python's `json.dumps(sort_keys=True, ensure_ascii=True, separators=(",", ":"))` and hash its UTF-8 bytes without a trailing newline.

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
tessera ontology generate tests/fixtures/borea/ontology --clean-instances tests/fixtures/borea/clean-instances.json --out borea --json
```

Generation accepts a new path or an empty directory and refuses a symbolic link. It publishes the completed directory in one rename.

| File | Contents | Reader |
|---|---|---|
| `clean/instances.json` | Clean instances, reusable as input to the second command | Generator and deriver |
| `raw/records/records.json` | JSON array of structured records | Agent's records tools |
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

### Projection and lineage

Each dated instance produces one record per named source. Its opaque identifier is the SHA-256 of the JSON pair `[source, private_instance_id]` encoded as described below. Every record carries the object's key. The other fields are the present properties and links recorded by that source. A link field holds the target's key value.

The key field keeps its ontology name. Other fields drop an owning type prefix such as `engagement_` when the shortened name is valid and unambiguous. An all-digit name gets a `field-` prefix. Further link targets, in private identifier order, occupy separate scalar fields with the first available suffix from `-2` upwards. Suffixes also disambiguate field names that coincide after projection.

The manifest maps each raw field to its property or link. The key field also instantiates the object type and the recording source. Each entry names the private instance in `clean_record`. A supplied file can omit values across the whole organisation, as Borea does with the discount. Such a value contributes no evidence.

### Digests and tool access

The clean instances, raw records and private manifest use ASCII-escaped JSON, sorted object keys, compact separators and a final LF. Each digest is the lowercase hexadecimal SHA-256 of the file bytes. The `organisation` digest hashes the map from the three relative POSIX paths to their digests, with the same encoding. The generator saves these four digests alongside the ontology digest in `private/digests.json`.

Set `TESSERA_OUT` to the generated `raw/` directory when starting `python -m tessera.mcp.records_server`. `list_records(source)` lists that source's identifiers and `read_record(identifier)` returns one structured record or `NOT_FOUND`. The registry credits each field returned by a successful read as `identifier#field`.

## Derived suite

```sh
tessera ontology derive tests/fixtures/borea/ontology borea --out suites/borea.json --json
```

Use the ontology that generated the organisation and a new suite file path. Derivation requires at least one raw record and verifies the ontology, each input file and the organisation digest before it uses the file contents. Regenerate organisations with the earlier file layout from their original seed or clean instances.

The suite is a Blueprint. Each raw field becomes a claim with its evidence unit as the ID and the record’s source, identifier and date. Compiling into `out/` writes `out/records/records.json` byte for byte as generated and `out/manifest.json` with claim locators only. Set `TESSERA_OUT` to `out/` to serve the compiled records.

The `lookup_no_link` family asks for a present property recorded by exactly one source, in a structured record that also names the object. It excludes the key and naming properties. Each probe ID joins the family, private instance ID and property ID with colons. The probe’s `depends_on` lists the object type, naming property and requested property. A missing name or a name shared by instances of the same type increments `skipped_objects` once per skipped instance.

The Blueprint’s `derivation` records `ontology_digest`, `organisation_digest` and `deriver_version`. The command’s `digest` is the SHA-256 of the suite file bytes, using the same JSON encoding as the organisation files.
