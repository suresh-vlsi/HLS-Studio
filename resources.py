
"""
Resource configuration for the HLS compiler.

Defines:
1. Default functional-unit limits.
2. Verilog operator symbols.
3. Reserved RTL signal names.
4. Parsing of user-configurable resource limits.
"""

# Default number of physical functional units.
RESOURCE_LIMITS = {
    "MUL": 1,
    "ADD": 1,
    "SUB": 1,
    "DIV": 1,
}

# Verilog operator used to implement each operation.
OPERATOR_SYMBOLS = {
    "ADD": "+",
    "SUB": "-",
    "MUL": "*",
    "DIV": "/",
}

# Names reserved by the generated RTL.
RESERVED_NAMES = {
    "clk",
    "reset",
    "done",
    "cycle",
}


def parse_resource_limits(spec=None):
    """
    Parse configurable functional-unit limits.

    Example:
        ADD=2,MUL=1,SUB=2,DIV=1

    Returns:
        Dictionary containing resource limits.
    """

    # Create an independent copy of default limits.
    limits = RESOURCE_LIMITS.copy()

    # Use defaults when no configuration is supplied.
    if spec is None:
        return limits

    if not spec.strip():
        raise ValueError("Resource specification cannot be empty.")

    # Process each operation configuration.
    for item in spec.split(","):

        item = item.strip()

        if "=" not in item:
            raise ValueError(
                f"Invalid resource specification: {item}. "
                "Expected FORMAT=COUNT."
            )

        operation, count = item.split("=", 1)

        operation = operation.strip().upper()
        count = count.strip()

        # Validate operation.
        if operation not in limits:
            raise ValueError(
                f"Unknown operation: {operation}. "
                f"Supported operations: {list(limits.keys())}"
            )

        # Validate resource count.
        try:
            count = int(count)
        except ValueError:
            raise ValueError(
                f"Invalid resource count for {operation}: {count}"
            )

        if count < 0:
            raise ValueError(
                f"Resource count for {operation} cannot be negative."
            )

        # Update configuration.
        limits[operation] = count

    return limits


def display_resource_limits(limits):
    """Display the selected hardware configuration."""

    print("\n========== RESOURCE CONFIGURATION ==========")

    for operation, count in limits.items():
        print(f"{operation:<8}: {count}")

    print("============================================\n")
