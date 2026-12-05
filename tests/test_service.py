import json
import threading
import urllib.error
import urllib.request

import pytest

from parline import api
from parline.server import make_server

GOV = {"id": "G", "issue_date": "2024-04-08", "maturity": "2034-04-08", "coupon": 7.1, "frequency": 2, "day_count": "30/360"}
REQ = {"bond": GOV, "settle": "2026-12-07", "mode": "yield", "value": 6.85}


@pytest.fixture(scope="module")
def url():
    srv = make_server("127.0.0.1", 0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


def post(url, path, body, raw=False):
    data = body if raw else json.dumps(body).encode()
    req = urllib.request.Request(url + path, data=data, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_analyze_is_deterministic_and_hashed():
    a, b = api.analyze(REQ), api.analyze(REQ)
    assert a == b and len(a["audit_hash"]) == 16


def test_price_mode_inverts_yield_mode():
    a = api.analyze(REQ)
    b = api.analyze({**REQ, "mode": "price", "value": a["clean"]})
    assert b["yield_pct"] == pytest.approx(6.85, abs=1e-9)
    assert a["float_vs_decimal_yield_gap"] < 1e-12


def test_ladder_shows_convexity_gain_over_duration():
    rows = {r["shift_bp"]: r for r in api.analyze(REQ)["ladder"]}
    assert rows[-300]["residual"] < 0.5 and abs(rows[300]["residual"]) < 0.5
    assert abs(rows[300]["pnl"] - rows[300]["pnl_duration_convexity"]) < abs(rows[300]["pnl"] - rows[300]["pnl_duration"])


def test_http_round_trip(url):
    code, body = post(url, "/api/analyze", REQ)
    assert code == 200 and body["clean"] == pytest.approx(api.analyze(REQ)["clean"])
    with urllib.request.urlopen(url + "/") as r:
        assert b"Parline" in r.read()
    with urllib.request.urlopen(url + "/api/sample") as r:
        assert len(json.loads(r.read())["bonds"]) >= 8


@pytest.mark.parametrize(
    "body",
    [
        {**REQ, "settle": "not-a-date"},
        {**REQ, "settle": "2035-01-01"},
        {**REQ, "mode": "magic"},
        {**REQ, "value": "abc"},
        {**REQ, "mode": "price", "value": -4},
        {"settle": "2026-12-07", "mode": "yield", "value": 5},
        {**REQ, "bond": {**GOV, "frequency": 5}},
        {**REQ, "bond": {k: v for k, v in GOV.items() if k != "maturity"}},
        {**REQ, "value": -250},
    ],
)
def test_bad_input_is_rejected_with_400(url, body):
    code, res = post(url, "/api/analyze", body)
    assert code == 400 and "error" in res


def test_malformed_json_and_unknown_route(url):
    assert post(url, "/api/analyze", b"{nope", raw=True)[0] == 400
    assert post(url, "/api/analyze", b"[1,2]", raw=True)[0] == 400
    assert post(url, "/api/missing", {})[0] == 404


def test_order_book_endpoint(url):
    s = api.sample()
    ob = s["order_book"]
    bond = dict(s["bonds"][0]["bond"], issue_date=s["settle"])
    code, res = post(url, "/api/book", {"bond": bond, "settle": s["settle"], "issue_size": ob["issue_size"], "orders": ob["orders"]})
    assert code == 200 and res["cleared"] and res["coverage"] >= 1
    assert post(url, "/api/book", {"bond": bond, "settle": s["settle"], "issue_size": 1, "orders": []})[0] == 400


def test_every_sample_bond_prices_without_error():
    s = api.sample()
    for item in s["bonds"]:
        res = api.analyze({"bond": item["bond"], "settle": s["settle"], "mode": item["mode"], "value": item["value"]})
        assert res["float_vs_decimal_yield_gap"] < 1e-11
        assert sum(r["pv"] for r in res["cashflows"]) == pytest.approx(res["dirty"], abs=1e-9)
