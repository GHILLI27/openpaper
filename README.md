# OpenPaper

A research grant that pays only when the paper is really open access.

A funder locks GEN for one researcher. The money is released when a paper by that
researcher's ORCID iD appears in the Crossref registry with an open licence
(CC BY or CC0), registered before the deadline. Otherwise the funder gets it back.

## The problem
Funders require open access, but checking it is manual and happens after the money
is already spent. OpenPaper holds the money until the public record shows it.

## Why GenLayer
The contract reads `api.crossref.org` itself. Each validator fetches the record and
must reach the same short verdict (`strict_eq`). No oracle, no admin, no LLM, and no
user supplied URL.

## Methods
| Method | Who | What it does |
|---|---|---|
| `open_grant(researcher, orcid, publish_within_seconds, award)` + GEN | funder | locks the grant (`award` = `-` for none) |
| `submit_paper(grant_id, doi)` | researcher | names the paper |
| `check(grant_id)` | anyone | reads Crossref and pays, rejects, or asks to retry |
| `refund(grant_id)` | funder | after the claim window, if no paper is waiting |
| `get_grant`, `get_config` | anyone | views |

## Deploy
Constructor `demo_mode`:
- `false` (real use): 30 to 730 days to publish, 30 day claim window.
- `true` (testing): 5 minutes to 1 day, 10 minute claim window, and papers registered
  before the grant are accepted so that existing papers can be used in a test.

## Run the tests
    python tests/test_open_paper.py

See `docs/` for the rules, the security notes and the Studio test plan.
