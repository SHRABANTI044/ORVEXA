"""Alpha Vantage integration tests with mocked responses."""

from datetime import date
from unittest.mock import MagicMock

import pytest

from orvexa.data.alpha_vantage_client import (
    AlphaVantageClient,
    AlphaVantageError,
    AlphaVantageRateLimitError,
)
from orvexa.data.market_data import MarketDataService
from orvexa.config import Settings


# ---------------------------------------------------------------------------
# Alpha Vantage Client Tests
# ---------------------------------------------------------------------------


def test_alpha_vantage_client_initialization():
    """Test client initialization with and without API key."""
    client_no_key = AlphaVantageClient(api_key=None)
    assert not client_no_key.is_available()

    client_with_key = AlphaVantageClient(api_key="test_key_123")
    assert client_with_key.is_available()
    assert client_with_key.api_key == "test_key_123"


def test_alpha_vantage_search_symbols_success():
    """Test SYMBOL_SEARCH with valid Indian stocks."""
    mock_response = {
        "bestMatches": [
            {
                "1. symbol": "RELIANCE.NSE",
                "2. name": "Reliance Industries Ltd",
                "4. region": "India",
            },
            {
                "1. symbol": "TCS.NSE",
                "2. name": "Tata Consultancy Services",
                "4. region": "India",
            },
        ]
    }

    client = AlphaVantageClient(api_key="test_key", http_get=lambda url, params: mock_response)
    results = client.search_symbols("TCS")
    
    assert len(results) == 2
    assert results[0]["1. symbol"] == "RELIANCE.NSE"
    assert results[1]["2. name"] == "Tata Consultancy Services"


def test_alpha_vantage_search_symbols_rate_limit():
    """Test rate limit error handling."""
    mock_response = {
        "Information": "Thank you for using Alpha Vantage! Our standard API rate limit is 25 requests per day."
    }

    client = AlphaVantageClient(api_key="test_key", http_get=lambda url, params: mock_response)
    
    with pytest.raises(AlphaVantageRateLimitError, match="rate limit"):
        client.search_symbols("TCS")


def test_alpha_vantage_get_quote_success():
    """Test GLOBAL_QUOTE with valid response."""
    mock_response = {
        "Global Quote": {
            "01. symbol": "RELIANCE.NSE",
            "05. price": "2456.75",
            "08. previous close": "2450.00",
            "06. volume": "15420000",
        }
    }

    client = AlphaVantageClient(api_key="test_key", http_get=lambda url, params: mock_response)
    quote = client.get_quote("RELIANCE")
    
    assert quote["last_price"] == 2456.75
    assert quote["previous_close"] == 2450.00
    assert quote["volume"] == 15420000.0


def test_alpha_vantage_get_quote_missing_data():
    """Test handling of missing data in quote response."""
    mock_response = {
        "Global Quote": {
            "01. symbol": "INVALID.NSE",
            "05. price": "None",
            "08. previous close": "",
        }
    }

    client = AlphaVantageClient(api_key="test_key", http_get=lambda url, params: mock_response)
    quote = client.get_quote("INVALID")
    
    assert quote["last_price"] is None
    assert quote["previous_close"] is None


def test_alpha_vantage_get_daily_candles_success():
    """Test TIME_SERIES_DAILY with valid response."""
    mock_response = {
        "Time Series (Daily)": {
            "2024-01-15": {
                "1. open": "2450.00",
                "2. high": "2475.50",
                "3. low": "2445.00",
                "4. close": "2460.75",
                "5. volume": "12500000",
            },
            "2024-01-14": {
                "1. open": "2440.00",
                "2. high": "2455.00",
                "3. low": "2435.00",
                "4. close": "2448.25",
                "5. volume": "11200000",
            },
            "2024-01-13": {
                "1. open": "2430.00",
                "2. high": "2445.00",
                "3. low": "2425.00",
                "4. close": "2438.50",
                "5. volume": "10800000",
            },
        }
    }

    client = AlphaVantageClient(api_key="test_key", http_get=lambda url, params: mock_response)
    candles = client.get_daily_candles(
        "RELIANCE",
        from_date=date(2024, 1, 13),
        to_date=date(2024, 1, 15),
    )
    
    assert len(candles) == 3
    assert candles[0].date == date(2024, 1, 13)
    assert candles[0].close == 2438.50
    assert candles[0].volume == 10800000.0
    assert candles[2].date == date(2024, 1, 15)
    assert candles[2].close == 2460.75


def test_alpha_vantage_get_daily_candles_filters_by_date():
    """Test date filtering in TIME_SERIES_DAILY."""
    mock_response = {
        "Time Series (Daily)": {
            "2024-01-20": {"1. open": "2500", "2. high": "2510", "3. low": "2495", "4. close": "2505", "5. volume": "10000"},
            "2024-01-15": {"1. open": "2450", "2. high": "2460", "3. low": "2445", "4. close": "2455", "5. volume": "10000"},
            "2024-01-10": {"1. open": "2400", "2. high": "2410", "3. low": "2395", "4. close": "2405", "5. volume": "10000"},
            "2024-01-05": {"1. open": "2350", "2. high": "2360", "3. low": "2345", "4. close": "2355", "5. volume": "10000"},
        }
    }

    client = AlphaVantageClient(api_key="test_key", http_get=lambda url, params: mock_response)
    candles = client.get_daily_candles(
        "RELIANCE",
        from_date=date(2024, 1, 10),
        to_date=date(2024, 1, 15),
    )
    
    assert len(candles) == 2
    assert candles[0].date == date(2024, 1, 10)
    assert candles[1].date == date(2024, 1, 15)


def test_alpha_vantage_get_daily_candles_invalid_symbol():
    """Test error handling for invalid symbols."""
    mock_response = {"Error Message": "Invalid API call. Please retry or visit the documentation"}

    client = AlphaVantageClient(api_key="test_key", http_get=lambda url, params: mock_response)
    
    with pytest.raises(AlphaVantageError, match="Invalid API call"):
        client.get_daily_candles("INVALID", from_date=date(2024, 1, 1), to_date=date(2024, 1, 10))


def test_alpha_vantage_get_fundamentals_success():
    """Test OVERVIEW endpoint for fundamentals."""
    mock_response = {
        "Symbol": "RELIANCE.NSE",
        "PERatio": "24.5",
        "ProfitMargin": "0.085",
        "QuarterlyRevenueGrowthYOY": "0.12",
        "DebtToEquity": "45.2",
        "LatestQuarter": "2023-12-31",
    }

    client = AlphaVantageClient(api_key="test_key", http_get=lambda url, params: mock_response)
    fundamentals = client.get_fundamentals("RELIANCE", as_of=date(2024, 1, 15))
    
    assert fundamentals.pe_ratio == 24.5
    assert fundamentals.net_margin_pct == 8.5
    assert fundamentals.revenue_growth_yoy_pct == 12.0
    assert fundamentals.debt_to_equity == 45.2
    assert fundamentals.period_ended == date(2023, 12, 31)


def test_alpha_vantage_no_api_key_raises_error():
    """Test that operations fail without API key."""
    client = AlphaVantageClient(api_key=None)
    
    with pytest.raises(AlphaVantageError, match="API key is not configured"):
        client.get_quote("RELIANCE")
    
    with pytest.raises(AlphaVantageError, match="API key is not configured"):
        client.search_symbols("TCS")
    
    with pytest.raises(AlphaVantageError, match="API key is not configured"):
        client.get_daily_candles("RELIANCE", date(2024, 1, 1), date(2024, 1, 10))


# ---------------------------------------------------------------------------
# Market Data Service Integration Tests
# ---------------------------------------------------------------------------


def test_market_data_service_search_uses_alpha_vantage():
    """Test that search integrates with Alpha Vantage."""
    mock_av_results = [
        {"1. symbol": "TCS.NSE", "2. name": "Tata Consultancy Services", "4. region": "India"},
        {"1. symbol": "INFY.NSE", "2. name": "Infosys Limited", "4. region": "India"},
    ]
    
    mock_av_client = MagicMock()
    mock_av_client.is_available.return_value = True
    mock_av_client.search_symbols.return_value = mock_av_results
    
    settings = Settings(enable_live_network=True)
    service = MarketDataService(settings=settings, alpha_vantage_client=mock_av_client)
    
    results = service.search_nse_instruments("TCS")
    
    # Should return watchlist match + Alpha Vantage results
    assert any(inst.ticker == "TCS" for inst in results)
    mock_av_client.search_symbols.assert_called_once_with("TCS")


def test_market_data_service_fetch_overview_uses_alpha_vantage():
    """Test that stock overview integrates with Alpha Vantage."""
    mock_av_client = MagicMock()
    mock_av_client.is_available.return_value = True
    mock_av_client.get_quote.return_value = {
        "last_price": 3450.50,
        "previous_close": 3425.00,
        "volume": 5000000,
    }
    mock_av_client.get_overview.return_value = {
        "company_description": "Leading IT services company",
        "sector": "IT Services",
        "pe_ratio": 28.5,
        "market_cap_inr_cr": 125000.0,
    }
    
    settings = Settings(enable_live_network=True)
    service = MarketDataService(settings=settings, alpha_vantage_client=mock_av_client)
    
    overview = service.fetch_stock_overview("TCS", as_of=date(2024, 1, 15))
    
    assert overview.ticker == "TCS"
    # Alpha Vantage calls are made
    assert mock_av_client.get_quote.called or mock_av_client.get_overview.called
