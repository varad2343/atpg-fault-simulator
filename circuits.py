"""Benchmark circuits in .bench format: ISCAS-85 c17 and generated arithmetic and random logic."""
import random

C17 = """
INPUT(1)
INPUT(2)
INPUT(3)
INPUT(6)
INPUT(7)
OUTPUT(22)
OUTPUT(23)
10 = NAND(1, 3)
11 = NAND(3, 6)
16 = NAND(2, 11)
19 = NAND(11, 7)
22 = NAND(10, 16)
23 = NAND(16, 19)
"""


def adder(bits):
    lines = [f"INPUT(a{i})\nINPUT(b{i})" for i in range(bits)] + ["INPUT(c0)"]
    for i in range(bits):
        lines += [f"p{i} = XOR(a{i}, b{i})", f"s{i} = XOR(p{i}, c{i})", f"g{i} = AND(a{i}, b{i})",
                  f"t{i} = AND(p{i}, c{i})", f"c{i + 1} = OR(g{i}, t{i})", f"OUTPUT(s{i})"]
    return "\n".join(lines + [f"OUTPUT(c{bits})"])


def multiplier(bits):
    """Array multiplier built from partial products and ripple-carry rows."""
    lines = [f"INPUT(a{i})\nINPUT(b{i})" for i in range(bits)]
    columns = [[] for _ in range(2 * bits)]
    for i in range(bits):
        for j in range(bits):
            lines.append(f"pp{i}_{j} = AND(a{i}, b{j})")
            columns[i + j].append(f"pp{i}_{j}")
    n = 0
    for w in range(2 * bits):
        while len(columns[w]) > 1:
            if len(columns[w]) >= 3:
                x, y, z = columns[w][:3]
                columns[w] = columns[w][3:]
                lines += [f"h{n} = XOR({x}, {y})", f"s{n} = XOR(h{n}, {z})", f"g{n} = AND({x}, {y})",
                          f"t{n} = AND(h{n}, {z})", f"k{n} = OR(g{n}, t{n})"]
            else:
                x, y = columns[w][:2]
                columns[w] = columns[w][2:]
                lines += [f"s{n} = XOR({x}, {y})", f"k{n} = AND({x}, {y})"]
            columns[w].append(f"s{n}")
            if w + 1 < 2 * bits:
                columns[w + 1].append(f"k{n}")
            n += 1
        if columns[w]:
            lines.append(f"OUTPUT({columns[w][0]})")
    return "\n".join(lines)


def random_logic(inputs, gates, seed):
    """Random netlist; reconvergent paths create some untestable (redundant) faults."""
    rng = random.Random(seed)
    nets = [f"i{k}" for k in range(inputs)]
    lines = [f"INPUT({n})" for n in nets]
    used = set()
    for k in range(gates):
        kind = rng.choice(["AND", "NAND", "OR", "NOR", "XOR", "XNOR", "NOT"])
        src = rng.sample(nets[-3 * inputs:], 1 if kind == "NOT" else rng.choice([2, 2, 3]))
        used.update(src)
        lines.append(f"g{k} = {kind}({', '.join(src)})")
        nets.append(f"g{k}")
    lines += [f"OUTPUT(g{k})" for k in range(gates) if f"g{k}" not in used]
    return "\n".join(lines)
