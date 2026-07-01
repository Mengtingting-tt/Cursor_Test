from backend.app.core.database import get_connection
from backend.app.schemas import SchemaResponse, SchemaTableColumn, SchemaTableItem


def get_database_schema() -> SchemaResponse:
    connection = get_connection()
    tables_cursor = connection.execute(
        """
        SELECT name
        FROM sqlite_master
        WHERE type = 'table'
          AND name NOT LIKE 'sqlite_%'
        ORDER BY name
        """
    )
    tables: list[SchemaTableItem] = []
    for table_row in tables_cursor.fetchall():
        table_name = table_row[0]
        columns_cursor = connection.execute(f"PRAGMA table_info('{table_name}')")
        columns = [
            SchemaTableColumn(
                name=col[1],
                type=col[2],
                notnull=bool(col[3]),
                default_value=col[4],
                primary_key=bool(col[5]),
            )
            for col in columns_cursor.fetchall()
        ]
        tables.append(SchemaTableItem(name=table_name, columns=columns))
    return SchemaResponse(tables=tables)
