# Test Pattern Generator and Fault Simulator

![atpg-fault-simulator technical overview](docs/figure.jpg)

**Subject: Digital IC Design (Design for Testability)**

Bit-parallel stuck-at fault simulation, PODEM test generation and test compaction for gate-level circuits.

## Results
- PODEM agrees with exhaustive simulation on every fault of 28 small circuits
- 12-bit multiplier: 100 % coverage with 28 patterns
- Random 500-gate circuit: 96.5 % coverage, 28 faults left unresolved at the backtrack limit

User guide: [docs/User_Guide.pdf](docs/User_Guide.pdf).

## Run
```bash
pip install -r requirements.txt
python -m pytest
python experiments.py
```

## Limitations
Combinational circuits and stem faults only. Generated benchmarks plus c17.
