import asyncio
import json
from pathlib import Path

from mcp import Client
from mcp.client.stdio import StdioServerParameters
import pytest

from app import sharepoint_mcp_server as sharepoint


def test_get_site_resolves_discovery_page_to_tenant_root(monkeypatch):
    monkeypatch.setenv(
        "SHAREPOINT_SITE_URL",
        "https://exampletenant.sharepoint.com/_layouts/15/sharepoint.aspx/discover",
    )
    requests = []
    monkeypatch.setattr(
        sharepoint,
        "_graph_get",
        lambda path, params=None: requests.append((path, params)) or {"id": "root"},
    )

    result = json.loads(sharepoint.get_site())

    assert result == {"id": "root"}
    assert requests == [("/sites/exampletenant.sharepoint.com:/", None)]


def test_list_site_lists_resolves_configured_site_and_returns_items(monkeypatch):
    monkeypatch.setenv("SHAREPOINT_SITE_URL", "https://exampletenant.sharepoint.com")
    requests = []

    def graph_get(path, params=None):
        requests.append((path, params))
        if path == "/sites/exampletenant.sharepoint.com:/":
            return {"id": "tenant,site,root"}
        return {
            "value": [{"id": "list-1", "displayName": "Documents"}],
            "@odata.nextLink": "next-page",
        }

    monkeypatch.setattr(sharepoint, "_graph_get", graph_get)

    result = json.loads(sharepoint.list_site_lists())

    assert result == {
        "items": [{"id": "list-1", "displayName": "Documents"}],
        "has_more": True,
    }
    assert requests[1][0] == "/sites/tenant,site,root/lists"
    assert requests[1][1]["$top"] == 100


def test_list_drive_items_rejects_path_traversal():
    with pytest.raises(ValueError, match="cannot contain"):
        sharepoint.list_drive_items("drive-id", "../private")


def test_site_address_rejects_path_traversal(monkeypatch):
    monkeypatch.setenv(
        "SHAREPOINT_SITE_URL",
        "https://exampletenant.sharepoint.com/sites/../private",
    )

    with pytest.raises(RuntimeError, match="invalid site path"):
        sharepoint.get_site()


def test_sharepoint_mcp_registers_read_only_tools():
    project_root = Path(__file__).resolve().parents[2]
    server = StdioServerParameters(
        command="python",
        args=["-m", "backend.app.sharepoint_mcp_server"],
        cwd=project_root,
    )

    async def get_tool_names():
        async with Client(server) as client:
            result = await client.list_tools()
            return {tool.name for tool in result.tools}

    assert asyncio.run(get_tool_names()) == {
        "get_site",
        "search_sites",
        "list_site_lists",
        "get_list_items",
        "list_document_libraries",
        "list_drive_items",
    }
