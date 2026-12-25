# Failure cases and how they are handled

| Risk | Handling |
|---|---|
| One failed web call costs someone money | Any non-200, bad JSON or wrong record is UNREADABLE and changes no money |
| Funds locked forever if Crossref dies | Only after the claim window: 3 failed checks, spaced (7 days, 60 s in demo), refund the funder |
| Funder refunds under a pending paper | `refund` is blocked while a paper is waiting |
| Front running a claim | The payee wallet is fixed when the grant opens |
| Old paper reused | Registration time must be after the grant opened (real mode) |
| Same paper claimed twice from one funder | Paid DOIs are recorded per funder |
| One user blocks a DOI for others | The record is per funder, so it cannot |
| Shared pool drain | Each grant holds only its own amount |
| Double payment | State is saved before the transfer |
| Fake URL or look-alike page | The URL is built by the contract; only the DOI is input, and it is validated |

## Honest limits
- ORCID, licence and award data are what the publisher deposited. The contract trusts
  Crossref for them and does not judge journal quality.
- The licence must be in Crossref when checked. Some publishers deposit it late.
- A rejection made after the claim window is final.
- A DOI registered before the grant (early online registration) does not qualify.
- Crossref DOIs only (not DataCite).
