\set ON_ERROR_STOP on

SELECT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'amm_app') AS role_exists \gset
\if :role_exists
    \echo Reusing existing role amm_app
\else
    BEGIN;
    CREATE ROLE amm_app LOGIN;
    \echo Choose a password for the application role amm_app.
    \password amm_app
    COMMIT;
\endif

SELECT EXISTS (SELECT 1 FROM pg_database WHERE datname = 'amm_lab') AS database_exists \gset
\if :database_exists
    \echo Reusing existing database amm_lab
\else
    CREATE DATABASE amm_lab OWNER amm_app;
\endif

SELECT datname AS database, pg_get_userbyid(datdba) AS owner
FROM pg_database
WHERE datname = 'amm_lab';
