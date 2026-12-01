-- Transactions and isolation levels: experiments run on 2026-12-01
-- holdings had 200 rows before each experiment. Clean up afterwards with:
--   DELETE FROM holdings WHERE custodian = 'Test';
--
-- These are interactive experiments, not a script to run top to bottom.
-- Experiments 3 and 4 need two psql sessions (A and B):
--   docker exec -it docpg psql -U postgres -d docpipeline


-- Experiment 1: ROLLBACK undoes everything in the transaction
-- Session A: COUNT 200 -> BEGIN + INSERT -> COUNT 201 -> ROLLBACK -> COUNT 200
SELECT COUNT(*) FROM holdings;
BEGIN;
INSERT INTO holdings VALUES ('Test', 'US0378331005', 1, 1, 'USD');
SELECT COUNT(*) FROM holdings;
ROLLBACK;
SELECT COUNT(*) FROM holdings;


-- Experiment 2: one failed statement aborts the whole transaction (atomicity)
-- After the second INSERT fails, every later statement is rejected with
--   ERROR: current transaction is aborted, commands ignored until end of transaction block
-- and COMMIT answers ROLLBACK: the first (valid) INSERT is undone too. COUNT stays 200.
BEGIN;
INSERT INTO holdings VALUES ('Test', 'US0378331005', 1, 1, 'USD');
INSERT INTO holdings VALUES ('Test', 'US0378331005', 1, 'abc', 'USD');
INSERT INTO holdings VALUES ('Test', 'US0378331005', 1, 1, 'USD');
COMMIT;
SELECT COUNT(*) FROM holdings;
-- Takeaway for the loader: wrap one report in one transaction, so a failure at row 50
-- leaves nothing behind and a re-run does not duplicate rows 1-49.


-- Experiment 3: uncommitted changes are invisible to other sessions (Read Committed)
-- A: BEGIN;
-- A: INSERT INTO holdings VALUES ('Test', 'US0378331005', 1, 1, 'USD');
-- A: SELECT COUNT(*) FROM holdings;   -- 201 (A sees its own change)
-- B: SELECT COUNT(*) FROM holdings;   -- 200 (not committed yet)
-- A: COMMIT;
-- B: SELECT COUNT(*) FROM holdings;   -- 201


-- Experiment 4: Read Committed vs Repeatable Read inside a transaction in session B
-- (A runs a single INSERT with autocommit in the middle)
--
-- 4-1 Read Committed (default): each query sees data committed before that query
-- B: BEGIN;
-- B: SELECT COUNT(*) FROM holdings;   -- 200
-- A: INSERT INTO holdings VALUES ('Test', 'US0378331005', 1, 1, 'USD');
-- B: SELECT COUNT(*) FROM holdings;   -- 201 (non-repeatable read)
-- B: COMMIT;
--
-- 4-2 Repeatable Read: the transaction keeps the snapshot taken at its first query
-- B: BEGIN ISOLATION LEVEL REPEATABLE READ;
-- B: SELECT COUNT(*) FROM holdings;   -- 200
-- A: INSERT INTO holdings VALUES ('Test', 'US0378331005', 1, 1, 'USD');
-- B: SELECT COUNT(*) FROM holdings;   -- 200 (same snapshot)
-- B: COMMIT;
-- B: SELECT COUNT(*) FROM holdings;   -- 201
--
-- Use Repeatable Read when one report is built from several queries
-- (per-custodian totals and the grand total must come from the same snapshot).
-- Serializable additionally fails one of two conflicting concurrent writes; see Module 4.
