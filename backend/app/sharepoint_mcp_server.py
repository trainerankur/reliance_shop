import json
import os
import time
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

import httpx
from dotenv import dotenv_values, load_dotenv
from mcp.server import MCPServer


_ENV_FILE = Path(__file__).resolve().parents[1] / ".env"
load_dotenv(_ENV_FILE)
for _key, _value in dotenv_values(_ENV_FILE).items():
    if _key.startswith("SHAREPOINT_") and not os.environ.get(_key) and _value:
        os.environ[_key] = _value

GRAPH_API_BASE = "https://graph.microsoft.com/v1.0"
MAX_LIMIT = 500
_TOKEN_REFRESH_MARGIN_SECONDS = 60

mcp = MCPServer("reliance-sharepoint")
_cached_token: str | None = None
_token_expires_at = 0.0


def _validate_limit(limit: int) -> None:
    if (
        isinstance(limit, bool)
        or not isinstance(limit, int)
        or not 1 <= limit <= MAX_LIMIT
    ):
        raise ValueError(f"Limit must be between 1 and {MAX_LIMIT}.")


def _get_site_address() -> tuple[str, str]:
    site_url = os.environ.get("SHAREPOINT_SITE_URL", "").strip()
    parsed_url = urlsplit(site_url)
    if (
        parsed_url.scheme != "https"
        or not parsed_url.hostname
        or not parsed_url.hostname.lower().endswith(".sharepoint.com")
        or parsed_url.port is not None
        or parsed_url.username is not None
        or parsed_url.password is not None
    ):
        raise RuntimeError(
            "Set SHAREPOINT_SITE_URL to an HTTPS SharePoint Online site URL."
        )

    site_path = unquote(parsed_url.path).strip("/")
    if any(part.lower() == "_layouts" for part in site_path.split("/")):
        site_path = ""
    elif any(part in (".", "..") for part in site_path.split("/")):
        raise RuntimeError("SHAREPOINT_SITE_URL contains an invalid site path.")
    return parsed_url.hostname, site_path


def _get_access_token() -> str:
    global _cached_token, _token_expires_at

    now = time.monotonic()
    if _cached_token and now < _token_expires_at - _TOKEN_REFRESH_MARGIN_SECONDS:
        return _cached_token

    tenant_id = os.environ.get("SHAREPOINT_TENANT_ID", "").strip()
    client_id = os.environ.get("SHAREPOINT_CLIENT_ID", "").strip()
    client_secret = os.environ.get("SHAREPOINT_CLIENT_SECRET", "")
    if not tenant_id or not client_id or not client_secret:
        raise RuntimeError(
            "Set SHAREPOINT_TENANT_ID, SHAREPOINT_CLIENT_ID, and "
            "SHAREPOINT_CLIENT_SECRET before using SharePoint tools."
        )

    token_url = (
        "https://login.microsoftonline.com/"
        f"{quote(tenant_id, safe='')}/oauth2/v2.0/token"
    )
    try:
        response = httpx.post(
            token_url,
            data={
                "client_id": client_id,
                "client_secret": client_secret,
                "scope": "https://graph.microsoft.com/.default",
                "grant_type": "client_credentials",
            },
            timeout=30.0,
        )
        response.raise_for_status()
        token_data = response.json()
    except (httpx.HTTPError, ValueError) as error:
        raise RuntimeError(
            "Could not obtain a Microsoft Graph access token. Check the "
            "SharePoint app registration and tenant configuration."
        ) from error

    if not isinstance(token_data, dict):
        raise RuntimeError("The Microsoft identity response was not an object.")

    access_token = token_data.get("access_token")
    if not isinstance(access_token, str) or not access_token:
        raise RuntimeError("The Microsoft identity response did not contain a token.")

    expires_in = token_data.get("expires_in", 3600)
    if isinstance(expires_in, bool) or not isinstance(expires_in, (int, float)):
        raise RuntimeError("The Microsoft identity response had an invalid token expiry.")

    _cached_token = access_token
    _token_expires_at = time.monotonic() + expires_in
    return access_token


def _graph_get(path: str, params: dict[str, str | int] | None = None) -> dict:
    try:
        response = httpx.get(
            f"{GRAPH_API_BASE}{path}",
            headers={"Authorization": f"Bearer {_get_access_token()}"},
            params=params,
            timeout=30.0,
        )
        response.raise_for_status()
        result = response.json()
    except httpx.HTTPStatusError as error:
        try:
            detail = error.response.json().get("error", {}).get("message")
        except ValueError:
            detail = None
        message = detail or f"Microsoft Graph returned HTTP {error.response.status_code}."
        raise RuntimeError(f"SharePoint request failed: {message}") from error
    except (httpx.HTTPError, ValueError) as error:
        raise RuntimeError("Could not complete the Microsoft Graph request.") from error

    if not isinstance(result, dict):
        raise RuntimeError("Microsoft Graph returned an unexpected response.")
    return result


def _configured_site_id() -> str:
    hostname, site_path = _get_site_address()
    encoded_path = quote(site_path, safe="/")
    return _graph_get(f"/sites/{hostname}:/{encoded_path}").get("id", "")


def _collection_result(response: dict) -> str:
    return json.dumps(
        {
            "items": response.get("value", []),
            "has_more": bool(response.get("@odata.nextLink")),
        },
        ensure_ascii=False,
        default=str,
    )


@mcp.tool()
def get_site() -> str:
    """Get the configured SharePoint site details."""
    hostname, site_path = _get_site_address()
    encoded_path = quote(site_path, safe="/")
    result = _graph_get(f"/sites/{hostname}:/{encoded_path}")
    return json.dumps(result, ensure_ascii=False, default=str)


@mcp.tool()
def search_sites(query: str, limit: int = 25) -> str:
    """Search SharePoint sites by name or keywords. Limits must be 1 to 500."""
    _validate_limit(limit)
    if not isinstance(query, str) or not query.strip():
        raise ValueError("Provide a non-empty site search query.")
    return _collection_result(
        _graph_get("/sites", {"search": query.strip(), "$top": limit})
    )


@mcp.tool()
def list_site_lists(site_id: str = "", limit: int = 100) -> str:
    """List SharePoint lists and libraries at a site. Limits must be 1 to 500."""
    _validate_limit(limit)
    target_site_id = site_id.strip() if site_id else _configured_site_id()
    if not target_site_id:
        raise RuntimeError("Could not resolve the configured SharePoint site.")
    encoded_site_id = quote(target_site_id, safe=",")
    response = _graph_get(
        f"/sites/{encoded_site_id}/lists",
        {
            "$top": limit,
            "$select": "id,name,displayName,webUrl,list",
        },
    )
    return _collection_result(response)


@mcp.tool()
def get_list_items(site_id: str, list_id: str, limit: int = 100) -> str:
    """Read items and fields from a SharePoint list. Limits must be 1 to 500."""
    _validate_limit(limit)
    if not isinstance(site_id, str) or not site_id.strip():
        raise ValueError("Provide a site ID.")
    if not isinstance(list_id, str) or not list_id.strip():
        raise ValueError("Provide a list ID.")
    encoded_site_id = quote(site_id.strip(), safe=",")
    encoded_list_id = quote(list_id.strip(), safe="")
    response = _graph_get(
        f"/sites/{encoded_site_id}/lists/{encoded_list_id}/items",
        {"$top": limit, "$expand": "fields"},
    )
    return _collection_result(response)


@mcp.tool()
def list_document_libraries(site_id: str = "", limit: int = 100) -> str:
    """List document libraries at a site. Limits must be 1 to 500."""
    _validate_limit(limit)
    target_site_id = site_id.strip() if site_id else _configured_site_id()
    if not target_site_id:
        raise RuntimeError("Could not resolve the configured SharePoint site.")
    encoded_site_id = quote(target_site_id, safe=",")
    response = _graph_get(
        f"/sites/{encoded_site_id}/drives",
        {"$top": limit, "$select": "id,name,driveType,webUrl"},
    )
    return _collection_result(response)


@mcp.tool()
def list_drive_items(
    drive_id: str, folder_path: str = "", limit: int = 100
) -> str:
    """List files and folders in a document library folder. Limits must be 1 to 500."""
    _validate_limit(limit)
    if not isinstance(drive_id, str) or not drive_id.strip():
        raise ValueError("Provide a document library drive ID.")
    if not isinstance(folder_path, str):
        raise ValueError("Folder path must be a string.")

    path_parts = folder_path.strip("/").split("/") if folder_path.strip("/") else []
    if any(part in (".", "..") for part in path_parts):
        raise ValueError("Folder path cannot contain '.' or '..' segments.")

    encoded_drive_id = quote(drive_id.strip(), safe="")
    if path_parts:
        encoded_folder_path = quote("/".join(path_parts), safe="/")
        endpoint = f"/drives/{encoded_drive_id}/root:/{encoded_folder_path}:/children"
    else:
        endpoint = f"/drives/{encoded_drive_id}/root/children"

    response = _graph_get(
        endpoint,
        {
            "$top": limit,
            "$select": "id,name,size,webUrl,folder,file,lastModifiedDateTime",
        },
    )
    return _collection_result(response)


if __name__ == "__main__":
    mcp.run()
