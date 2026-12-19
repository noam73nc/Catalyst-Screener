"""Local drop-in for the small part of `tradingview-screener` this project uses.

PyPI no longer serves the `tradingview-screener` package, so `pip install` fails.
This module provides the same `Query` and `col` API and talks directly to
TradingView's public scanner endpoint (the same one the original package used).

Keep this folder in the repo root, next to scan_runner.py and reasoning_scanner.py,
so that `from tradingview_screener import Query, col` keeps working unchanged.
"""
import time

import pandas as pd
import requests

SCAN_URL = "https://scanner.tradingview.com/america/scan"
_HEADERS = {"User-Agent": "Mozilla/5.0", "Content-Type": "application/json"}


class _Col:
    """A column reference that builds TradingView filter dicts via operators."""

    def __init__(self, name):
        self.name = name

    def _f(self, operation, right):
        return {"left": self.name, "operation": operation, "right": right}

    def __gt__(self, value):
        return self._f("greater", value)

    def __ge__(self, value):
        return self._f("egreater", value)

    def __lt__(self, value):
        return self._f("less", value)

    def __le__(self, value):
        return self._f("eless", value)

    def __eq__(self, value):
        return self._f("equal", value)

    def __ne__(self, value):
        return self._f("nequal", value)

    __hash__ = object.__hash__

    def isin(self, values):
        return self._f("in_range", list(values))

    def between(self, low, high):
        return self._f("in_range", [low, high])


def col(name):
    return _Col(name)


class Query:
    """Chainable query builder: select / where / order_by / limit / get_scanner_data."""

    def __init__(self):
        self._columns = []
        self._filters = []
        self._sort = None
        self._limit = 50
        self._markets = ["america"]

    def select(self, *columns):
        self._columns = list(columns)
        return self

    def where(self, *filters):
        self._filters.extend(filters)
        return self

    def order_by(self, column, ascending=True):
        self._sort = {"sortBy": column, "sortOrder": "asc" if ascending else "desc"}
        return self

    def limit(self, n):
        self._limit = int(n)
        return self

    def _payload(self):
        payload = {
            "filter": self._filters,
            "options": {"lang": "en"},
            "markets": self._markets,
            "symbols": {"query": {"types": []}, "tickers": []},
            "columns": self._columns,
            "range": [0, self._limit],
        }
        if self._sort:
            payload["sort"] = self._sort
        return payload

    def get_scanner_data(self, timeout=20, retries=3):
        """Returns (total_count, DataFrame) like the original package.

        The DataFrame has a 'ticker' column (e.g. 'NASDAQ:AAPL') followed by the
        selected columns.
        """
        last_error = None
        for attempt in range(retries):
            try:
                resp = requests.post(SCAN_URL, json=self._payload(), headers=_HEADERS, timeout=timeout)
                resp.raise_for_status()
                data = resp.json()
                rows = [
                    {"ticker": item["s"], **dict(zip(self._columns, item["d"]))}
                    for item in data.get("data", [])
                ]
                df = pd.DataFrame(rows, columns=["ticker"] + self._columns)
                return data.get("totalCount", len(df)), df
            except Exception as exc:  # network error, bad status, bad JSON
                last_error = exc
                if attempt < retries - 1:
                    time.sleep(2 * (attempt + 1))
        raise last_error
