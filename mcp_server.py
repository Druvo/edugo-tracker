"""A small MCP server over stdio so your AI assistant can read your applications.

Runs for one account: set ADMITPATH_USER to the username. No delete, settings, key or file access.
"""
import os

import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()

from mcp.server import MCPServer  # noqa: E402

from tracker import mcp_tools  # noqa: E402

server = MCPServer("admitpath")
for tool in (mcp_tools.list_applications, mcp_tools.upcoming_dates, mcp_tools.check_requirements, mcp_tools.add_note):
    server.tool()(tool)

if __name__ == "__main__":
    server.run()
