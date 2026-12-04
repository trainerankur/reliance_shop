import asyncio
import json
from pathlib import Path

from fastapi.testclient import TestClient
from mcp import Client
from mcp.client.stdio import StdioServerParameters
import pytest
from sqlalchemy import URL, create_engine, text

from app.main import app
from app.mysql_mcp_server import describe_table, execute_query, list_tables, read_table

client = TestClient(app)


@pytest.fixture(autouse=True)
def product_database(tmp_path, monkeypatch):
    database_path = tmp_path / "products.sqlite"
    database_url = URL.create("sqlite", database=str(database_path))
    monkeypatch.setenv("DATABASE_URL", str(database_url))

    engine = create_engine(database_url)
    with engine.begin() as connection:
        connection.execute(
            text(
                "CREATE TABLE products ("
                "id INTEGER PRIMARY KEY, name TEXT NOT NULL, category TEXT NOT NULL, "
                "price NUMERIC NOT NULL, stock_quantity INTEGER NOT NULL, "
                "active BOOLEAN NOT NULL)"
            )
        )
        connection.execute(
            text(
                "INSERT INTO products "
                "(id, name, category, price, stock_quantity, active) "
                "VALUES (:id, :name, :category, :price, :stock_quantity, :active)"
            ),
            [
                {
                    "id": 101,
                    "name": "4K Smart Television",
                    "category": "Televisions",
                    "price": 42999,
                    "stock_quantity": 12,
                    "active": True,
                },
                {
                    "id": 102,
                    "name": "Wireless Headphones",
                    "category": "Audio",
                    "price": 2499,
                    "stock_quantity": 4,
                    "active": True,
                },
                {
                    "id": 103,
                    "name": "Front Load Washing Machine",
                    "category": "Appliances",
                    "price": 31990,
                    "stock_quantity": 0,
                    "active": True,
                },
                {
                    "id": 104,
                    "name": "Android Smartphone",
                    "category": "Mobiles",
                    "price": 18999,
                    "stock_quantity": 25,
                    "active": True,
                },
                {
                    "id": 105,
                    "name": "Inactive Product",
                    "category": "Other",
                    "price": 100,
                    "stock_quantity": 1,
                    "active": False,
                },
            ],
        )
    yield
    engine.dispose()


def test_health_check():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_list_products():
    response = client.get("/api/products")
    assert response.status_code == 200
    assert len(response.json()) == 4
    assert 105 not in {product["id"] for product in response.json()}


def test_search_products():
    response = client.get("/api/products?search=headphones")
    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["id"] == 102


def test_product_not_found():
    response = client.get("/api/products/999")
    assert response.status_code == 404


def test_low_stock_products():
    response = client.get("/api/products/low-stock?threshold=5")
    assert response.status_code == 200
    assert {item["id"] for item in response.json()} == {102, 103}


def test_get_inactive_product_by_id():
    response = client.get("/api/products/105")
    assert response.status_code == 200
    assert response.json()["active"] is False


def test_product_routes_report_missing_database_configuration(monkeypatch):
    monkeypatch.delenv("DATABASE_URL")

    response = client.get("/api/products")

    assert response.status_code == 503
    assert response.json() == {"detail": "Product database is not configured."}


def test_mysql_mcp_lists_describes_and_reads_tables():
    assert "products" in list_tables()

    columns = json.loads(describe_table("products"))
    assert {column["name"] for column in columns} >= {"id", "name", "stock_quantity"}

    rows = json.loads(read_table("products", limit=1))
    assert len(rows) == 1
    assert rows[0]["id"] in {101, 102, 103, 104, 105}


def test_mysql_mcp_rejects_invalid_table_and_row_limit():
    with pytest.raises(ValueError, match="valid table name"):
        read_table("products; DROP TABLE products")

    with pytest.raises(ValueError, match="between 1 and 500"):
        read_table("products", limit=501)


def test_mysql_mcp_executes_select_query_and_returns_rows():
    result = json.loads(
        execute_query(
            "SELECT id, name FROM products WHERE active = 1 "
            "ORDER BY stock_quantity DESC LIMIT 1"
        )
    )

    assert result == {
        "rows": [{"id": 104, "name": "Android Smartphone"}],
        "truncated": False,
    }


def test_mysql_mcp_caps_select_query_results():
    result = json.loads(
        execute_query(
            "SELECT first_product.id "
            "FROM products AS first_product "
            "CROSS JOIN products AS second_product "
            "CROSS JOIN products AS third_product "
            "CROSS JOIN products AS fourth_product"
        )
    )

    assert len(result["rows"]) == 500
    assert result["truncated"] is True


def test_mysql_mcp_allows_semicolons_inside_quoted_values():
    result = json.loads(execute_query("SELECT 'one; two' AS value"))

    assert result == {"rows": [{"value": "one; two"}], "truncated": False}


@pytest.mark.parametrize(
    "query",
    [
        "DELETE FROM products",
        "SELECT * FROM products; DROP TABLE products",
        "SELECT * FROM products INTO OUTFILE '/tmp/products.csv'",
        "SELECT * FROM products FOR UPDATE",
        "SELECT * FROM products FOR SHARE",
        "SELECT * FROM products -- comment",
    ],
)
def test_mysql_mcp_rejects_non_read_only_select_queries(query):
    with pytest.raises(ValueError):
        execute_query(query)


def test_mysql_mcp_registers_read_only_tools():
    project_root = Path(__file__).resolve().parents[2]
    server = StdioServerParameters(
        command="python",
        args=["-m", "backend.app.mysql_mcp_server"],
        cwd=project_root,
    )

    async def get_tool_names():
        async with Client(server) as client:
            result = await client.list_tools()
            return {tool.name for tool in result.tools}

    assert asyncio.run(get_tool_names()) == {
        "list_tables",
        "describe_table",
        "read_table",
        "execute_query",
    }
