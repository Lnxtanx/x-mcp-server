"""
X API MCP Server - Entry point for Smithery deployment
"""
from .main import mcp

if __name__ == "__main__":
    # Run with HTTP transport for cloud deployment
    mcp.run(transport="sse")
