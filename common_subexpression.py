from dfg import DFGNode


def eliminate_common_subexpressions(dfg):
    """
    Eliminate structurally identical DFG expressions.

    ADD and MUL are commutative; SUB and DIV are order-sensitive.
    Reuses the first computed result and rewrites downstream references.
    Preserves primary output names.
    """
    aliases = {}
    expression_table = {}
    kept_nodes = []
    producer_by_output = {}
    removed_ids = []
    primary_outputs = set(dfg.outputs)

    def resolve(name):
        seen = set()
        while name in aliases and name not in seen:
            seen.add(name)
            name = aliases[name]
        return name

    def expression_key(operation, inputs):
        a, b = inputs
        if operation in ("ADD", "MUL"):
            a, b = sorted((a, b))
        return operation, a, b

    for original in dfg.topological_sort():
        inputs = [resolve(value) for value in original.inputs]
        key = expression_key(original.operation, inputs)

        if key not in expression_table:
            node = DFGNode(
                original.node_id,
                original.operation,
                inputs,
                original.output,
            )
            kept_nodes.append(node)
            producer_by_output[node.output] = node
            expression_table[key] = node.output
            continue

        existing_output = resolve(expression_table[key])

        if original.output in primary_outputs:
            producer = producer_by_output.get(existing_output)
            if producer is None:
                raise ValueError(
                    f"CSE cannot preserve primary output {original.output!r}"
                )

            old_output = producer.output
            producer.output = original.output
            producer_by_output.pop(old_output, None)
            producer_by_output[original.output] = producer
            aliases[old_output] = original.output
            expression_table[key] = original.output
        else:
            aliases[original.output] = existing_output

        removed_ids.append(original.node_id)

    for node in kept_nodes:
        node.inputs = [resolve(value) for value in node.inputs]

    dfg.nodes = kept_nodes
    dfg.build_dependencies()

    return {
        "removed": len(removed_ids),
        "removed_ids": removed_ids,
        "aliases": aliases,
        "remaining": len(kept_nodes),
    }
