import json
import re

from mcp.server import MCPServer
from sqlalchemy import inspect, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.engine.reflection import Inspector

from .database import DatabaseConfigurationError, get_database_engine


MAX_READ_LIMIT = 500
_TABLE_NAME_PATTERN = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")
_FORBIDDEN_SELECT_PATTERN = re.compile(
    r"\bINTO\b|\bFOR\s+(?:UPDATE|SHARE)\b|"
    r"\bLOCK\s+IN\s+SHARE\s+MODE\b|:=|@",
    re.IGNORECASE,
)

mcp = MCPServer("reliance-store-operations-mysql")


def _validate_table_name(table_name: str) -> None:
    if not _TABLE_NAME_PATTERN.fullmatch(table_name):
        raise ValueError("Provide a valid table name.")


def _validate_select_query(query: str) -> str:
    if not isinstance(query, str) or not query.strip():
        raise ValueError("Provide a non-empty SELECT query.")

    masked_query = list(query)
    quote = None
    index = 0
    while index < len(query):
        character = query[index]
        if quote:
            masked_query[index] = " "
            if character == "\\" and quote != "`" and index + 1 < len(query):
                masked_query[index + 1] = " "
                index += 2
                continue
            if character == quote:
                if index + 1 < len(query) and query[index + 1] == quote:
                    masked_query[index + 1] = " "
                    index += 2
                    continue
                quote = None
        elif character in ("'", '"', "`"):
            quote = character
            masked_query[index] = " "
        elif query.startswith(("--", "/*"), index) or character == "#":
            raise ValueError("SQL comments are not allowed in SELECT queries.")
        elif character == ";":
            if query[index + 1 :].strip():
                raise ValueError("Only one SELECT statement is allowed.")
            masked_query[index] = " "
        index += 1

    if quote:
        raise ValueError("The SELECT query contains an unterminated quoted value.")

    normalized_query = "".join(masked_query).strip()
    if not re.match(r"SELECT\b", normalized_query, re.IGNORECASE):
        raise ValueError("Only SELECT queries are allowed.")
    if _FORBIDDEN_SELECT_PATTERN.search(normalized_query):
        raise ValueError(
            "SELECT queries cannot write data, lock rows, or use session variables."
        )

    return query.strip().removesuffix(";").rstrip()


def _get_inspector() -> Inspector:
    try:
        return inspect(get_database_engine())
    except DatabaseConfigurationError as error:
        raise RuntimeError(
            "MySQL is not configured. Set DATABASE_URL in backend/.env."
        ) from error
    except SQLAlchemyError as error:
        raise RuntimeError(
            "Could not connect to the configured MySQL database."
        ) from error


@mcp.tool()
def list_tables() -> list[str]:
    """List tables in the configured project database."""
    try:
        return _get_inspector().get_table_names()
    except SQLAlchemyError as error:
        raise RuntimeError("Could not list database tables.") from error


@mcp.tool()
def describe_table(table_name: str) -> str:
    """Return column names, types, nullability, and primary keys for a table."""
    _validate_table_name(table_name)
    try:
        inspector = _get_inspector()
        if table_name not in inspector.get_table_names():
            raise ValueError(f"Unknown table: {table_name}")

        primary_key_columns = set(
            inspector.get_pk_constraint(table_name).get("constrained_columns") or []
        )
        columns = [
            {
                "name": column["name"],
                "type": str(column["type"]),
                "nullable": column["nullable"],
                "primary_key": column["name"] in primary_key_columns,
            }
            for column in inspector.get_columns(table_name)
        ]
        return json.dumps(columns, ensure_ascii=False)
    except ValueError:
        raise
    except SQLAlchemyError as error:
        raise RuntimeError(f"Could not describe table {table_name}.") from error


@mcp.tool()
def read_table(table_name: str, limit: int = 100) -> str:
    """Read rows from one table. Limits must be between 1 and 500."""
    _validate_table_name(table_name)
    if (
        isinstance(limit, bool)
        or not isinstance(limit, int)
        or not 1 <= limit <= MAX_READ_LIMIT
    ):
        raise ValueError(f"Limit must be between 1 and {MAX_READ_LIMIT}.")

    try:
        engine = get_database_engine()
        inspector = _get_inspector()
        if table_name not in inspector.get_table_names():
            raise ValueError(f"Unknown table: {table_name}")
        quoted_table_name = engine.dialect.identifier_preparer.quote(table_name)

        with engine.connect() as connection:
            rows = connection.execute(
                text(f"SELECT * FROM {quoted_table_name} LIMIT :limit"),
                {"limit": limit},
            ).mappings()
            return json.dumps(
                [dict(row) for row in rows],
                ensure_ascii=False,
                default=str,
            )
    except DatabaseConfigurationError as error:
        raise RuntimeError(
            "MySQL is not configured. Set DATABASE_URL in backend/.env."
        ) from error
    except ValueError:
        raise
    except SQLAlchemyError as error:
        raise RuntimeError(f"Could not read table {table_name}.") from error


@mcp.tool()
def execute_query(query: str) -> str:
    """Execute one read-only SELECT query and return at most 500 rows."""
    validated_query = _validate_select_query(query)
    try:
        engine = get_database_engine()
        with engine.connect() as connection:
            result = connection.execute(text(validated_query)).mappings()
            rows = result.fetchmany(MAX_READ_LIMIT + 1)

        return json.dumps(
            {
                "rows": [dict(row) for row in rows[:MAX_READ_LIMIT]],
                "truncated": len(rows) > MAX_READ_LIMIT,
            },
            ensure_ascii=False,
            default=str,
        )
    except DatabaseConfigurationError as error:
        raise RuntimeError(
            "MySQL is not configured. Set DATABASE_URL in backend/.env."
        ) from error
    except SQLAlchemyError as error:
        raise RuntimeError("Could not execute the SELECT query.") from error


if __name__ == "__main__":
    mcp.run()
