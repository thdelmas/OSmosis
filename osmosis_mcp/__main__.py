"""Entry point: python -m osmosis_mcp (stdio transport)."""

from osmosis_mcp.server import mcp

if __name__ == "__main__":
    mcp.run("stdio")
