-- Run ONLY against the dedicated Render database sk_gov360_staging.
-- Connect as the Render database owner (sk_gov360_owner).
-- This creates the least-privilege application login required by migrations.
-- Set its password interactively in psql with: \\password sk_gov360_app
DO $$
BEGIN
    IF current_database() <> 'sk_gov360_staging' THEN
        RAISE EXCEPTION 'Refusing role bootstrap outside sk_gov360_staging';
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'sk_gov360_app') THEN
        EXECUTE 'CREATE ROLE sk_gov360_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT';
    END IF;
END
$$;
