import json
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from openpyxl import load_workbook


ROOT = Path(__file__).resolve().parents[1]
INPUT_DIRECTORY = ROOT / "input"
OUTPUT_FILE = ROOT / "database" / "setup.sql"
DATABASE_NAME = "reliance_store_operations"
PRODUCTS = [
    (101, "4K Smart Television", "Televisions", Decimal("42999.00"), 12, 1),
    (102, "Wireless Headphones", "Audio", Decimal("2499.00"), 4, 1),
    (103, "Front Load Washing Machine", "Appliances", Decimal("31990.00"), 0, 1),
    (104, "Android Smartphone", "Mobiles", Decimal("18999.00"), 25, 1),
]
NULL_TOKENS = {"", "-", "n/a", "na", "null"}


def quote_identifier(identifier: str) -> str:
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", identifier):
        raise ValueError(f"Invalid SQL identifier: {identifier!r}")
    return f"`{identifier}`"


def quote_string(value: str) -> str:
    encoded = value.encode("utf-8").hex()
    return f"CONVERT(0x{encoded} USING utf8mb4)"


def normalize_column_name(header: str) -> str:
    normalized = re.sub(r"[^a-z0-9]+", "_", header.casefold()).strip("_")
    if not normalized:
        raise ValueError(f"Cannot create a column name from header {header!r}")
    return normalized


def normalize_year(value: object, workbook_name: str, row_number: int) -> int:
    if isinstance(value, (datetime, date)):
        return value.year
    try:
        year = int(value)
    except (TypeError, ValueError) as error:
        raise ValueError(
            f"{workbook_name}, row {row_number}: Year must be a date or integer."
        ) from error
    if year < 1900 or year > 2200:
        raise ValueError(
            f"{workbook_name}, row {row_number}: Year is outside the expected range."
        )
    return year


def normalize_rank(value: object, workbook_name: str, row_number: int) -> str:
    if value is None:
        raise ValueError(f"{workbook_name}, row {row_number}: Rank cannot be empty.")
    rank = str(value).strip()
    if not rank or len(rank) > 32:
        raise ValueError(
            f"{workbook_name}, row {row_number}: Rank must be a non-empty label."
        )
    return rank


def sql_value(value: object, column_name: str, workbook_name: str, row_number: int) -> str:
    if column_name == "country":
        if value is None:
            raise ValueError(
                f"{workbook_name}, row {row_number}: Country cannot be empty."
            )
        country = str(value).strip()
        if not country:
            raise ValueError(
                f"{workbook_name}, row {row_number}: Country cannot be empty."
            )
        return quote_string(country)
    if column_name == "year":
        return str(normalize_year(value, workbook_name, row_number))
    if column_name == "rank":
        return quote_string(normalize_rank(value, workbook_name, row_number))
    if value is None:
        return "NULL"

    text_value = str(value).strip()
    if text_value.casefold() in NULL_TOKENS:
        return "NULL"
    try:
        number = Decimal(text_value)
    except InvalidOperation as error:
        raise ValueError(
            f"{workbook_name}, row {row_number}: "
            f"Column {column_name!r} contains a non-numeric value."
        ) from error
    return format(number, "f")


def create_table_statement(table_name: str, columns: list[str]) -> str:
    definitions = []
    for column in columns:
        quoted = quote_identifier(column)
        if column == "country":
            definitions.append(f"  {quoted} VARCHAR(128) NOT NULL")
        elif column == "year":
            definitions.append(f"  {quoted} SMALLINT UNSIGNED NOT NULL")
        elif column == "rank":
            definitions.append(f"  {quoted} VARCHAR(32) NOT NULL")
        else:
            definitions.append(f"  {quoted} DECIMAL(8, 3) NULL")

    definitions.append("  PRIMARY KEY (`country`, `year`)")
    return (
        f"CREATE TABLE IF NOT EXISTS {quote_identifier(table_name)} (\n"
        + ",\n".join(definitions)
        + "\n) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;"
    )


def insert_statements(
    table_name: str,
    columns: list[str],
    rows: list[tuple[str, ...]],
    batch_size: int = 250,
) -> list[str]:
    column_list = ", ".join(quote_identifier(column) for column in columns)
    statements = []
    for start in range(0, len(rows), batch_size):
        batch = rows[start : start + batch_size]
        values = ",\n".join(f"  ({', '.join(row)})" for row in batch)
        statements.append(
            f"INSERT INTO {quote_identifier(table_name)} ({column_list}) VALUES\n"
            f"{values};"
        )
    return statements


def workbook_table_statements(
    workbook_name: str, table_name: str
) -> tuple[str, list[str]]:
    workbook_path = INPUT_DIRECTORY / workbook_name
    if not workbook_path.is_file():
        raise FileNotFoundError(f"Mapped workbook does not exist: {workbook_path}")

    workbook = load_workbook(workbook_path, read_only=True, data_only=True)
    try:
        worksheet = workbook.active
        rows = worksheet.iter_rows(values_only=True)
        headers = next(rows, None)
        if headers is None:
            raise ValueError(f"{workbook_name} has no header row.")

        source_columns = []
        columns = []
        for index, header in enumerate(headers):
            if header is None or not str(header).strip():
                source_columns.append(None)
                continue
            column_name = normalize_column_name(str(header))
            source_columns.append(index)
            columns.append(column_name)

        if len(columns) != len(set(columns)):
            raise ValueError(f"{workbook_name} has duplicate normalized headers.")
        if not {"country", "year", "rank", "total"}.issubset(columns):
            raise ValueError(
                f"{workbook_name} must contain Country, Year, Rank, and Total columns."
            )

        data_rows = []
        seen_keys = set()
        for row_number, row in enumerate(rows, start=2):
            if not any(value is not None and value != "" for value in row):
                continue

            selected_values = []
            for index, value in enumerate(row):
                if index >= len(source_columns) or source_columns[index] is None:
                    if value is not None and value != "":
                        raise ValueError(
                            f"{workbook_name}, row {row_number}: "
                            "Data appears under a blank header."
                        )
                    continue
                selected_values.append(value)

            if len(selected_values) != len(columns):
                raise ValueError(
                    f"{workbook_name}, row {row_number}: Column count does not match headers."
                )
            values_by_column = dict(zip(columns, selected_values))
            country = str(values_by_column["country"]).strip()
            year = normalize_year(values_by_column["year"], workbook_name, row_number)
            key = (country.casefold(), year)
            if key in seen_keys:
                raise ValueError(
                    f"{workbook_name}, row {row_number}: duplicate Country/Year key."
                )
            seen_keys.add(key)

            data_rows.append(
                tuple(
                    sql_value(values_by_column[column], column, workbook_name, row_number)
                    for column in columns
                )
            )

        return (
            create_table_statement(table_name, columns),
            insert_statements(table_name, columns, data_rows),
        )
    finally:
        workbook.close()


def product_table_statements() -> list[str]:
    create_table = """\
CREATE TABLE IF NOT EXISTS `products` (
  `id` INT NOT NULL,
  `name` VARCHAR(255) NOT NULL,
  `category` VARCHAR(100) NOT NULL,
  `price` DECIMAL(10, 2) NOT NULL,
  `stock_quantity` INT UNSIGNED NOT NULL,
  `active` BOOLEAN NOT NULL DEFAULT TRUE,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;"""
    insert_rows = [
        tuple(
            str(value) if isinstance(value, (int, Decimal)) else quote_string(str(value))
            for value in product
        )
        for product in PRODUCTS
    ]
    return [create_table, *insert_statements("products", [
        "id", "name", "category", "price", "stock_quantity", "active"
    ], insert_rows)]


def generate_setup_sql() -> str:
    metadata_path = INPUT_DIRECTORY / "metadata.json"
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    mappings = metadata.get("mappings")
    if not isinstance(mappings, dict) or not mappings:
        raise ValueError("input/metadata.json must contain a non-empty mappings object.")

    table_statements = [
        f"CREATE DATABASE IF NOT EXISTS {quote_identifier(DATABASE_NAME)} "
        "CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;",
        f"USE {quote_identifier(DATABASE_NAME)};",
    ]
    data_statements = []
    product_statements = product_table_statements()
    table_statements.append(product_statements[0])
    data_statements.extend(product_statements[1:])

    for workbook_name, table_name in mappings.items():
        if Path(workbook_name).name != workbook_name or not workbook_name.endswith(".xlsx"):
            raise ValueError(f"Invalid workbook mapping: {workbook_name!r}")
        quote_identifier(table_name)
        create_table, inserts = workbook_table_statements(workbook_name, table_name)
        table_statements.append(create_table)
        data_statements.extend(inserts)

    return (
        "-- Generated by database/generate_setup_sql.py; do not edit by hand.\n"
        "-- This script creates tables and inserts data. It does not drop or update rows.\n"
        + "\n\n".join(table_statements)
        + "\n\nSTART TRANSACTION;\n\n"
        + "\n\n".join(data_statements)
        + "\n\nCOMMIT;"
        + "\n"
    )


if __name__ == "__main__":
    OUTPUT_FILE.write_text(generate_setup_sql(), encoding="utf-8")
    print(f"Wrote {OUTPUT_FILE}")
