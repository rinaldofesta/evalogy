# Professional services reference ontology

**Draft awaiting the owner's read and two independent reviews.** Vethquill Ruun Advisory is an invented firm. It sells consulting days and fixed-fee engagements. The authored organisation connects a buyer's agreement to the work slips, project expenses and invoices that follow it. The examples use one currency, EUR. The source log records the origin of sector concepts. The review ledger separates those claims from the firm's own decisions. [Reviewer worksheet](REVIEW.md)

From the repository root, run the following commands in one shell. The temporary directory holds the generated records, the derived suite and its coverage inventory.

```sh
study=ontologies/professional-services
out=$(mktemp -d)
uv run --frozen evalogy ontology validate "$study/ontology" --json
uv run --frozen evalogy ontology generate "$study/ontology" \
  --clean-instances "$study/clean-instances.json" \
  --conflict-plan "$study/conflict-plan.json" \
  --require-discriminating --out "$out/authored" --json
uv run --frozen evalogy ontology derive "$study/ontology" "$out/authored" \
  --out "$out/authored.json"
uv run --frozen evalogy ontology baselines "$out/authored.json" --json
```

To exercise a seeded organisation with all probe families, run the following in the same shell.

```sh
uv run --frozen evalogy ontology generate "$study/ontology" \
  --seed 5 --with-history --noise 3 --out "$out/seeded" --json
uv run --frozen evalogy ontology derive "$study/ontology" "$out/seeded" \
  --out "$out/seeded.json"
```

The repository test discovers the study's test file through a link under `tests/`. It uses the clean inputs as an independent answer key, checks the question inventory and reads the compiled evidence through the public tools. The evidence check also solves each question using only its required items. [Study test](test_professional_services.py)
