# GenLayer Studio results (24 Dec 2026)

- Demo contract (demo_mode true): `0x0C3FE8B8A74143aC64F57ECc1c8C4a4E43B4c4B0`
- Live contract (demo_mode false): `0x37a29791a3667DCD2c503CaEC2eF7024367D82b4`
- Funder (A): `0xaed00d6312a143c0871d9c1fbef1550c8ff14813`
- Researcher (B): `0x2db8d357e9576cc4ddb20e9136963f1d18d30102`
- Paper: `10.3390/publications4040030` (CC BY 4.0, ORCID 0000-0002-8689-4935)

| # | Contract | Test | Result | Screenshot |
|---|---|---|---|---|
| 1 | demo | Open grant 0, 1 GEN locked | state OPEN | A_grant_open |
| 2 | demo | DOI that does not exist | REJECTED_NOT_FOUND, grant stays OPEN | |
| 3 | demo | Grant 1 with another ORCID iD | REJECTED_AUTHOR_MISMATCH, grant stays OPEN | B_wrong_author |
| 4 | demo | Grant 0 with the open access paper | PAID | C_paid |
| 5 | demo | Same paper on grant 1 | error PAPER_ALREADY_PAID_BY_THIS_FUNDER | D_duplicate_blocked |
| 6 | demo | Funder refunds grant 1 early | error CLAIM_WINDOW_STILL_OPEN | E_early_refund_blocked |
| 7 | demo | Grant 2 refunded after its window | REFUNDED | F_refunded |
| 8 | live | 2016 paper on a grant opened today | REJECTED_PUBLISHED_BEFORE_GRANT | G_live_old_paper_rejected |

Demo mode accepts papers registered before the grant, so that an existing paper can be
used in test 4. Test 8 shows the live contract rejects the same paper.
Screenshots are in `evidence/`.
