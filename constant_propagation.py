from dfg import (
    DFGNode,
    is_numeric_literal,
    parse_numeric_literal,
)


def optimize_constants(dfg, width=16):
    """
    Constant folding, propagation and algebraic simplification.

    Primary outputs are always preserved. When an output is an alias
    of an existing computed value, its producer is renamed to that output.
    Arithmetic follows unsigned WIDTH-bit semantics.
    """
    if not isinstance(width, int) or isinstance(width, bool) or width < 1:
        raise ValueError("Data width must be a positive integer.")

    mask = (1 << width) - 1
    output_names = set(dfg.outputs)

    constants = {}
    aliases = {}
    kept_nodes = []
    producer_by_output = {}

    folded = 0
    simplified = 0
    removed_ids = []

    def resolve(name):
        seen = set()

        while name not in seen:
            seen.add(name)

            if name in aliases:
                name = aliases[name]
            elif name in constants:
                return str(constants[name])
            else:
                break

        return name

    def value_of(name):
        name = resolve(name)
        if is_numeric_literal(name):
            return parse_numeric_literal(name) & mask
        return None

    def fold(op, a, b):
        if op == "ADD":
            return (a + b) & mask
        if op == "SUB":
            return (a - b) & mask
        if op == "MUL":
            return (a * b) & mask
        if op == "DIV" and b != 0:
            return (a // b) & mask
        return None

    for original in dfg.topological_sort():
        a, b = (resolve(x) for x in original.inputs)
        av, bv = value_of(a), value_of(b)

        op = original.operation
        replacement = None
        result = None

        # Constant-only expression.
        if av is not None and bv is not None:
            result = fold(op, av, bv)

        # Algebraic identities.
        if result is None:
            if op == "ADD" and bv == 0:
                replacement = a
            elif op == "ADD" and av == 0:
                replacement = b
            elif op == "SUB" and bv == 0:
                replacement = a
            elif op == "SUB" and a == b:
                result = 0
            elif op == "MUL" and (av == 0 or bv == 0):
                result = 0
            elif op == "MUL" and bv == 1:
                replacement = a
            elif op == "MUL" and av == 1:
                replacement = b
            elif op == "DIV" and bv == 1:
                replacement = a

        is_primary_output = original.output in output_names

        # Internal constant expression: replace it with a known constant.
        if result is not None and not is_primary_output:
            constants[original.output] = result
            folded += 1
            removed_ids.append(original.node_id)
            continue

        # Internal identity expression: replace its result with an alias.
        if replacement is not None and not is_primary_output:
            aliases[original.output] = replacement
            simplified += 1
            removed_ids.append(original.node_id)
            continue

        # A primary output cannot simply disappear. If it aliases a
        # previously computed signal, rename that producer to the output.
        if is_primary_output and replacement is not None:
            replacement = resolve(replacement)
            producer = producer_by_output.get(replacement)

            if producer is not None:
                old_name = producer.output
                producer.output = original.output

                producer_by_output.pop(old_name, None)
                producer_by_output[original.output] = producer

                aliases[old_name] = original.output
                simplified += 1
                removed_ids.append(original.node_id)
                continue

        # Keep this operation. This includes constant-valued primary
        # outputs and aliases of primary inputs.
        node = DFGNode(
            original.node_id,
            op,
            [a, b],
            original.output,
        )

        kept_nodes.append(node)
        producer_by_output[node.output] = node

    # Resolve aliases/constants in every retained operation.
    for node in kept_nodes:
        node.inputs = [resolve(x) for x in node.inputs]

    dfg.nodes = kept_nodes
    dfg.build_dependencies()

    # Remove anything made unused by the transformations.
    dce_removed = dfg.eliminate_dead_code()

    return {
        "folded": folded,
        "simplified": simplified,
        "removed_ids": removed_ids,
        "dce_removed": [n.node_id for n in dce_removed],
        "constants": constants,
        "aliases": aliases,
        "remaining": len(dfg.nodes),
    }
