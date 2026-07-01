from pathlib import Path
import sqlite3

from backend.app.core.config import get_settings


_connection: sqlite3.Connection | None = None


def get_database_path() -> Path:
    settings = get_settings()
    return Path(settings.sqlite_path)


def init_database() -> None:
    global _connection

    db_path = get_database_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)

    _connection = sqlite3.connect(db_path.as_posix(), check_same_thread=False)
    _connection.row_factory = sqlite3.Row

    cursor = _connection.cursor()
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS app_meta (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )
        """
    )
    cursor.execute(
        """
        INSERT OR REPLACE INTO app_meta (key, value)
        VALUES ('database_status', 'ready')
        """
    )
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS sessions (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (session_id) REFERENCES sessions (id)
        )
        """
    )
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS query_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            question TEXT NOT NULL,
            sql_text TEXT,
            answer_text TEXT,
            chart_type TEXT,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (session_id) REFERENCES sessions (id)
        )
        """
    )
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS sample_sales (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sale_date TEXT NOT NULL,
            region TEXT NOT NULL,
            product TEXT NOT NULL,
            amount REAL NOT NULL,
            quantity INTEGER NOT NULL
        )
        """
    )
    cursor.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_sample_sales_sale_date
        ON sample_sales (sale_date)
        """
    )
    cursor.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_sample_sales_region
        ON sample_sales (region)
        """
    )
    cursor.execute(
        """
        CREATE INDEX IF NOT EXISTS idx_sample_sales_product
        ON sample_sales (product)
        """
    )
    cursor.execute("SELECT COUNT(*) FROM sample_sales")
    count = cursor.fetchone()[0]
    if count < 120:
        cursor.execute("DELETE FROM sample_sales")
        sample_rows: list[tuple[str, str, str, float, int]] = []
        regions = ["华东", "华南", "华北", "西南"]
        products = ["A产品", "B产品", "C产品", "D产品"]
        base_amounts = [12000.0, 15000.0, 9800.0, 18300.0, 11200.0, 20100.0, 7600.0, 13400.0]
        for day in range(1, 31):
            date = f"2026-06-{day:02d}"
            for index, product in enumerate(products):
                region = regions[(day + index) % len(regions)]
                amount = base_amounts[(day + index) % len(base_amounts)] + day * 180 + index * 260
                quantity = 10 + (day * 3 + index * 5) % 30
                sample_rows.append((date, region, product, float(amount), quantity))
        cursor.executemany(
            """
            INSERT INTO sample_sales (sale_date, region, product, amount, quantity)
            VALUES (?, ?, ?, ?, ?)
            """,
            sample_rows,
        )
    _connection.commit()


def get_connection() -> sqlite3.Connection:
    global _connection

    if _connection is None:
        init_database()

    assert _connection is not None
    return _connection
