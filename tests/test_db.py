"""Tests for the two rules of the Redshift wrapper: SELECT only, and company scope from the shop config.
No test touches Redshift: the runner is replaced by a recorder.

Run from growth-agent-runtime/:  .venv/bin/python -m unittest discover -s tests -v
"""
import unittest

from core.db import Redshift, ScopeError, SqlRejected, render, validate_select
from core.queries import QUERIES
from core.shop import Shop

SHOP = Shop(slug="test-shop", name="Test", company_id=111, business_id=222, timezone="UTC")


class Recorder:
    def __init__(self, output="n\tk\n3\t3\n"):
        self.calls, self.output = [], output

    def __call__(self, sql, database):
        self.calls.append((sql, database))
        if isinstance(self.output, list):
            return self.output.pop(0)
        return self.output


class SelectOnly(unittest.TestCase):
    def test_select_and_with_pass(self):
        validate_select("SELECT a FROM t WHERE company_id = 1")
        validate_select("  select a from t;  ")
        validate_select("WITH x AS (SELECT 1 AS a) SELECT a FROM x")

    def test_other_statements_are_refused(self):
        for sql in [
            "DELETE FROM t", "UPDATE t SET a = 1", "INSERT INTO t VALUES (1)", "DROP TABLE t",
            "CREATE TABLE t (a int)", "TRUNCATE t", "ALTER TABLE t ADD COLUMN b int", "GRANT ALL ON t TO PUBLIC",
            "UNLOAD ('select 1') TO 's3://x'", "COPY t FROM 's3://x'", "CALL proc()", "SET search_path TO x",
            "SHOW TABLES", "EXPLAIN SELECT 1", "", "   ", None,
        ]:
            with self.assertRaises(SqlRejected, msg=sql):
                validate_select(sql)

    def test_multiple_statements_are_refused(self):
        for sql in ["SELECT 1; SELECT 2", "SELECT 1; DROP TABLE t", "SELECT 1;;"]:
            with self.assertRaises(SqlRejected, msg=sql):
                validate_select(sql)

    def test_write_hidden_inside_a_select_is_refused(self):
        for sql in [
            "SELECT * INTO new_table FROM t",
            "WITH x AS (SELECT 1) DELETE FROM t",
            "WITH x AS (SELECT 1) INSERT INTO t SELECT * FROM x",
            "SELECT 1 -- ; DROP TABLE t",
            "SELECT 1 /* x */",
            "SELECT 'abc",
        ]:
            with self.assertRaises(SqlRejected, msg=sql):
                validate_select(sql)

    def test_words_inside_strings_and_longer_names_are_fine(self):
        validate_select("SELECT update_time, 'delete; drop' AS label FROM t")
        validate_select("SELECT is_deleted, created_at FROM t")

    def test_wrapper_refuses_before_sending(self):
        rec = Recorder()
        db = Redshift(SHOP, runner=rec)
        with self.assertRaises(SqlRejected):
            db.query("DELETE FROM t WHERE company_id = {company_id}")
        with self.assertRaises(SqlRejected):
            db.query("SELECT 1 FROM t WHERE company_id = {company_id}; SELECT 2")
        self.assertEqual(rec.calls, [])


class CompanyScope(unittest.TestCase):
    def test_scope_comes_from_the_shop(self):
        rec = Recorder()
        Redshift(SHOP, runner=rec).query("SELECT a FROM t WHERE company_id = {company_id} AND business_id = {business_id}")
        self.assertEqual(rec.calls[0][0], "SELECT a FROM t WHERE company_id = 111 AND business_id = 222")

    def test_caller_cannot_pass_the_scope(self):
        for key in ("company_id", "business_id"):
            with self.assertRaises(ScopeError):
                render("SELECT a FROM t WHERE company_id = {company_id}", SHOP, {key: 999})

    def test_unscoped_query_is_refused(self):
        rec = Recorder()
        with self.assertRaises(ScopeError):
            Redshift(SHOP, runner=rec).query("SELECT a FROM t")
        self.assertEqual(rec.calls, [])

    def test_hard_coded_id_is_refused(self):
        for sql in [
            "SELECT a FROM t WHERE company_id = 999",
            "SELECT a FROM t WHERE company_id = {company_id} OR company_id = 999",
            "SELECT a FROM t WHERE business_id IN (999, {business_id})",
            "SELECT a FROM t WHERE organization_id = '999' AND company_id = {company_id}",
        ]:
            with self.assertRaises(ScopeError, msg=sql):
                render(sql, SHOP)

    def test_other_parameters_must_be_integers(self):
        tpl = "SELECT a FROM t WHERE company_id = {company_id} AND id > {after}"
        self.assertTrue(render(tpl, SHOP, {"after": 5}).endswith("id > 5"))
        for bad in ("5", "5 OR 1=1", 5.0, True, None):
            with self.assertRaises(ScopeError, msg=repr(bad)):
                render(tpl, SHOP, {"after": bad})
        with self.assertRaises(ScopeError):
            render(tpl, SHOP)  # no value for {after}

    def test_paging_keeps_the_scope(self):
        rec = Recorder(output=["id\n1\n2\n", "id\n3\n"])
        pages = list(Redshift(SHOP, runner=rec).pages("SELECT id FROM t WHERE company_id = {company_id}", "id", 2))
        self.assertEqual([len(p.rows) for p in pages], [2, 1])
        for sql, _ in rec.calls:
            self.assertIn("company_id = 111", sql)
        self.assertIn("q.id > 2 ", rec.calls[1][0])
        with self.assertRaises(ScopeError):
            list(Redshift(SHOP, runner=rec).pages("SELECT id FROM t WHERE company_id = {company_id}", "id; drop", 2))

    def test_every_snapshot_query_is_scoped_and_select_only(self):
        self.assertGreater(len(QUERIES), 20)
        for q in QUERIES:
            sql = render(q.sql, SHOP)
            validate_select(sql)
            self.assertTrue("111" in sql or "222" in sql, q.name)
            self.assertNotIn("114938", q.sql, q.name)


if __name__ == "__main__":
    unittest.main()
