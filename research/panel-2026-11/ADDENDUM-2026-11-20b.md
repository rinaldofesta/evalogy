# Second addendum of 2026-11-20, 13:55 CET

Written after reading the runs listed in `ledger-void-c25.jsonl`, and before any run of the harness below.

## What was found

Every run so far used the framework's default of 25 concurrent samples.

- OpenAI, stage 1: the four models returned the same figures to the last digit (mean 62.1%, pass^3 0%). In
  each run the same 25 epochs, the first concurrent batch, ended at the 600-second limit after eight model
  requests that all timed out, with no answer received; the other 41 epochs passed in about 17 seconds each.
  These figures say nothing about a model. One diagnostic run of `gpt-6-luna` at six concurrent samples had
  no time-limited epoch (pass^3 100%); its result has been seen.
- Local: the server answers 25 concurrent samples so slowly that the median sample took 350 to 434 seconds
  of the 600 allowed, and 5 epochs in two runs ended at the limit. Its gateway also answered "no matching
  route" to one request in each of four runs, which ended those runs at once; each passed when started again.
  Four completed local runs have been seen: B0 81.8% and 86.4% (seeds 0, 1), R1 95.5% and 95.5%.

## What changes

One harness for every model, in `tessera_panel.py`: six samples at a time, six connections, and a sample that
ends in an error is tried again up to three times. The protocol (suite, seeds, scaffolds, k, scorer, the
600-second limit) does not change.

Every run made at 25 concurrent samples is void, the ones without a time-limited epoch included, so that no
run is kept or dropped for its result. Their spend, 1.92 USD, counts against the budget. Every cell is run
again under the harness above, `gpt-6-luna` included.

A rule added for what follows: a run in which an epoch ends at the time limit with no completed model
request is void and run again; an epoch that ends at the limit after the model answered counts as a failure
of that epoch, and each table reports how many there were.

The readings, the stages, the models and the budget do not change.
