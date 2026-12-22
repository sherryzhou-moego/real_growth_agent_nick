"""The only path to Redshift.

Three rules are enforced here, in code:
1. Every statement goes through `tools/rsq.sh` (database user is read-only).
2. Only one `SELECT` statement is let through. Anything else is refused before it leaves the machine.
3. The company scope comes from the shop config. A query template must use `{company_id}` or
   `{business_id}`; the caller cannot pass a value for either and cannot hard-code one.
"""
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

from core.shop import ROOT, Shop

RSQ = ROOT.parent / "tools" / "rsq.sh"
DEFAULT_DATABASE = "dbt_dw"
MIN_KEY = -(2 ** 63)


class SqlRejected(ValueError):
    """The statement is not a single SELECT."""


class ScopeError(ValueError):
    """The query is not scoped to the shop by the wrapper."""


class RedshiftError(RuntimeError):
    """The query was sent and failed."""


FORBIDDEN_WORDS = {
    "insert", "update", "delete", "merge", "drop", "create", "alter", "truncate", "grant", "revoke",
    "copy", "unload", "call", "execute", "prepare", "deallocate", "vacuum", "lock", "begin", "commit",
    "rollback", "into", "refresh", "cancel", "declare", "fetch",
}
SCOPE_KEYS = ("company_id", "business_id")
_PLACEHOLDER = re.compile(r"\{(\w+)\}")
_HARDCODED_SCOPE = re.compile(r"\b(company_id|business_id|organization_id)\b\s*(=|<>|!=|\bin\b)\s*\(?\s*'?\s*\d", re.I)
_IDENTIFIER = re.compile(r"^[a-z_][a-z0-9_]*$")


def _mask_quoted(sql: str) -> str:
    """Blank out string literals and quoted identifiers so their content is not read as SQL."""
    out, i, n = [], 0, len(sql)
    while i < n:
        ch = sql[i]
        if ch in ("'", '"'):
            j = i + 1
            while True:
                j = sql.find(ch, j)
                if j == -1:
                    raise SqlRejected("unterminated quote")
                if sql[j:j + 2] == ch * 2:
                    j += 2
                    continue
                break
            out.append(ch + ch)
            i = j + 1
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def validate_select(sql: str) -> None:
    """Raise SqlRejected unless `sql` is exactly one SELECT statement."""
    if not isinstance(sql, str) or not sql.strip():
        raise SqlRejected("empty statement")
    if "\\" in sql:
        raise SqlRejected("backslashes are not allowed")
    masked = _mask_quoted(sql)
    if "--" in masked or "/*" in masked or "$$" in masked:
        raise SqlRejected("comments and dollar quotes are not allowed")
    body = masked.strip()
    if body.endswith(";"):
        body = body[:-1]
    if ";" in body:
        raise SqlRejected("only one statement is allowed")
    words = re.findall(r"[a-z_][a-z0-9_$]*", body.lower())
    if not words or words[0] not in ("select", "with"):
        raise SqlRejected("only SELECT statements are allowed")
    bad = FORBIDDEN_WORDS.intersection(words)
    if bad:
        raise SqlRejected(f"not allowed in a read-only query: {', '.join(sorted(bad))}")


def render(template: str, shop: Shop, params: dict | None = None) -> str:
    """Fill a query template. Scope values come from `shop`; `params` may only hold other integers."""
    params = dict(params or {})
    for key in SCOPE_KEYS:
        if key in params:
            raise ScopeError(f"{key} comes from the shop config and cannot be passed by the caller")
    if _HARDCODED_SCOPE.search(template):
        raise ScopeError("a company or business id is hard-coded; use {company_id} or {business_id}")
    names = set(_PLACEHOLDER.findall(template))
    if not names.intersection(SCOPE_KEYS):
        raise ScopeError("the query has no {company_id} or {business_id} filter")
    values = {"company_id": shop.company_id, "business_id": shop.business_id}
    for key, value in params.items():
        if type(value) is not int:
            raise ScopeError(f"parameter {key} must be an integer")
        values[key] = value
    missing = names.difference(values)
    if missing:
        raise ScopeError(f"no value for: {', '.join(sorted(missing))}")
    return _PLACEHOLDER.sub(lambda m: str(values[m.group(1)]), template)


def _run_rsq(sql: str, database: str) -> str:
    # Bytes, not text mode: text mode would turn a carriage return inside a value into a line break.
    proc = subprocess.run([str(RSQ), sql, database], capture_output=True, timeout=900)
    if proc.returncode != 0:
        err = proc.stderr.decode("utf-8", "replace").strip()[-600:]
        hint = ""
        if re.search(r"sso|token|credential|expired", err, re.I):
            hint = "\nSSO may have expired. Run: aws sso login --profile moego"
        raise RedshiftError(f"Redshift query failed: {err}{hint}")
    return proc.stdout.decode("utf-8", "replace")


@dataclass
class Result:
    columns: list
    rows: list  # lists of str or None. rsq.sh prints NULL as empty, so an empty string also reads as None.


def _parse_tsv(text: str) -> Result:
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    if not lines:
        raise RedshiftError("empty result from rsq.sh")
    columns = lines[0].split("\t")
    rows = []
    for line in lines[1:]:
        cells = line.split("\t")
        if len(cells) != len(columns):
            raise RedshiftError("a result row does not match the column count")
        rows.append([c if c != "" else None for c in cells])
    return Result(columns, rows)


class Redshift:
    """Read-only, shop-scoped access. `runner` is replaced in tests."""

    def __init__(self, shop: Shop, runner=_run_rsq):
        self.shop = shop
        self._runner = runner

    def query(self, template: str, params: dict | None = None, database: str = DEFAULT_DATABASE) -> Result:
        sql = render(template, self.shop, params)
        validate_select(sql)
        return _parse_tsv(self._runner(sql, database))

    def count(self, template: str, key: str, database: str = DEFAULT_DATABASE) -> tuple[int, int]:
        """Rows and distinct key values of a query."""
        _check_key(key)
        res = self.query(f"SELECT count(*) AS n, count(DISTINCT q.{key}) AS k FROM ({template}) q", database=database)
        return int(res.rows[0][0]), int(res.rows[0][1])

    def pages(self, template: str, key: str, page_size: int, database: str = DEFAULT_DATABASE):
        """Yield the query result page by page, ordered by the unique integer column `key`."""
        _check_key(key)
        paged = f"SELECT * FROM ({template}) q WHERE q.{key} > {{after}} ORDER BY q.{key} LIMIT {{limit}}"
        after = MIN_KEY
        while True:
            res = self.query(paged, {"after": after, "limit": page_size}, database=database)
            yield res
            if len(res.rows) < page_size:
                return
            after = int(res.rows[-1][res.columns.index(key)])


def _check_key(key: str) -> None:
    if not _IDENTIFIER.match(key):
        raise ScopeError("page key must be a plain column name")
