"""Offline tests: a tiny fake of the GenLayer runtime, then the real contract code.
Run:  python tests/test_open_paper.py
"""
import datetime
import json
import os
import sys
import types
import unittest

WEB = {}          # url -> (status, body)
SENT = []         # (address, amount)
CLOCK = [1_800_000_000]


class _Response:
    def __init__(self, status, body):
        self.status_code = status
        self.body = body.encode()


def _web_get(url):
    if url not in WEB:
        raise RuntimeError("network down")
    return _Response(*WEB[url])


class _Address:
    def __init__(self, value):
        self.as_hex = value


class _Raw(dict):
    def __getitem__(self, key):
        return datetime.datetime.fromtimestamp(CLOCK[0], datetime.timezone.utc).isoformat()


class _Message:
    value = 0
    sender_address = _Address("0x" + "0" * 40)


def _contract_interface(cls):
    class Proxy:
        def __init__(self, address):
            self.address = address.as_hex

        def emit_transfer(self, value):
            SENT.append((self.address, int(value)))

    return Proxy


class _Public:
    class write:
        def __new__(cls, fn):
            return fn

        payable = staticmethod(lambda fn: fn)

    view = staticmethod(lambda fn: fn)


class _Map(dict):
    pass


gl = types.SimpleNamespace(
    Contract=object,
    public=_Public,
    message=_Message,
    message_raw=_Raw(),
    nondet=types.SimpleNamespace(web=types.SimpleNamespace(get=_web_get)),
    eq_principle=types.SimpleNamespace(strict_eq=lambda fn: fn()),
    evm=types.SimpleNamespace(contract_interface=_contract_interface),
)
fake = types.ModuleType("genlayer")
fake.gl, fake.u256, fake.TreeMap, fake.Address = gl, int, _Map, _Address
fake.__all__ = ["gl", "u256", "TreeMap", "Address"]
sys.modules["genlayer"] = fake

path = os.path.join(os.path.dirname(__file__), "..", "contract", "open_paper.py")
M = {}
exec(compile(open(path, encoding="utf-8").read(), path, "exec"), M)

FUNDER = "0x" + "a" * 40
RESEARCHER = "0x" + "b" * 40
STRANGER = "0x" + "c" * 40
ORCID = "0000-0002-8689-4935"
OTHER_ORCID = "0000-0002-1825-0097"
DOI = "10.3390/publications4040030"
CC_BY = "https://creativecommons.org/licenses/by/4.0/"
DAY = 86400


def act(sender, value=0):
    _Message.sender_address = _Address(sender)
    _Message.value = value


def record(created=None, doi=DOI, licence=CC_BY, version="vor", delay=0, **extra):
    work = {
        "DOI": doi,
        "type": "journal-article",
        "created": {"timestamp": (CLOCK[0] if created is None else created) * 1000},
        "author": [{"ORCID": "https://orcid.org/" + ORCID}],
        "license": [{"URL": licence, "content-version": version, "delay-in-days": delay}],
    }
    work.update(extra)
    return work


def publish(work, status=200, doi=DOI):
    WEB[M["API"] + doi] = (status, json.dumps({"status": "ok", "message": work}))


def make(demo=False, orcid=ORCID, period=60 * DAY, award="-"):
    c = M["OpenPaper"].__new__(M["OpenPaper"])
    c.grants, c.paid_papers = _Map(), _Map()
    c.__init__(demo)
    act(FUNDER, 100)
    c.open_grant(RESEARCHER, orcid, period, award)
    act(RESEARCHER)
    return c


def grant(c, i=0):
    return json.loads(c.get_grant(i))


class Tests(unittest.TestCase):
    def setUp(self):
        WEB.clear()
        SENT.clear()
        CLOCK[0] = 1_800_000_000

    def run_check(self, work, **kw):
        c = make(**kw)
        CLOCK[0] += 600 if kw.get("demo") else DAY
        publish(work())
        c.submit_paper(0, DOI)
        return c, c.check(0)

    def test_pays_researcher_once(self):
        c, out = self.run_check(record)
        self.assertEqual(out, "PAID")
        self.assertEqual(SENT, [(RESEARCHER, 100)])
        with self.assertRaisesRegex(Exception, "GRANT_CLOSED"):
            c.check(0)
        self.assertEqual(len(SENT), 1)

    def test_rejections_move_no_money(self):
        cases = {
            "NOT_OPEN_ACCESS": lambda: record(licence="https://creativecommons.org/licenses/by-nc/4.0/"),
            "NOT_A_PAPER": lambda: record(type="posted-content"),
            "PUBLISHED_BEFORE_GRANT": lambda: record(created=1_700_000_000),
            "PUBLISHED_TOO_LATE": lambda: record(created=1_900_000_000),
            "AUTHOR_MISMATCH": lambda: record(author=[{"ORCID": "https://orcid.org/" + OTHER_ORCID}]),
            "RETRACTED": lambda: record(**{"updated-by": [{"type": "retraction"}]}),
        }
        for name, work in cases.items():
            self.setUp()
            c, out = self.run_check(work)
            self.assertEqual(out, "REJECTED_" + name)
            self.assertEqual((SENT, grant(c)["state"], grant(c)["doi"]), ([], "OPEN", ""))

    def test_embargo_and_manuscript_licences_rejected(self):
        for work in (lambda: record(delay=180), lambda: record(version="am"), lambda: record(version="tdm")):
            self.setUp()
            self.assertEqual(self.run_check(work)[1], "REJECTED_NOT_OPEN_ACCESS")

    def test_award_number(self):
        self.assertEqual(self.run_check(record, award="AB-12")[1], "REJECTED_AWARD_NOT_ACKNOWLEDGED")
        self.setUp()
        good = lambda: record(funder=[{"award": ["ab-12"]}])
        self.assertEqual(self.run_check(good, award="AB-12")[1], "PAID")

    def test_unknown_doi_is_not_found(self):
        c = make()
        WEB[M["API"] + DOI] = (404, "Resource not found.")
        c.submit_paper(0, DOI)
        self.assertEqual(c.check(0), "REJECTED_NOT_FOUND")

    def test_outage_inside_window_never_costs_anything(self):
        c = make()
        c.submit_paper(0, DOI)
        for status in (None, 500, 429, 301):
            if status:
                WEB[M["API"] + DOI] = (status, "")
            for _ in range(5):
                self.assertEqual(c.check(0), "RETRY_UNREADABLE")
        self.assertEqual((SENT, grant(c)["strikes"], grant(c)["doi"]), ([], 0, DOI))
        publish(record())
        self.assertEqual(c.check(0), "PAID")

    def test_wrong_record_returned_is_unreadable(self):
        c = make()
        c.submit_paper(0, DOI)
        publish(record(doi="10.1234/other"))
        self.assertEqual(c.check(0), "RETRY_UNREADABLE")

    def test_refund_rules(self):
        c = make()
        act(FUNDER)
        with self.assertRaisesRegex(Exception, "CLAIM_WINDOW_STILL_OPEN"):
            c.refund(0)
        act(RESEARCHER)
        c.submit_paper(0, DOI)
        CLOCK[0] = grant(c)["claim_until"] + 1
        act(FUNDER)
        with self.assertRaisesRegex(Exception, "PAPER_PENDING"):
            c.refund(0)
        publish(record(created=grant(c)["deadline"] - DAY))
        self.assertEqual(c.check(0), "PAID")          # on time, checked late: still paid
        self.assertEqual(SENT, [(RESEARCHER, 100)])

    def test_refund_when_nothing_submitted(self):
        c = make()
        CLOCK[0] = grant(c)["claim_until"] + 1
        act(STRANGER)
        with self.assertRaisesRegex(Exception, "ONLY_FUNDER"):
            c.refund(0)
        act(FUNDER)
        self.assertEqual(c.refund(0), "REFUNDED")
        self.assertEqual(SENT, [(FUNDER, 100)])
        act(RESEARCHER)
        with self.assertRaisesRegex(Exception, "GRANT_CLOSED"):
            c.submit_paper(0, DOI)

    def test_dead_registry_needs_three_spaced_failures(self):
        c = make()
        c.submit_paper(0, DOI)
        CLOCK[0] = grant(c)["claim_until"] + 1
        self.assertEqual(c.check(0), "RETRY_UNREADABLE")
        for _ in range(5):
            self.assertEqual(c.check(0), "RETRY_UNREADABLE")   # same week: one strike
        CLOCK[0] += 7 * DAY
        self.assertEqual(c.check(0), "RETRY_UNREADABLE")
        self.assertEqual(SENT, [])
        CLOCK[0] += 7 * DAY
        self.assertEqual(c.check(0), "REFUNDED_REGISTRY_UNREADABLE")
        self.assertEqual(SENT, [(FUNDER, 100)])

    def test_access_and_input_checks(self):
        c = make()
        act(STRANGER)
        with self.assertRaisesRegex(Exception, "ONLY_RESEARCHER"):
            c.submit_paper(0, DOI)
        act(RESEARCHER)
        for bad in ("hello", "10.1/x", "10.3390/../x", "10.3390/a?b=1", "10.3390/a#b", "10.3390/a%2e"):
            with self.assertRaisesRegex(Exception, "BAD_DOI"):
                c.submit_paper(0, bad)
        for args, error in (
            ((RESEARCHER, "0000-0002-8689-4936", 60 * DAY, "-"), "BAD_ORCID"),
            ((FUNDER, ORCID, 60 * DAY, "-"), "FUNDER_CANNOT"),
            (("0x12", ORCID, 60 * DAY, "-"), "BAD_WALLET"),
            ((RESEARCHER, ORCID, 60, "-"), "BAD_PERIOD"),
        ):
            act(FUNDER, 1)
            with self.assertRaisesRegex(Exception, error):
                c.open_grant(*args)
        act(FUNDER, 0)
        with self.assertRaisesRegex(Exception, "SEND_GEN"):
            c.open_grant(RESEARCHER, ORCID, 60 * DAY, "-")

    def test_one_paper_paid_once_per_funder(self):
        c = make()
        act(FUNDER, 50)
        c.open_grant(RESEARCHER, ORCID, 60 * DAY, "-")
        act(RESEARCHER)
        c.submit_paper(0, DOI)
        c.submit_paper(1, DOI.upper())
        publish(record())
        self.assertEqual(c.check(0), "PAID")
        self.assertEqual(c.check(1), "PAPER_ALREADY_PAID_BY_THIS_FUNDER")
        self.assertEqual(SENT, [(RESEARCHER, 100)])

    def test_grants_are_separate(self):
        c = make()
        act(STRANGER, 999)
        c.open_grant(RESEARCHER, ORCID, 60 * DAY, "-")
        act(RESEARCHER)
        c.submit_paper(0, DOI)
        publish(record())
        c.check(0)
        self.assertEqual(SENT, [(RESEARCHER, 100)])
        self.assertEqual(grant(c, 1)["state"], "OPEN")

    def test_demo_skips_only_the_before_grant_rule(self):
        self.assertEqual(self.run_check(lambda: record(created=1_474_884_164), demo=True, period=1200)[1], "PAID")


if __name__ == "__main__":
    unittest.main(verbosity=2)
