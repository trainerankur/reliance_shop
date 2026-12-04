from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.database import (
    DatabaseConfigurationError,
    ProductStorageError,
    get_database_engine,
)
from app.models import Product


_PRODUCT_COLUMNS = """
    id, name, category, price, stock_quantity, active
"""


def _query_products(statement: str, parameters: dict) -> list[Product]:
    try:
        with get_database_engine().connect() as connection:
            rows = connection.execute(text(statement), parameters).mappings()
            return [Product(**row) for row in rows]
    except DatabaseConfigurationError:
        raise
    except SQLAlchemyError as error:
        raise ProductStorageError(
            "Unable to read product data from the database."
        ) from error


def list_products(search: str | None = None) -> list[Product]:
    statement = f"SELECT {_PRODUCT_COLUMNS} FROM products WHERE active = :active"
    parameters = {"active": True}
    if search:
        term = search.strip().casefold()
        statement += " AND LOWER(name) LIKE :search"
        parameters["search"] = f"%{term}%"
    return _query_products(statement, parameters)


def get_product(product_id: int) -> Product | None:
    products = _query_products(
        f"SELECT {_PRODUCT_COLUMNS} FROM products WHERE id = :product_id",
        {"product_id": product_id},
    )
    return products[0] if products else None


def update_product_stock(
    product_id: int, stock_quantity: int
) -> Product | None:
    try:
        with get_database_engine().begin() as connection:
            connection.execute(
                text(
                    "UPDATE products SET stock_quantity = :stock_quantity "
                    "WHERE id = :product_id"
                ),
                {"stock_quantity": stock_quantity, "product_id": product_id},
            )
            row = (
                connection.execute(
                    text(
                        f"SELECT {_PRODUCT_COLUMNS} FROM products "
                        "WHERE id = :product_id"
                    ),
                    {"product_id": product_id},
                )
                .mappings()
                .first()
            )
            return Product(**row) if row is not None else None
    except DatabaseConfigurationError:
        raise
    except SQLAlchemyError as error:
        raise ProductStorageError(
            "Unable to update product stock in the database."
        ) from error


def list_low_stock_products(threshold: int = 5) -> list[Product]:
    return _query_products(
        f"SELECT {_PRODUCT_COLUMNS} FROM products "
        "WHERE active = :active AND stock_quantity <= :threshold",
        {"active": True, "threshold": threshold},
    )
