import itertools

import pytest

from atpg import Circuit, Podem, fault_simulate, generate_tests, pack, simulate
from circuits import C17, adder, multiplier, random_logic


def exhaustive(c):
    return [dict(zip(c.inputs, bits)) for bits in itertools.product((0, 1), repeat=len(c.inputs))]


def value(c, pattern, nets):
    v = simulate(c, pack(c, [pattern]), 1)
    return [v[n] for n in nets]


def test_adder_and_multiplier_compute_correctly():
    add, mul = Circuit(adder(4)), Circuit(multiplier(4))
    for a in range(16):
        for b in range(16):
            p = {f"a{i}": a >> i & 1 for i in range(4)} | {f"b{i}": b >> i & 1 for i in range(4)}
            bits = value(add, p | {"c0": 1}, [f"s{i}" for i in range(4)] + ["c4"])
            assert sum(x << i for i, x in enumerate(bits)) == a + b + 1
            product = value(mul, p, mul.outputs)
            assert sum(x << i for i, x in enumerate(product)) == a * b


SMALL = [C17, adder(4), multiplier(3)] + [random_logic(8, 40, s) for s in range(25)]


@pytest.mark.parametrize("text", SMALL)
def test_podem_agrees_with_exhaustive_simulation(text):
    """For every fault: PODEM finds a test exactly when one of all possible patterns detects it."""
    c = Circuit(text)
    testable = set(fault_simulate(c, exhaustive(c), c.faults()))
    engine = Podem(c, backtrack_limit=100_000)
    for fault in c.faults():
        status, partial = engine.generate(fault)
        assert status == ("detected" if fault in testable else "redundant"), fault
        if partial is not None:
            for fill in (0, 1):                      # unassigned inputs really are don't-cares
                pattern = {n: partial.get(n, fill) for n in c.inputs}
                assert fault in fault_simulate(c, [pattern], [fault])


def test_parallel_fault_simulation_equals_serial():
    c = Circuit(random_logic(6, 30, 3))
    patterns = exhaustive(c)
    together = fault_simulate(c, patterns, c.faults())
    for fault in c.faults():
        first = next((i for i, p in enumerate(patterns) if fault_simulate(c, [p], [fault])), None)
        assert together.get(fault) == first


def test_full_flow_covers_every_testable_fault():
    result = generate_tests(Circuit(multiplier(6)))
    assert not result["aborted"]
    assert result["detected"] + len(result["redundant"]) == result["faults"]
    assert len(result["patterns"]) <= result["before_compaction"]


def test_bad_netlist_is_rejected():
    with pytest.raises(ValueError):
        Circuit("INPUT(a)\nOUTPUT(y)\ny = AND(a, ghost)")
