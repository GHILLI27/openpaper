# v0.2.16
# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
from genlayer import *

import datetime
import json
import re
from urllib.parse import quote

# OpenPaper: a research grant that pays only for an open-access paper.
# A funder locks GEN for one researcher (wallet + ORCID iD). The GEN is paid
# only if a paper by that ORCID, registered in time, carries an open licence
# (CC BY or CC0) in the Crossref registry. No LLM and no user supplied URL.

API = "https://api.crossref.org/works/"
OPEN_LICENCE = re.compile(
    r"^https?://(www\.)?creativecommons\.org/"
    r"(licenses/by/(3\.0|4\.0)|publicdomain/zero/1\.0)"
    r"(/legalcode|/deed(\.[a-z_]+)?)?/?$"
)
DOI_RE = re.compile(r"^10\.[0-9]{4,9}/[a-z0-9._;()/:\-]{1,180}$")
ORCID_RE = re.compile(r"^[0-9]{4}-[0-9]{4}-[0-9]{4}-[0-9]{3}[0-9X]$")
WALLET_RE = re.compile(r"^0x[0-9a-fA-F]{40}$")
AWARD_RE = re.compile(r"^[A-Za-z0-9._/\-]{1,64}$")
PAPER_TYPES = ("journal-article", "proceedings-article")
STRIKES_NEEDED = 3


@gl.evm.contract_interface
class _Wallet:
    class View:
        pass

    class Write:
        pass


def _send(to_address: str, amount: int) -> None:
    target = Address(to_address)
    try:
        _Wallet(target).emit_transfer(value=u256(amount))
        return
    except AttributeError:
        pass
    try:
        gl.get_contract_at(target).emit_transfer(value=u256(amount))
    except AttributeError:
        gl.ContractAt(target).emit_transfer(value=u256(amount))


def _now() -> int:
    text = gl.message_raw["datetime"].replace("Z", "+00:00")
    moment = datetime.datetime.fromisoformat(text)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=datetime.timezone.utc)
    return int(moment.timestamp())


def _sender() -> str:
    return gl.message.sender_address.as_hex.lower()


def _orcid_ok(orcid: str) -> bool:
    # ORCID check digit (ISO 7064 mod 11-2): catches mistyped iDs.
    if not ORCID_RE.match(orcid):
        return False
    digits = orcid.replace("-", "")
    total = 0
    for ch in digits[:-1]:
        total = (total + int(ch)) * 2
    check = (12 - total % 11) % 11
    return digits[-1] == ("X" if check == 10 else str(check))


def _judge(work: dict, orcid: str, award: str, not_before: int, not_after: int) -> str:
    # Pure rules over one Crossref record.
    if str(work.get("type", "")) not in PAPER_TYPES:
        return "NOT_A_PAPER"
    for update in (work.get("updated-by") or []):
        kind = str(update.get("type", "")).lower()
        if "retract" in kind or "withdraw" in kind or "removal" in kind:
            return "RETRACTED"

    # "created" is stamped by Crossref itself when the DOI is first registered.
    registered = int(work["created"]["timestamp"]) // 1000
    if registered < not_before:
        return "PUBLISHED_BEFORE_GRANT"
    if registered > not_after:
        return "PUBLISHED_TOO_LATE"

    listed = False
    for author in (work.get("author") or []):
        value = str(author.get("ORCID", "")).rstrip("/").split("/")[-1].upper()
        if value == orcid:
            listed = True
    if not listed:
        return "AUTHOR_MISMATCH"

    if award:
        found = False
        for funder in (work.get("funder") or []):
            for number in (funder.get("award") or []):
                if str(number).strip().lower() == award.lower():
                    found = True
        if not found:
            return "AWARD_NOT_ACKNOWLEDGED"

    for licence in (work.get("license") or []):
        url = str(licence.get("URL", "")).strip().lower()
        version = str(licence.get("content-version", ""))
        delay = licence.get("delay-in-days", None)
        # Only the published version, open from day one (no embargo).
        if OPEN_LICENCE.match(url) and version in ("vor", "unspecified") and delay == 0:
            return "OK"
    return "NOT_OPEN_ACCESS"


def _check_paper(doi: str, orcid: str, award: str, not_before: int, not_after: int) -> str:
    # Every validator fetches the record and must reach the same short verdict.
    def run() -> str:
        try:
            res = gl.nondet.web.get(API + quote(doi, safe="/"))
            code = getattr(res, "status_code", None)
            if code is None:
                code = getattr(res, "status", 0)
            if code == 404:
                return "NOT_FOUND"
            if code != 200:
                return "UNREADABLE"
            data = json.loads(res.body.decode("utf-8"))
            work = data["message"]
            if data.get("status") != "ok" or str(work["DOI"]).lower() != doi:
                return "UNREADABLE"
            return _judge(work, orcid, award, not_before, not_after)
        except Exception:
            return "UNREADABLE"

    return gl.eq_principle.strict_eq(run)


class OpenPaper(gl.Contract):
    demo_mode: bool
    next_id: u256
    grants: TreeMap[str, str]
    paid_papers: TreeMap[str, str]

    def __init__(self, demo_mode: bool):
        self.demo_mode = demo_mode
        self.next_id = u256(0)

    # ---------- settings ----------

    def _limits(self) -> dict:
        if self.demo_mode:
            return {"min_period": 300, "max_period": 86400, "grace": 600, "strike_gap": 60}
        day = 86400
        return {
            "min_period": 30 * day,
            "max_period": 730 * day,
            "grace": 30 * day,
            "strike_gap": 7 * day,
        }

    def _load(self, grant_id: int) -> dict:
        key = str(grant_id)
        if key not in self.grants:
            raise Exception("GRANT_NOT_FOUND")
        return json.loads(self.grants[key])

    def _save(self, grant: dict) -> None:
        self.grants[str(grant["id"])] = json.dumps(grant, sort_keys=True)

    def _close(self, grant: dict, state: str, to_address: str) -> None:
        # State is written before the transfer, so it can never pay twice.
        amount = int(grant["amount"])
        grant["state"] = state
        self._save(grant)
        _send(to_address, amount)

    # ---------- writes ----------

    @gl.public.write.payable
    def open_grant(self, researcher: str, orcid: str, publish_within_seconds: int, award: str) -> int:
        amount = int(gl.message.value)
        if amount <= 0:
            raise Exception("SEND_GEN_IN_VALUE")
        if not WALLET_RE.match(researcher):
            raise Exception("BAD_WALLET")
        if researcher.lower() == _sender():
            raise Exception("FUNDER_CANNOT_BE_RESEARCHER")
        orcid = orcid.strip().upper()
        if not _orcid_ok(orcid):
            raise Exception("BAD_ORCID")
        limits = self._limits()
        if not limits["min_period"] <= publish_within_seconds <= limits["max_period"]:
            raise Exception("BAD_PERIOD")
        award = award.strip()
        if award == "-":
            award = ""
        if award and not AWARD_RE.match(award):
            raise Exception("BAD_AWARD_NUMBER")

        grant_id = int(self.next_id)
        now = _now()
        self.next_id = u256(grant_id + 1)
        self._save({
            "id": grant_id,
            "funder": _sender(),
            "researcher": researcher.lower(),
            "orcid": orcid,
            "award": award,
            "amount": str(amount),
            "opened_at": now,
            "deadline": now + publish_within_seconds,
            "claim_until": now + publish_within_seconds + limits["grace"],
            "state": "OPEN",
            "doi": "",
            "last_result": "",
            "strikes": 0,
            "last_strike_at": 0,
        })
        return grant_id

    @gl.public.write
    def submit_paper(self, grant_id: int, doi: str) -> str:
        grant = self._load(grant_id)
        if grant["state"] != "OPEN":
            raise Exception("GRANT_CLOSED")
        if _sender() != grant["researcher"]:
            raise Exception("ONLY_RESEARCHER")
        if _now() > grant["claim_until"]:
            raise Exception("CLAIM_WINDOW_OVER")
        doi = doi.strip().lower()
        if not DOI_RE.match(doi) or ".." in doi:
            raise Exception("BAD_DOI")
        if grant["funder"] + "|" + doi in self.paid_papers:
            raise Exception("PAPER_ALREADY_PAID_BY_THIS_FUNDER")
        grant["doi"] = doi
        grant["last_result"] = "SUBMITTED"
        self._save(grant)
        return "SUBMITTED"

    @gl.public.write
    def check(self, grant_id: int) -> str:
        # Anyone may call. The money can only go to the two fixed wallets.
        grant = self._load(grant_id)
        if grant["state"] != "OPEN":
            raise Exception("GRANT_CLOSED")
        doi = grant["doi"]
        if not doi:
            raise Exception("NO_PAPER_SUBMITTED")
        paid_key = grant["funder"] + "|" + doi
        if paid_key in self.paid_papers:
            grant["doi"] = ""
            grant["last_result"] = "PAPER_ALREADY_PAID_BY_THIS_FUNDER"
            self._save(grant)
            return grant["last_result"]

        not_before = 0 if self.demo_mode else int(grant["opened_at"])
        verdict = _check_paper(
            doi, grant["orcid"], grant["award"], not_before, int(grant["deadline"])
        )

        if verdict == "OK":
            self.paid_papers[paid_key] = str(grant_id)
            grant["last_result"] = "PAID"
            self._close(grant, "PAID", grant["researcher"])
            return "PAID"

        if verdict == "UNREADABLE":
            # A web failure never rejects a paper. Only after the claim window,
            # three spaced failures return the money, so it cannot stay locked.
            grant["last_result"] = "RETRY_UNREADABLE"
            now = _now()
            gap = self._limits()["strike_gap"]
            if now > grant["claim_until"] and now - grant["last_strike_at"] >= gap:
                grant["strikes"] += 1
                grant["last_strike_at"] = now
                if grant["strikes"] >= STRIKES_NEEDED:
                    grant["last_result"] = "REFUNDED_REGISTRY_UNREADABLE"
                    self._close(grant, "REFUNDED", grant["funder"])
                    return "REFUNDED_REGISTRY_UNREADABLE"
            self._save(grant)
            return "RETRY_UNREADABLE"

        grant["doi"] = ""
        grant["last_result"] = "REJECTED_" + verdict
        self._save(grant)
        return grant["last_result"]

    @gl.public.write
    def refund(self, grant_id: int) -> str:
        grant = self._load(grant_id)
        if grant["state"] != "OPEN":
            raise Exception("GRANT_CLOSED")
        if _sender() != grant["funder"]:
            raise Exception("ONLY_FUNDER")
        if _now() <= grant["claim_until"]:
            raise Exception("CLAIM_WINDOW_STILL_OPEN")
        if grant["doi"]:
            raise Exception("PAPER_PENDING_CALL_CHECK_FIRST")
        self._close(grant, "REFUNDED", grant["funder"])
        return "REFUNDED"

    # ---------- views ----------

    @gl.public.view
    def get_grant(self, grant_id: int) -> str:
        key = str(grant_id)
        if key not in self.grants:
            return "GRANT_NOT_FOUND"
        return self.grants[key]

    @gl.public.view
    def get_config(self) -> str:
        config = self._limits()
        config["demo_mode"] = self.demo_mode
        config["grant_count"] = int(self.next_id)
        return json.dumps(config, sort_keys=True)
