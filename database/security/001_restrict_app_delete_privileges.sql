-- SK-GOV360 Database ACL Security
-- Purpose: Restrict application role DELETE privileges.
-- Target database: sk_gov360
-- Execution: PostgreSQL superuser (postgres) only.
-- Safe to re-run.

BEGIN;

-- 1. Safety checks
DO $$
BEGIN
    IF current_database() <> 'sk_gov360' THEN
        RAISE EXCEPTION 'Wrong database. Expected sk_gov360.';
    END IF;

    IF current_user <> 'postgres' THEN
        RAISE EXCEPTION 'Run this script as postgres.';
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_roles
        WHERE rolname = 'postgres' AND rolsuper = TRUE
    ) THEN
        RAISE EXCEPTION 'postgres superuser role not verified.';
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_roles
        WHERE rolname = 'sk_gov360_app'
    ) THEN
        RAISE EXCEPTION 'Role sk_gov360_app does not exist.';
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_roles
        WHERE rolname = 'sk_gov360_migrator'
    ) THEN
        RAISE EXCEPTION 'Role sk_gov360_migrator does not exist.';
    END IF;
END;
$$;


-- 2. Existing Audit table:
-- Application must have SELECT and INSERT only.

REVOKE UPDATE, DELETE
ON TABLE audit.audit_logs
FROM sk_gov360_app;


-- 3. Existing Core tables:
-- Remove DELETE from protected tables.
-- Keep DELETE on login_rate_limits and role_permissions.

REVOKE DELETE ON TABLE
    core.permissions,
    core.roles,
    core.token_revocations,
    core.user_roles,
    core.users
FROM sk_gov360_app;


-- 4. Future Audit tables created by postgres.

ALTER DEFAULT PRIVILEGES
FOR ROLE postgres
IN SCHEMA audit
REVOKE UPDATE, DELETE ON TABLES
FROM sk_gov360_app;


-- 5. Future Audit tables created by migrator.

ALTER DEFAULT PRIVILEGES
FOR ROLE sk_gov360_migrator
IN SCHEMA audit
REVOKE UPDATE, DELETE ON TABLES
FROM sk_gov360_app;


-- 6. Future Core tables created by postgres.

ALTER DEFAULT PRIVILEGES
FOR ROLE postgres
IN SCHEMA core
REVOKE DELETE ON TABLES
FROM sk_gov360_app;


-- 7. Future Core tables created by migrator.

ALTER DEFAULT PRIVILEGES
FOR ROLE sk_gov360_migrator
IN SCHEMA core
REVOKE DELETE ON TABLES
FROM sk_gov360_app;


COMMIT;

-- End of SK-GOV360 Database ACL Security Script.
