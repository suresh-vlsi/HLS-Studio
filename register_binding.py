from scheduler import get_latency


def find_variable_live_ranges(dfg, scheduled):
    """
    Live range of every intermediate variable as a half-open interval
    (write_cycle, last_read_cycle_end).

    * A result is written into its register at the END of the cycle in
      which its operation finishes: start + latency - 1.
    * Operands are read for the whole duration of the consuming operation
      (the functional unit is combinational), so the last read happens in
      the consumer's final cycle: start + latency - 1.

    Primary outputs live in their own output registers and are excluded.
    """

    live_ranges = {}

    for node in dfg.nodes:

        variable = node.output

        if variable in dfg.outputs:
            continue

        write_cycle = (
            scheduled[node.node_id] + get_latency(node.operation) - 1
        )

        read_ends = [
            scheduled[s.node_id] + get_latency(s.operation) - 1
            for s in node.successors
        ]

        # A value that is never consumed still needs one slot.
        # Half-open interval: the old value is read combinationally during
        # the consumer's final cycle and may be overwritten at that cycle's
        # active clock edge using nonblocking register semantics. Therefore
        # the endpoint is exclusive and a new value written at that edge may
        # safely reuse the register.
        last_read = max(read_ends) if read_ends else write_cycle + 1

        live_ranges[variable] = (write_cycle, last_read)

    return live_ranges


def live_ranges_overlap(
    range1,
    range2
):

    start1, end1 = range1
    start2, end2 = range2

    return (
        start1 < end2
        and start2 < end1
    )

def allocate_registers(
    live_ranges
):

    registers = {}

    # Process variables by
    # production time
    variables = sorted(
        live_ranges,
        key=lambda variable: (
            live_ranges[variable][0],
            variable
        )
    )

    for variable in variables:

        assigned = False

        for register in sorted(
            set(registers.values())
        ):

            conflict = False

            for other_variable, other_register in registers.items():

                if other_register != register:
                    continue

                if live_ranges_overlap(
                    live_ranges[variable],
                    live_ranges[other_variable]
                ):

                    conflict = True
                    break

            if not conflict:

                registers[variable] = register
                assigned = True
                break

        if not assigned:

            register_number = (
                len(set(registers.values()))
                + 1
            )

            register = f"R{register_number}"

            registers[variable] = register

    return registers

def display_register_binding(
    live_ranges,
    registers
):

    print(
        "\n========== REGISTER BINDING =========="
    )

    print(
        f"{'Variable':<12}"
        f"{'Live Range':<15}"
        f"{'Register':<10}"
    )

    print("-" * 37)

    for variable in sorted(
        live_ranges,
        key=lambda x: live_ranges[x][0]
    ):

        start, end = live_ranges[
            variable
        ]

        print(
            f"{variable:<12}"
            f"[{start}, {end})"
            f"{'':<8}"
            f"{registers[variable]:<10}"
        )

    print("=" * 37)

    print(
        "\nPhysical Registers:"
    )

    for register in sorted(
        set(registers.values())
    ):

        variables = [
            variable
            for variable, reg
            in registers.items()
            if reg == register
        ]

        print(
            f"  {register}: "
            + ", ".join(variables)
        )

    print(
        "=======================================\n"
    )