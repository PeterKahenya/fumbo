-- Fumbo's database roles and schemas (architecture §4.1).
--
-- Development: Compose runs this once, as the postgres superuser, when the
--   database volume is new (docker-entrypoint-initdb.d).
-- Tests: pytest-postgresql loads it into its template database.
-- Kubernetes: mirrored by the database bootstrap, with passwords from secrets.
--
-- The passwords below are for local development only.
-- Grants on management tables are not here: the service's migrations make them.

-- Roles -------------------------------------------------------------------------------------

CREATE ROLE fumbo_owner   LOGIN PASSWORD 'fumbo_owner';    -- owns management; runs migrations
CREATE ROLE fumbo_service LOGIN PASSWORD 'fumbo_service';  -- the service
CREATE ROLE fumbo_reader  LOGIN PASSWORD 'fumbo_reader';   -- read-only access to extracted data
CREATE ROLE fumbo_agent   LOGIN PASSWORD 'fumbo_agent';    -- the agent worker

-- Schemas -----------------------------------------------------------------------------------

CREATE SCHEMA management   AUTHORIZATION fumbo_owner;
CREATE SCHEMA data         AUTHORIZATION fumbo_agent;
CREATE SCHEMA data_archive AUTHORIZATION fumbo_agent;
CREATE SCHEMA langgraph    AUTHORIZATION fumbo_agent;

GRANT USAGE ON SCHEMA management TO fumbo_service, fumbo_agent;

-- The reader --------------------------------------------------------------------------------
-- Every table the agent creates in `data` is readable through the reader with no extra step.
-- Its sessions are read-only by default and have an empty search_path, so every table must
-- be named data.<table>. Its grants alone already stop it writing.

GRANT USAGE ON SCHEMA data TO fumbo_reader;
ALTER DEFAULT PRIVILEGES FOR ROLE fumbo_agent IN SCHEMA data GRANT SELECT ON TABLES TO fumbo_reader;
ALTER ROLE fumbo_reader SET default_transaction_read_only = on;
ALTER ROLE fumbo_reader SET search_path = '';

-- Built-in functions that run SQL passed as text or dump whole tables, and the statistics
-- views that expose sample values. This backs up the SQL check (architecture §6.3).

DO $$
DECLARE
    fn regprocedure;
BEGIN
    FOR fn IN
        SELECT p.oid::regprocedure
        FROM pg_proc AS p
        WHERE p.pronamespace = 'pg_catalog'::regnamespace
          AND p.proname = ANY (ARRAY[
              'query_to_xml', 'query_to_xmlschema', 'query_to_xml_and_xmlschema',
              'table_to_xml', 'table_to_xmlschema', 'table_to_xml_and_xmlschema',
              'schema_to_xml', 'schema_to_xmlschema', 'schema_to_xml_and_xmlschema',
              'database_to_xml', 'database_to_xmlschema', 'database_to_xml_and_xmlschema',
              'cursor_to_xml', 'cursor_to_xmlschema',
              'ts_stat'
          ])
    LOOP
        EXECUTE format('REVOKE EXECUTE ON FUNCTION %s FROM PUBLIC', fn);
    END LOOP;
END
$$;

REVOKE SELECT ON pg_catalog.pg_stats, pg_catalog.pg_stats_ext, pg_catalog.pg_stats_ext_exprs
    FROM PUBLIC;
