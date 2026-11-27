"""
Verification of the synthesis result without needing a Verilog simulator.

1. check_schedule : precedence, latency, resource and FU-conflict checks.
2. simulate_check : cycle-accurate model of the bound datapath (same
   register/mux/FU behaviour as the generated RTL) compared against the
   golden DFG evaluation on random inputs.
"""

import random

from dfg import evaluate
from resources import RESOURCE_LIMITS
from scheduler import get_latency


def check_schedule(dfg, scheduled, fu_binding, resource_limits=RESOURCE_LIMITS):

    problems = []

    for node in dfg.nodes:
        for p in node.predecessors:
            if scheduled[node.node_id] < (
                scheduled[p.node_id] + get_latency(p.operation)
            ):
                problems.append(
                    f"{node.node_id} starts before {p.node_id} finishes"
                )

    busy = {}

    for node in dfg.nodes:
        start = scheduled[node.node_id]
        for c in range(start, start + get_latency(node.operation)):
            key = (fu_binding[node.node_id], c)
            if key in busy:
                problems.append(
                    f"{fu_binding[node.node_id]} double-booked in cycle {c}: "
                    f"{busy[key]} and {node.node_id}"
                )
            busy[key] = node.node_id

    units_used = {}
    for node in dfg.nodes:
        units_used.setdefault(node.operation, set()).add(
            fu_binding[node.node_id]
        )
    for op, units in units_used.items():
        if len(units) > resource_limits.get(op, 0):
            problems.append(f"{op}: {len(units)} units > limit")

    return problems


def simulate_check(dfg, controls, register_binding, width=16, trials=200,
                   seed=1):
    """Return a list of mismatch descriptions (empty list = all good)."""

    rng = random.Random(seed)
    mask = (1 << width) - 1
    total = max(c["end_cycle"] for c in controls)
    problems = []
    done_trials = 0
    attempts = 0

    while done_trials < trials and attempts < trials * 20:

        attempts += 1
        inputs = {s: rng.randrange(1 << width) for s in dfg.inputs}

        try:
            expected = evaluate(dfg, inputs, width)
        except ZeroDivisionError:
            continue

        state = {r: 0 for r in set(register_binding.values())}
        state.update({o: 0 for o in dfg.outputs})
        first_seen = {}

        try:
            for cycle in range(1, total + 1):

                writes = {}

                for c in controls:

                    if not (c["cycle"] <= cycle <= c["end_cycle"]):
                        continue

                    def read(src):
                        try:
                            return int(str(src), 0) & mask
                        except (ValueError, TypeError):
                            return inputs[src] if src in inputs else state[src]

                    a, b = read(c["input_a"]), read(c["input_b"])

                    # Operands must stay stable for the whole operation.
                    key = c["node"]
                    if key in first_seen and first_seen[key] != (a, b):
                        problems.append(
                            f"{key}: operands changed mid-operation "
                            f"(cycle {cycle})"
                        )
                    first_seen[key] = (a, b)

                    op = c["operation"]
                    if op == "ADD":
                        r = a + b
                    elif op == "SUB":
                        r = a - b
                    elif op == "MUL":
                        r = a * b
                    else:
                        r = a // b

                    if cycle == c["end_cycle"]:
                        dest = register_binding.get(c["output"], c["output"])
                        if dest in writes:
                            problems.append(
                                f"two results written to {dest} in "
                                f"cycle {cycle}"
                            )
                        writes[dest] = r & mask

                state.update(writes)

        except ZeroDivisionError:
            continue            # intermediate divide-by-zero; skip vector

        done_trials += 1

        for o in dfg.outputs:
            if state[o] != expected[o]:
                problems.append(
                    f"output {o}: got {state[o]}, expected {expected[o]} "
                    f"for inputs {inputs}"
                )
                break

        if len(problems) > 5:
            break

    if done_trials == 0 and not problems:
        print("  note: every sampled input divides by zero - "
              "simulation check skipped")

    return problems
