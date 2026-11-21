from sqlalchemy import text
from app.db.session import engine

with engine.connect() as db:
    query = text("""
        SELECT column_name, data_type
        FROM information_schema.columns
        WHERE table_schema = 'audit'
        AND table_name = 'audit_logs'
        ORDER BY ordinal_position
    """)

    rows = db.execute(query)

    for row in rows:
        print(row.column_name, "|", row.data_type)
