"""Stuck-at fault simulation and test generation (PODEM) for combinational gate-level circuits."""
import random
import re

X = 2                                              # unknown logic value
CONTROLLING = {"AND": 0, "NAND": 0, "OR": 1, "NOR": 1}
INVERTS = {"NAND", "NOR", "NOT", "XNOR"}


class Circuit:
    """Netlist in the ISCAS .bench format. Gates are stored in evaluation order."""

    def __init__(self, text):
        self.inputs, self.outputs, gates = [], [], {}
        for line in text.splitlines():
            line = line.split("#")[0].strip()
            if not line:
                continue
            if m := re.fullmatch(r"(INPUT|OUTPUT)\s*\((\w+)\)", line):
                (self.inputs if m[1] == "INPUT" else self.outputs).append(m[2])
            elif m := re.fullmatch(r"(\w+)\s*=\s*(\w+)\s*\((.*)\)", line):
                gates[m[1]] = (m[2].upper().replace("BUFF", "BUF"), [a.strip() for a in m[3].split(",")])
            else:
                raise ValueError(f"cannot parse: {line}")
        self.gates, done = {}, set(self.inputs)
        stack = [(n, False) for n in gates]
        while stack:                                # topological order without recursion
            net, ready = stack.pop()
            if net in done:
                continue
            if ready:
                self.gates[net] = gates[net]
                done.add(net)
                continue
            if net not in gates:
                raise ValueError(f"undriven net: {net}")
            stack.append((net, True))
            stack += [(a, False) for a in gates[net][1] if a not in done]
            if len(stack) > 50 * (len(gates) + 1) ** 1 + 10000:
                raise ValueError("combinational loop")
        self.fanout = {n: [] for n in list(self.inputs) + list(self.gates)}
        for net, (_, sources) in self.gates.items():
            for s in sources:
                self.fanout[s].append(net)

    def faults(self):
        """Every net stuck at 0 and at 1 (stem faults)."""
        return [(net, v) for net in self.fanout for v in (0, 1)]


def gate_words(kind, v, mask):
    """Evaluate a gate on integers holding one bit per test pattern."""
    if kind in ("AND", "NAND"):
        r = mask
        for a in v:
            r &= a
    elif kind in ("OR", "NOR"):
        r = 0
        for a in v:
            r |= a
    elif kind in ("XOR", "XNOR"):
        r = 0
        for a in v:
            r ^= a
    else:
        r = v[0]
    return r ^ mask if kind in INVERTS else r


def simulate(c, words, mask, fault=None):
    """Bit-parallel logic simulation, optionally with one stuck-at fault."""
    val = {}
    for net in c.inputs:
        val[net] = words[net]
    if fault and fault[0] in val:
        val[fault[0]] = mask if fault[1] else 0
    for net, (kind, src) in c.gates.items():
        val[net] = gate_words(kind, [val[s] for s in src], mask)
        if fault and net == fault[0]:
            val[net] = mask if fault[1] else 0
    return val


def pack(c, patterns):
    return {n: sum(p[n] << i for i, p in enumerate(patterns)) for n in c.inputs}


def fault_simulate(c, patterns, faults):
    """Return {fault: index of the first detecting pattern} using parallel-pattern simulation."""
    if not patterns:
        return {}
    mask = (1 << len(patterns)) - 1
    words = pack(c, patterns)
    good = simulate(c, words, mask)
    found = {}
    for f in faults:
        if good[f[0]] == (mask if f[1] else 0):
            continue                                # never activated
        bad = simulate(c, words, mask, f)
        diff = 0
        for o in c.outputs:
            diff |= good[o] ^ bad[o]
        if diff:
            found[f] = (diff & -diff).bit_length() - 1
    return found


def gate3(kind, v):
    """Three-valued gate evaluation."""
    if kind in CONTROLLING:
        c = CONTROLLING[kind]
        r = c if c in v else (X if X in v else 1 - c)
    elif kind in ("XOR", "XNOR"):
        r = X if X in v else sum(v) & 1
    else:
        r = v[0]
    return r if r == X or kind not in INVERTS else 1 - r


class Podem:
    """Path-Oriented Decision Making: decisions are made only on primary inputs."""

    def __init__(self, circuit, backtrack_limit=2000):
        self.c, self.limit = circuit, backtrack_limit

    def imply(self, assign, fault):
        good, bad = {}, {}
        for n in self.c.inputs:
            good[n] = bad[n] = assign.get(n, X)
        if fault[0] in bad:
            bad[fault[0]] = fault[1]
        for net, (kind, src) in self.c.gates.items():
            good[net] = gate3(kind, [good[s] for s in src])
            bad[net] = fault[1] if net == fault[0] else gate3(kind, [bad[s] for s in src])
        return good, bad

    def x_path(self, net, good, bad):
        """Can a difference at `net` still reach an output through undetermined nets?"""
        stack, seen = [net], set()
        while stack:
            n = stack.pop()
            if n in self.c.outputs:
                return True
            for g in self.c.fanout[n]:
                if g not in seen and (good[g] == X or bad[g] == X):
                    seen.add(g)
                    stack.append(g)
        return False

    def objective(self, fault, good, bad):
        net, stuck = fault
        if good[net] == X:
            return net, 1 - stuck                   # activate the fault
        if good[net] == stuck:
            return None
        for g, (kind, src) in self.c.gates.items():  # D-frontier
            if (good[g] == X or bad[g] == X) and any(
                    good[s] != X and bad[s] != X and good[s] != bad[s] for s in src):
                if not self.x_path(g, good, bad):
                    continue
                for s in src:
                    if good[s] == X:
                        return s, 1 - CONTROLLING.get(kind, 1)
        return None

    def backtrace(self, net, value, good):
        """Follow unknown nets back to a primary input."""
        while net in self.c.gates:
            kind, src = self.c.gates[net]
            if kind in INVERTS:
                value = 1 - value
            unknown = [s for s in src if good[s] == X]
            if kind in ("XOR", "XNOR"):
                value ^= sum(good[s] for s in src if good[s] != X) & 1
            net = unknown[0]
        return net, value

    def generate(self, fault):
        """Return ("detected", pattern), ("redundant", None) or ("aborted", None)."""
        assign, decisions, backtracks = {}, [], 0
        while True:
            good, bad = self.imply(assign, fault)
            if any(good[o] != X and bad[o] != X and good[o] != bad[o] for o in self.c.outputs):
                return "detected", dict(assign)
            goal = self.objective(fault, good, bad)
            if goal is None or good[goal[0]] != X:
                # dead end: flip the most recent decision that has an untried value
                while decisions and decisions[-1][1]:
                    del assign[decisions.pop()[0]]
                if not decisions:
                    return "redundant", None
                backtracks += 1
                if backtracks > self.limit:
                    return "aborted", None
                pin = decisions[-1][0]
                decisions[-1][1] = True
                assign[pin] = 1 - assign[pin]
                continue
            pin, value = self.backtrace(goal[0], goal[1], good)
            assign[pin] = value
            decisions.append([pin, False])


def generate_tests(c, random_patterns=64, seed=0, backtrack_limit=2000):
    """Random patterns first, PODEM for the rest, then reverse-order compaction."""
    rng = random.Random(seed)
    faults = c.faults()
    patterns = [{n: rng.randrange(2) for n in c.inputs} for _ in range(random_patterns)]
    hit = fault_simulate(c, patterns, faults)
    random_detected = len(hit)
    patterns = [patterns[i] for i in sorted(set(hit.values()))]
    remaining = [f for f in faults if f not in hit]
    redundant, aborted = [], []
    engine = Podem(c, backtrack_limit)
    while remaining:
        f = remaining.pop(0)
        status, partial = engine.generate(f)
        if status == "detected":
            p = {n: partial.get(n, rng.randrange(2)) for n in c.inputs}
            dropped = fault_simulate(c, [p], remaining)
            patterns.append(p)
            remaining = [g for g in remaining if g not in dropped]
        elif status == "redundant":
            redundant.append(f)
        else:
            aborted.append(f)
    before = len(patterns)
    reversed_order = patterns[::-1]
    keep = sorted(set(fault_simulate(c, reversed_order, faults).values()))
    patterns = [reversed_order[i] for i in keep]
    detected = len(fault_simulate(c, patterns, faults))
    return {"patterns": patterns, "faults": len(faults), "detected": detected, "random": random_detected,
            "redundant": redundant, "aborted": aborted, "before_compaction": before}
