from scheduler import get_latency


def bind_functional_units(schedule, resource_limits):
    """
    Bind scheduled operations to physical functional units.

    Units are non-pipelined, so a multi-cycle operation occupies its unit
    for its whole latency. Processing operations in start-time order and
    taking any free unit is optimal for interval colouring, so this always
    succeeds when the scheduler respected the resource limits.
    """

    units = {
        op: [f"{op}{i + 1}" for i in range(count)]
        for op, count in resource_limits.items()
    }

    free_at = {u: 1 for names in units.values() for u in names}

    binding = {}

    for cycle in sorted(schedule):

        for node in schedule[cycle]:

            candidates = [
                u for u in units.get(node.operation, [])
                if free_at[u] <= cycle
            ]

            if not candidates:
                raise RuntimeError(
                    f"Resource conflict in cycle {cycle} "
                    f"for {node.operation} (node {node.node_id})"
                )

            unit = candidates[0]

            free_at[unit] = cycle + get_latency(node.operation)

            binding[node.node_id] = unit
            node.functional_unit = unit

    return binding


def display_fu_binding(schedule, binding):

    print("\n========== FUNCTIONAL UNIT BINDING ==========")

    print(
        f"{'Cycle':<8}{'Node':<8}{'Operation':<12}{'Functional Unit':<18}"
    )

    print("-" * 46)

    for cycle in sorted(schedule):
        for node in schedule[cycle]:
            print(
                f"{cycle:<8}{node.node_id:<8}"
                f"{node.operation:<12}{binding[node.node_id]:<18}"
            )

    print("=" * 46)

    print("\nPhysical Functional Units:")

    for unit in sorted(set(binding.values())):
        operations = [n for n, fu in binding.items() if fu == unit]
        print(f"  {unit}: " + ", ".join(operations))

    print("=============================================\n")
