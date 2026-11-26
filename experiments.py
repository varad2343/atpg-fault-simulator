"""Reproduces the reported numbers and figures; writes results/results.json and results/coverage.png."""
import json
import time
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from atpg import Circuit, fault_simulate, generate_tests
from circuits import C17, adder, multiplier, random_logic
import random

BENCH = {"c17": C17, "adder16": adder(16), "mult8": multiplier(8), "mult12": multiplier(12),
         "rand200": random_logic(24, 200, 1), "rand500": random_logic(40, 500, 2)}

rows = []
for name, text in BENCH.items():
    c = Circuit(text)
    start = time.perf_counter()
    r = generate_tests(c)
    seconds = time.perf_counter() - start
    testable = r["faults"] - len(r["redundant"])
    rows.append({"circuit": name, "inputs": len(c.inputs), "gates": len(c.gates), "faults": r["faults"],
                 "random_coverage": 100 * r["random"] / r["faults"], "coverage": 100 * r["detected"] / r["faults"],
                 "efficiency": 100 * (r["detected"] + len(r["redundant"])) / r["faults"],
                 "redundant": len(r["redundant"]), "aborted": len(r["aborted"]),
                 "patterns_before": r["before_compaction"], "patterns": len(r["patterns"]), "seconds": round(seconds, 2)})
    print(rows[-1])

# random patterns alone versus the deterministic set, on the largest random circuit
c = Circuit(BENCH["rand500"])
rng = random.Random(0)
patterns = [{n: rng.randrange(2) for n in c.inputs} for _ in range(1024)]
first = fault_simulate(c, patterns, c.faults())
xs = list(range(1, len(patterns) + 1))
ys = [100 * sum(i < k for i in first.values()) / len(c.faults()) for k in xs]
final = rows[-1]
out = Path("results")
out.mkdir(exist_ok=True)
plt.figure(figsize=(6, 3.6))
plt.semilogx(xs, ys, label="random patterns")
plt.scatter([final["patterns"]], [final["coverage"]], color="red", zorder=3, label="random + PODEM, compacted")
plt.xlabel("Number of test patterns")
plt.ylabel("Stuck-at fault coverage (%)")
plt.grid(True, which="both", alpha=0.3)
plt.legend()
plt.tight_layout()
plt.savefig(out / "coverage.png", dpi=160)
(out / "results.json").write_text(json.dumps({"rows": rows, "random_1024": ys[-1]}, indent=1))
print("random-only coverage after 1024 patterns:", ys[-1])
