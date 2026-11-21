from sqlalchemy import select
from app.db.session import SessionLocal
from app.models import AuditLog

db = SessionLocal()

try:
    logs = db.execute(
        select(AuditLog)
        .order_by(AuditLog.created_at.desc())
        .limit(10)
    ).scalars().all()

    print("===== LATEST AUDIT LOGS =====")

    if not logs:
        print("No audit records found.")
    else:
        for log in logs:
            print(
                "ID:", log.id,
                "| User:", log.user_id,
                "| Action:", log.action,
                "| Module:", log.module,
                "| Time:", log.created_at
            )
finally:
    db.close()
