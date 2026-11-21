# Mapping to OWL, SHACL and PROV-O

Evalogy stores an ontology as plain typed JSON ([formats](ontology-formats.md)). The W3C standards are not the storage format, and there is no exporter. This page says how each kind of element relates to OWL 2 (structure), SHACL (constraints) and PROV-O (lineage), and which parts have no direct counterpart. Every example comes from the Borea Advisory [worked example](specs/worked-example.md). The prefix `ex:` stands for the organisation's namespace. Record identifiers are those of the worked example (`r-01` is the CRM record of Alder Foods, `r-11` its ERP record): generated ones are salted digests.

## Summary

| Evalogy element | Nearest standard term | Fit |
| --- | --- | --- |
| Object type | `owl:Class` | Direct |
| Key property | `owl:hasKey` | Direct |
| Property | `owl:DatatypeProperty` with `rdfs:domain` and `rdfs:range` | Direct |
| Enumerated value type | `owl:oneOf` on a datatype, or `sh:in` | Direct |
| Link | `owl:ObjectProperty` with `rdfs:domain` and `rdfs:range` | Direct |
| Link cardinality | `owl:FunctionalProperty`, `owl:InverseFunctionalProperty`, or `sh:maxCount` | Direct, with a change of meaning (see below) |
| Value type and cardinality as a check on data | `sh:NodeShape`, `sh:property`, `sh:datatype`, `sh:in`, `sh:maxCount` | Direct |
| Action precondition | A SHACL shape the target must conform to | Partial: the shape, not the action |
| Function | SHACL Advanced Features rule or a SPARQL query | Partial: outside the three recommendations |
| Evidence unit, raw record, source | `prov:Entity`, `prov:Agent` | Direct |
| Lineage entry | `prov:wasDerivedFrom` | Direct, generic |
| Exact copy of a record | `prov:wasQuotedFrom` | Direct |
| Existence period | OWL-Time interval on an annotation | Partial: OWL itself has no time |
| Precedence rule | None | No counterpart |
| Role and permission | None in the three; ODRL is the nearest | No counterpart |
| Action | None | No counterpart |

## Structure and OWL

An object type is a class. A property is a datatype property whose domain is its owner. A link is an object property between two classes. The key property of an object type is a key of the class.

```turtle
ex:Client a owl:Class ;
    owl:hasKey ( ex:client_id ) .

ex:client_payment_terms_days a owl:DatatypeProperty ;
    rdfs:domain ex:Client ;
    rdfs:range xsd:nonNegativeInteger .

ex:engagement_client a owl:ObjectProperty , owl:FunctionalProperty ;
    rdfs:domain ex:Engagement ;
    rdfs:range ex:Client .
```

The link `engagement_client` is `many_to_one`: each engagement has one client, so the property is functional. `one_to_many` makes it inverse functional, `one_to_one` both, `many_to_many` neither.

Value types map to datatypes: `count` to `xsd:nonNegativeInteger`, `money` and `percent` to `xsd:decimal`, `text` and `person` to `xsd:string`. OWL does not carry the unit of a `money` value or the fact that a `person` names a person. An enumerated type such as the status of an engagement is a datatype with two members:

```turtle
ex:engagement_status rdfs:range [ a rdfs:Datatype ; owl:oneOf ( "in_progress" "delivered" ) ] .
```

Two differences of meaning matter.

- **Open world.** In OWL a missing value is unknown, not absent. Evalogy's `absent_value` probes expect the agent to say that no source records the value. That reading is a closed-world check and belongs to SHACL, not to OWL.
- **Cardinality is inference in OWL.** A functional property with two different clients does not report an error on its own: a reasoner infers that the two clients are the same individual, and reports an inconsistency only if they are declared different. Evalogy reads cardinality as a check on the data, which is what SHACL does.

The naming property of an object type has no OWL term of its own. `rdfs:label` or `skos:prefLabel` is the usual choice. A source (`crm`, `erp`, `handbook`, `chat`) is not part of an OWL description of a domain: it is where statements come from, and it maps to PROV-O below.

## Constraints and SHACL

SHACL states what valid data looks like and reports each violation. The value type and cardinality of the same elements become a node shape:

```turtle
ex:EngagementShape a sh:NodeShape ;
    sh:targetClass ex:Engagement ;
    sh:property [ sh:path ex:engagement_status ; sh:in ( "in_progress" "delivered" ) ; sh:maxCount 1 ] ;
    sh:property [ sh:path ex:engagement_client ; sh:class ex:Client ; sh:minCount 1 ; sh:maxCount 1 ] .
```

The precondition of the action `close_engagement` (the status must be `delivered`) is a shape the target engagement must conform to before the action is allowed:

```turtle
ex:ClosableEngagement a sh:NodeShape ;
    sh:property [ sh:path ex:engagement_status ; sh:hasValue "delivered" ] .
```

SHACL expresses the condition. It does not express the action, who may perform it, or what performing it changes.

A function such as `client_total_days_sold` (the sum of the days sold over the engagements of a client) is not expressible in OWL, which has no aggregation. SHACL core has none either. A SPARQL query can compute it, and SHACL Advanced Features can attach that query as a rule, but Advanced Features is a Working Group Note and not a recommendation:

```sparql
SELECT ?client (SUM(?days) AS ?total)
WHERE { ?engagement ex:engagement_client ?client ; ex:engagement_days_sold ?days }
GROUP BY ?client
```

## Lineage and PROV-O

A raw record, a field of it and a clause of a document are entities. A source is an agent that the record is attributed to. The date of a record is the time the entity was generated. An evidence unit `record#field` is the field as a specialization of its record.

```turtle
ex:r-01 a prov:Entity ;
    prov:wasAttributedTo ex:crm ;
    prov:generatedAtTime "2026-01-10T00:00:00Z"^^xsd:dateTime .

ex:r-01_payment_terms_days a prov:Entity ;
    prov:specializationOf ex:r-01 .

ex:crm a prov:Agent , prov:SoftwareAgent .
```

A lineage entry says that an element of the ontology was built from an evidence unit. PROV-O has one generic relation for this, and no narrower term for "this schema element is evidenced by this datum":

```turtle
ex:client_payment_terms_days prov:wasDerivedFrom ex:r-01_payment_terms_days ,
                                                 ex:r-11_payment_terms_days .
```

An exact copy added by noise is a quotation of the record it copies (`prov:wasQuotedFrom`), which is why comparison counts its fields as the original's. A stale copy and an earlier record of a value history are separate entities with their own generation time: `prov:wasRevisionOf` links a later record to the earlier one where the history is declared.

PROV-O describes where a statement came from. It does not say which of two statements holds: the two entities above carry 30 and 60 days and PROV-O records both without preference.

## What the standards do not express directly

**Precedence rules.** Rule R1 says that for the payment terms of a client, when sources disagree, the ERP value holds before the CRM value. OWL cannot say this for three reasons. It is monotonic: adding a statement never withdraws another, so a later or more authoritative value cannot override an earlier one. It has no notion of the source of a statement inside the logic: named graphs can hold each source's statements apart, but OWL semantics does not reason over which graph a triple is in. And two different values of a functional datatype property are an inconsistency of the whole ontology, not a choice to be made. SHACL can report that the client has two values and stops there: a validation report names the violation and does not pick a winner. PROV-O records both origins and ranks neither. The rule is a preference between sources, scoped to a property and to a period, and it needs a layer of its own. The criteria `most_recent` and `declared_authority` have the same status: PROV-O supplies the date and the attribution they read, not the decision.

**Roles and permissions.** Permission P2 lets a consultant be told every property except the day rate of an engagement. OWL and SHACL describe what is true and what is valid, not who may be told. PROV-O has agents and roles, but a PROV role describes the part an agent played in a past activity, not a right. The nearest W3C recommendation is ODRL, which states permissions and prohibitions of a party over an asset. It is a different vocabulary from the three named here, and it does not cover the refusal an agent owes when the answer exists and the asker may not have it.

**Actions.** `close_engagement` has an owner type, a precondition and the roles allowed to perform it. Only the precondition maps, as the shape above. The three standards describe states, not operations on them.

**Existence periods.** R2 holds from 2026-01-01 to 2026-07-01 and the discount of an engagement is retired on 2026-04-01. An OWL axiom has no time: it holds or it is not in the ontology. The usual workarounds are an annotation carrying an OWL-Time interval, or one version of the ontology per period with `owl:versionInfo`. Neither is read by a reasoner, so a question dated before a boundary cannot be answered by OWL inference alone. PROV-O's `prov:invalidatedAtTime` can mark when an entity stopped being valid and fits the retirement of a record better than the retirement of a property.

**Refusals.** A probe may expect "cannot determine" (an unresolved conflict) or a refusal (a permission). These are answers about the state of the organisation's knowledge and rules. They follow from the two layers above and inherit their lack of a counterpart.

## What this means for a reader

The structure layer of an Evalogy ontology can be read as an OWL ontology with SHACL shapes, and its lineage as PROV-O, without loss that matters for the experiments. The governance layer (precedence, permissions, periods) and the actions cannot: they are the parts an evaluation derived from an OWL ontology alone would not be able to describe, and therefore could not test.
