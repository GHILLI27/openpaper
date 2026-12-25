# Test plan

## Offline
`python tests/test_open_paper.py` runs the contract against a small fake runtime.
It covers payment, each rejection, outages, refund rules and input checks.
It does not replace a test on GenLayer.

## GenLayer Studio (demo_mode = true)
Paper used: 10.3390/publications4040030 (CC BY 4.0, ORCID 0000-0002-8689-4935).

1. get_config
2. open_grant twice: grant 0 with the right ORCID, grant 1 with 0000-0002-1825-0097
3. unknown DOI -> REJECTED_NOT_FOUND
4. grant 1 -> REJECTED_AUTHOR_MISMATCH
5. grant 0 -> PAID
6. same paper on grant 1 -> PAPER_ALREADY_PAID_BY_THIS_FUNDER
7. refund grant 1 early -> CLAIM_WINDOW_STILL_OPEN
8. open grant 2 (300 s), refund it after 15 minutes -> REFUNDED

## Live contract (demo_mode = false)
The same 2016 paper -> REJECTED_PUBLISHED_BEFORE_GRANT.
