from collections import defaultdict

from scheduler import get_latency


def list_schedule(dfg, resource_limits):
    """
    Resource- and latency-constrained list scheduling.

    * A node is ready in cycle c only when every predecessor has FINISHED,
      i.e. start(pred) + latency(pred) <= c.
    * Functional units are not pipelined: a unit stays busy for the whole
      latency of the operation it executes.

    Returns (schedule, scheduled):
        schedule  : cycle -> [nodes that START in that cycle]
        scheduled : node_id -> start cycle
    """

    for node in dfg.nodes:
        if resource_limits.get(node.operation, 0) < 1:
            raise RuntimeError(
                f"Operation {node.operation} (node {node.node_id}) is used "
                f"but resource limit for it is "
                f"{resource_limits.get(node.operation, 0)}."
            )

    # free_at[op][i] = first cycle in which unit i of that op type is free
    free_at = {
        op: [1] * count for op, count in resource_limits.items()
    }

    scheduled = {}
    schedule = defaultdict(list)

    # A fully serial schedule always finishes within this bound.
    max_cycles = sum(get_latency(n.operation) for n in dfg.nodes) + 1

    cycle = 1

    while len(scheduled) < len(dfg.nodes):

        if cycle > max_cycles:
            raise RuntimeError("List scheduler failed to converge.")

        ready = [
            node for node in dfg.nodes
            if node.node_id not in scheduled
            and all(
                p.node_id in scheduled
                and scheduled[p.node_id] + get_latency(p.operation) <= cycle
                for p in node.predecessors
            )
        ]

        # Priority: least mobility first, then earliest ASAP, then id.
        ready.sort(key=lambda n: (n.mobility, n.asap, n.node_id))

        for node in ready:

            units = free_at[node.operation]

            free_unit = next(
                (i for i, t in enumerate(units) if t <= cycle),
                None
            )

            if free_unit is None:
                continue

            units[free_unit] = cycle + get_latency(node.operation)

            schedule[cycle].append(node)
            scheduled[node.node_id] = cycle

        cycle += 1

    return schedule, scheduled


def display_list_schedule(schedule, scheduled):

    print("\n========== LIST SCHEDULE ==========")

    for cycle in sorted(schedule):
        names = [node.node_id for node in schedule[cycle]]
        print(f"Cycle {cycle}: " + ", ".join(names))

    print("===================================\n")

    print("========== OPERATION TIMES ==========")

    for node_id in sorted(scheduled):
        print(f"{node_id}: Cycle {scheduled[node_id]}")

    print("=====================================\n")
