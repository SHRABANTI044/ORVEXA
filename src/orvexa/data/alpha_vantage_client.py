"""Read-only Alpha Vantage market-data client."""

from __future__ import annotations

from datetime import date
from typing import Any

import httpx

from orvexa.schemas.market import CandleBar, Fundamentals


class AlphaVantageError(RuntimeError):
    """Raised when Alpha Vantage data is unavailable or invalid."""


class AlphaVantageRateLimitError(AlphaVantageError):
    """Raised when Alpha Vantage indicates a quota or rate-limit condition."""


class AlphaVantageClient:
    """Fetch NSE candles, fundamentals, quotes, and symbol matches via Alpha Vantage."""

    base_url = "https://www.alphavantage.co/query"

    def __init__(
        self,
        api_key: str | None = None,
        *,
        timeout_seconds: float = 20.0,
        http_get: Any = None,
    ) -> None:
        self.api_key = (api_key or "").strip()
        self.timeout_seconds = timeout_seconds
        self._http_get = http_get

    def is_available(self) -> bool:
        return bool(self.api_key)

    def _get(self, params: dict[str, str]) -> dict[str, Any]:
        if not self.is_available():
            raise AlphaVantageError("Alpha Vantage API key is not configured")

        request_params = {**params, "apikey": self.api_key}
        try:
            if self._http_get is not None:
                response = self._http_get(self.base_url, params=request_params)
                if hasattr(response, "json"):
                    payload = response.json()
                else:
                    payload = response
            else:
                response = httpx.get(
                    self.base_url,
                    params=request_params,
                    timeout=self.timeout_seconds,
                )
                response.raise_for_status()
                payload = response.json()
        except httpx.HTTPError as exc:
            raise AlphaVantageError(f"Alpha Vantage request failed: {exc}") from exc

        if not isinstance(payload, dict):
            raise AlphaVantageError("Alpha Vantage returned a non-object response")
        message = str(payload.get("Information") or payload.get("Note") or "").strip()
        if message:
            lowered = message.lower()
            if "rate" in lowered or "frequency" in lowered or "premium" in lowered:
                raise AlphaVantageRateLimitError(message)
        if payload.get("Error Message"):
            raise AlphaVantageError(str(payload["Error Message"]))
        return payload

    @staticmethod
    def _symbol(ticker: str) -> str:
        clean = ticker.strip().upper().removesuffix(".NS")
        if clean.endswith(".NSE"):
            return clean
        return f"{clean}.NSE"

    @staticmethod
    def _finite_float(value: Any) -> float | None:
        if value in (None, "", "None", "N/A"):
            return None
        try:
            number = float(str(value).replace(",", "").strip())
            return number if number == number else None
        except (TypeError, ValueError):
            return None

    def get_daily_candles(
        self,
        ticker: str,
        from_date: date,
        to_date: date,
    ) -> list[CandleBar]:
        symbol = self._symbol(ticker)
        payload = self._get(
            {
                "function": "TIME_SERIES_DAILY",
                "symbol": symbol,
                "outputsize": "full",
            }
        )
        series = payload.get("Time Series (Daily)")
        if not isinstance(series, dict):
            raise AlphaVantageError("Alpha Vantage did not return a daily price series")

        bars: list[CandleBar] = []
        for raw_date, values in series.items():
            try:
                bar_date = date.fromisoformat(str(raw_date)[:10])
            except ValueError:
                continue
            if bar_date < from_date or bar_date > to_date or not isinstance(values, dict):
                continue
            opening = self._finite_float(values.get("1. open"))
            high = self._finite_float(values.get("2. high"))
            low = self._finite_float(values.get("3. low"))
            closing = self._finite_float(values.get("4. close"))
            volume = self._finite_float(values.get("5. volume")) or 0.0
            if opening is None or high is None or low is None or closing is None:
                continue
            bars.append(
                CandleBar(
                    date=bar_date,
                    open=opening,
                    high=high,
                    low=low,
                    close=closing,
                    volume=max(0.0, volume),
                )
            )
        bars.sort(key=lambda bar: bar.date)
        return bars

    def get_fundamentals(self, ticker: str, as_of: date) -> Fundamentals:
        payload = self._get({"function": "OVERVIEW", "symbol": self._symbol(ticker)})
        pe_ratio = self._finite_float(payload.get("PERatio"))
        net_margin = self._finite_float(payload.get("ProfitMargin"))
        if net_margin is not None:
            net_margin = round(net_margin * 100.0, 2)
        revenue_growth = self._finite_float(payload.get("QuarterlyRevenueGrowthYOY"))
        if revenue_growth is not None:
            revenue_growth = round(revenue_growth * 100.0, 2)

        debt_to_equity: float | None = None
        debt = self._finite_float(payload.get("DebtToEquity"))
        if debt is not None:
            debt_to_equity = round(debt, 2)
        else:
            debt = self._finite_float(payload.get("TotalDebt"))
            equity = self._finite_float(payload.get("TotalShareholderEquity"))
            if debt is not None and equity is not None and equity > 0:
                debt_to_equity = round(debt / equity, 2)

        period_ended: date | None = None
        raw_period = str(payload.get("LatestQuarter") or "")
        if raw_period:
            try:
                period_ended = date.fromisoformat(raw_period[:10])
            except ValueError:
                period_ended = None
        if period_ended is not None and period_ended > as_of:
            period_ended = None
        return Fundamentals(
            pe_ratio=pe_ratio,
            revenue_growth_yoy_pct=revenue_growth,
            net_margin_pct=net_margin,
            debt_to_equity=debt_to_equity,
            period_ended=period_ended,
        )

    def get_quote(self, ticker: str) -> dict[str, Any]:
        payload = self._get(
            {
                "function": "GLOBAL_QUOTE",
                "symbol": self._symbol(ticker),
            }
        )
        quote = payload.get("Global Quote")
        if not isinstance(quote, dict):
            raise AlphaVantageError("Alpha Vantage did not return a global quote")
        return {
            "last_price": self._finite_float(quote.get("05. price")),
            "previous_close": self._finite_float(quote.get("08. previous close")),
            "volume": self._finite_float(quote.get("06. volume")),
        }

    def search_symbols(self, query: str) -> list[dict[str, str]]:
        payload = self._get({"function": "SYMBOL_SEARCH", "keywords": query.strip()})
        matches = payload.get("bestMatches")
        if not isinstance(matches, list):
            return []
        return [item for item in matches if isinstance(item, dict)]

    def get_overview(self, ticker: str) -> dict[str, Any]:
        payload = self._get({"function": "OVERVIEW", "symbol": self._symbol(ticker)})
        market_cap = self._finite_float(payload.get("MarketCapitalization"))
        market_cap_inr_cr = round(market_cap / 10_000_000.0, 2) if market_cap is not None else None
        return {
            "company_description": payload.get("Description") or None,
            "sector": payload.get("Sector") or None,
            "pe_ratio": self._finite_float(payload.get("PERatio")),
            "market_cap_inr_cr": market_cap_inr_cr,
        }

    def get_news_sentiment(self, ticker: str, limit: int = 50) -> list[dict[str, Any]]:
        payload = self._get(
            {
                "function": "NEWS_SENTIMENT",
                "tickers": self._symbol(ticker),
                "limit": str(max(1, min(limit, 200))),
            }
        )
        feed = payload.get("feed")
        if not isinstance(feed, list):
            return []
        return [item for item in feed if isinstance(item, dict)]
