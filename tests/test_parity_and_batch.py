import random
from datetime import date
from decimal import Decimal

import numpy as np
import pytest

from parline import api
from parline.engine import Batch, clean_price, compile_bond, make_batches, yield_from_clean
from parline.exact import clean_exact, yield_exact
from parline.synth import random_bonds

SETTLE = date(2026, 12, 7)


@pytest.fixture(scope="module")
def universe():
    return [compile_bond(b, SETTLE) for b in random_bonds(300, SETTLE, seed=3)]


def test_float_engine_matches_decimal_reference(universe):
    rng = random.Random(1)
    for c in universe:
        y = rng.uniform(-0.01, 0.2)
        assert clean_price(c, y) == pytest.approx(float(clean_exact(c, Decimal(repr(y)))), abs=1e-9)


def test_yield_solver_matches_decimal_reference(universe):
    rng = random.Random(2)
    for c in universe[:60]:
        p = clean_price(c, rng.uniform(0.0, 0.18))
        assert abs(Decimal(repr(yield_from_clean(c, p))) - yield_exact(c, Decimal(repr(p)))) < Decimal("1e-10")


def test_batch_pricing_equals_scalar(universe):
    rng = np.random.default_rng(0)
    ys = rng.uniform(0.0, 0.15, len(universe))
    got = Batch(universe).clean(ys)
    want = np.array([clean_price(c, y) for c, y in zip(universe, ys)])
    assert np.max(np.abs(got - want)) < 1e-9


def test_batch_solver_round_trip_and_convergence(universe):
    rng = np.random.default_rng(1)
    ys = rng.uniform(-0.005, 0.25, len(universe))
    b = Batch(universe)
    solved, ok = b.solve_yield(b.clean(ys))
    assert ok.all()
    assert np.max(np.abs(solved - ys)) < 1e-9


def test_make_batches_preserves_original_indices(universe):
    parts = make_batches(universe, chunk=70)
    seen = np.concatenate([idx for _, idx in parts])
    assert sorted(seen.tolist()) == list(range(len(universe)))
    y = 0.07
    for batch, idx in parts:
        want = np.array([clean_price(universe[i], y) for i in idx])
        assert np.max(np.abs(batch.clean(np.full(batch.n, y)) - want)) < 1e-9


def test_pricing_is_deterministic(universe):
    a = [clean_price(c, 0.0712345) for c in universe]
    b = [clean_price(c, 0.0712345) for c in universe]
    assert a == b


def test_self_audit_passes():
    res = api.verify({"n": 60, "seed": 5})
    assert res["all_pass"], res
