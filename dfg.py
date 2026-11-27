import re

from resources import OPERATOR_SYMBOLS, RESERVED_NAMES


class DFGError(ValueError):
    """Raised for malformed DFG input."""


_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def parse_numeric_literal(value):
    """Parse decimal, hexadecimal, binary, or octal integer literals."""
    text = str(value).strip()
    try:
        # Treat ordinary signed/unsigned digit strings as decimal (including 08).
        if re.fullmatch(r"[+-]?\\d+", text):
            return int(text, 10)
        return int(text, 0)
    except (ValueError, TypeError):
        raise ValueError(f"Invalid numeric literal: {value!r}")


def is_numeric_literal(value):
    """Return True if value is a supported integer literal."""
    try:
        parse_numeric_literal(value)
        return True
    except ValueError:
        return False


# Names the generated RTL creates itself (registers, FU operand/result nets).
_GENERATED = re.compile(
    r"^(R\d+|(add|sub|mul|div)\d+_(a|b|result))$"
)


class DFGNode:

    def __init__(self, node_id, operation, inputs, output):

        self.node_id = node_id
        self.operation = operation
        self.inputs = inputs
        self.output = output

        # Dependency information
        self.predecessors = []
        self.successors = []

        # Scheduling information
        self.asap = None
        self.alap = None
        self.mobility = None

        # Binding information
        self.functional_unit = None

    def __repr__(self):

        return (
            f"DFGNode("
            f"id={self.node_id}, "
            f"op={self.operation}, "
            f"inputs={self.inputs}, "
            f"output={self.output})"
        )


class DFG:

    def __init__(self):

        self.inputs = []
        self.nodes = []
        self.outputs = []

    def add_node(self, node):

        self.nodes.append(node)

    def get_node(self, node_id):

        for node in self.nodes:

            if node.node_id == node_id:
                return node

        return None

    def get_node_by_output(self, variable):

        return {n.output: n for n in self.nodes}.get(variable)

    def build_dependencies(self):

        # Clear existing dependencies
        for node in self.nodes:

            node.predecessors = []
            node.successors = []

        producers = {n.output: n for n in self.nodes}

        # Determine dependencies
        for node in self.nodes:

            for input_variable in node.inputs:

                producer = producers.get(input_variable)

                if producer is not None:

                    # producer -> current node

                    if producer not in node.predecessors:

                        node.predecessors.append(
                            producer
                        )

                    if node not in producer.successors:

                        producer.successors.append(
                            node
                        )

    def eliminate_dead_code(self):
        """
        Remove operations that do not contribute to any primary output.
        Returns the list of removed nodes.
        """
        self.build_dependencies()

        producers = {
            node.output: node
            for node in self.nodes
        }

        live_nodes = set()
        stack = []

        # Start from the nodes producing primary outputs.
        for output in self.outputs:
            producer = producers.get(output)
            if producer is not None:
                stack.append(producer)

        # Trace dependencies backwards.
        while stack:
            node = stack.pop()

            if node in live_nodes:
                continue

            live_nodes.add(node)

            for variable in node.inputs:
                producer = producers.get(variable)
                if producer is not None:
                    stack.append(producer)

        removed = [
            node for node in self.nodes
            if node not in live_nodes
        ]

        self.nodes = [
            node for node in self.nodes
            if node in live_nodes
        ]

        # Rebuild dependencies after removing dead nodes.
        self.build_dependencies()

        return removed

    def topological_sort(self):

        # Calculate indegree of every node
        indegree = {}

        for node in self.nodes:

            indegree[node.node_id] = len(
                node.predecessors
            )

        # Nodes with no predecessors
        ready = []

        for node in self.nodes:

            if indegree[node.node_id] == 0:

                ready.append(node)

        order = []

        while ready:

            current = ready.pop(0)

            order.append(current)

            # Remove current node from the graph
            for successor in current.successors:

                indegree[successor.node_id] -= 1

                if indegree[successor.node_id] == 0:

                    ready.append(successor)

        # If not all nodes were processed,
        # the graph contains a cycle.
        if len(order) != len(self.nodes):

            raise ValueError(
                "DFG contains a cycle. "
                "The DFG must be acyclic."
            )

        return order

    def display(self):

        print("\n========== DFG ==========")

        print("\nPrimary Inputs:")
        print(self.inputs)

        print("\nOperations:")

        for node in self.nodes:

            print(
                f"{node.node_id}: "
                f"{node.operation} "
                f"{node.inputs} -> "
                f"{node.output}"
            )

        print("\nPrimary Outputs:")
        print(self.outputs)

        print("=========================\n")

    def display_dependencies(self):

        print(
            "\n========== DEPENDENCY GRAPH =========="
        )

        for node in self.nodes:

            predecessors = [
                n.node_id
                for n in node.predecessors
            ]

            successors = [
                n.node_id
                for n in node.successors
            ]

            print(f"\nNode: {node.node_id}")

            print(
                f"  Operation    : "
                f"{node.operation}"
            )

            print(
                f"  Inputs       : "
                f"{node.inputs}"
            )

            print(
                f"  Output       : "
                f"{node.output}"
            )

            print(
                f"  Predecessors : "
                f"{predecessors}"
            )

            print(
                f"  Successors   : "
                f"{successors}"
            )

        print(
            "\n======================================\n"
        )


# ======================================================================
# Parsing and validation
# ======================================================================

def _check_name(name, where):

    if not _IDENT.match(name):
        raise DFGError(f"{where}: '{name}' is not a valid identifier")

    if name in RESERVED_NAMES or _GENERATED.match(name):
        raise DFGError(
            f"{where}: '{name}' clashes with a signal name used by the "
            f"generated RTL"
        )


def parse_dfg(filename):
    """Parse and validate a .dfg file. Raises DFGError on bad input."""

    dfg = DFG()
    seen_inputs = seen_outputs = False

    with open(filename, "r") as file:

        for lineno, raw in enumerate(file, 1):

            line = raw.split("#", 1)[0].strip()

            if not line:
                continue

            where = f"{filename}:{lineno}"

            if line.startswith("INPUTS:"):

                if seen_inputs:
                    raise DFGError(f"{where}: duplicate INPUTS declaration")
                data = line.split(":", 1)[1]
                raw_names = data.split(",")
                if any(not x.strip() for x in raw_names):
                    raise DFGError(f"{where}: INPUTS contains an empty name")
                dfg.inputs = [x.strip() for x in raw_names]
                seen_inputs = True

            elif line.startswith("OUTPUTS:"):

                if seen_outputs:
                    raise DFGError(f"{where}: duplicate OUTPUTS declaration")
                data = line.split(":", 1)[1]
                raw_names = data.split(",")
                if any(not x.strip() for x in raw_names):
                    raise DFGError(f"{where}: OUTPUTS contains an empty name")
                dfg.outputs = [x.strip() for x in raw_names]
                seen_outputs = True

            elif line.startswith("NODE:"):

                tokens = line.split(":", 1)[1].split()

                if len(tokens) != 5:
                    raise DFGError(
                        f"{where}: expected 'NODE: <id> <op> <in1> <in2> "
                        f"<out>', got {len(tokens)} fields"
                    )

                node_id, operation, in1, in2, out = tokens
                operation = operation.upper()

                if operation not in OPERATOR_SYMBOLS:
                    raise DFGError(
                        f"{where}: unknown operation '{operation}' "
                        f"(supported: {', '.join(OPERATOR_SYMBOLS)})"
                    )

                dfg.add_node(DFGNode(node_id, operation, [in1, in2], out))

            else:
                raise DFGError(f"{where}: unrecognised line '{line}'")

    if not seen_inputs or not dfg.inputs:
        raise DFGError(f"{filename}: missing INPUTS")

    if not seen_outputs or not dfg.outputs:
        raise DFGError(f"{filename}: missing OUTPUTS")

    if not dfg.nodes:
        raise DFGError(f"{filename}: no NODE definitions")

    validate(dfg)

    return dfg


def validate(dfg):
    """Structural checks; also builds dependencies and checks acyclicity."""

    for name in dfg.inputs + dfg.outputs:
        _check_name(name, "port")

    if len(set(dfg.inputs)) != len(dfg.inputs):
        raise DFGError("duplicate primary input")

    if len(set(dfg.outputs)) != len(dfg.outputs):
        raise DFGError("duplicate primary output")

    ids, produced = set(), {}

    for node in dfg.nodes:

        _check_name(node.node_id, "node identifier")
        if node.node_id in ids:
            raise DFGError(f"duplicate node id {node.node_id}")

        ids.add(node.node_id)

        _check_name(node.output, f"node {node.node_id}")

        if node.output in dfg.inputs:
            raise DFGError(
                f"node {node.node_id} writes primary input '{node.output}'"
            )

        if node.output in produced:
            raise DFGError(
                f"variable '{node.output}' is produced by both "
                f"{produced[node.output]} and {node.node_id}"
            )

        produced[node.output] = node.node_id

    for node in dfg.nodes:
        for variable in node.inputs:
            if is_numeric_literal(variable):
                continue
            if variable not in dfg.inputs and variable not in produced:
                raise DFGError(
                    f"node {node.node_id} reads undefined variable "
                    f"'{variable}'"
                )

    for variable in dfg.outputs:
        if variable not in produced:
            raise DFGError(
                f"output '{variable}' is not produced by any node"
            )

    dfg.build_dependencies()
    dfg.topological_sort()          # raises ValueError on a cycle

    # Non-fatal: values nobody uses.
    dfg.warnings = [
        f"node {n.node_id} result '{n.output}' is never used"
        for n in dfg.nodes
        if not n.successors and n.output not in dfg.outputs
    ]


def evaluate(dfg, values, width=16):
    """Reference (golden) evaluation of the DFG with WIDTH-bit arithmetic."""

    if not isinstance(width, int) or isinstance(width, bool) or width < 1:
        raise ValueError("Data width must be a positive integer.")
    missing = set(dfg.inputs) - set(values)
    if missing:
        raise ValueError(f"Missing primary input values: {sorted(missing)}")

    mask = (1 << width) - 1
    env = {k: v & mask for k, v in values.items()}

    for node in dfg.topological_sort():

        def read_operand(source):
            if is_numeric_literal(source):
                return parse_numeric_literal(source) & mask
            return env[source]

        a, b = (read_operand(x) for x in node.inputs)

        if node.operation == "ADD":
            r = a + b
        elif node.operation == "SUB":
            r = a - b
        elif node.operation == "MUL":
            r = a * b
        else:
            r = a // b                # ZeroDivisionError propagates

        env[node.output] = r & mask

    return {o: env[o] for o in dfg.outputs}
