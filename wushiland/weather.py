"""Optional live forecast from the US National Weather Service (free, no key).

Any failure keeps the simulated weather, which stays labelled as simulated.
"""
import json
from datetime import date
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

# Oakland, Pittsburgh.
POINTS_URL = "https://api.weather.gov/points/40.4443,-79.9496"
HEADERS = {"User-Agent": "weekly-brief-planner", "Accept": "application/geo+json"}


def get_json(url):
    if not url.startswith("https://api.weather.gov/"):
        raise ValueError("Unexpected forecast address.")
    with urlopen(Request(url, headers=HEADERS), timeout=20) as response:
        return json.load(response)


def apply_forecast(weather, start, end):
    """Use daytime forecasts that fall inside the week, when there are any."""
    try:
        forecast_url = get_json(POINTS_URL)["properties"]["forecast"]
        periods = get_json(forecast_url)["properties"]["periods"]
        days = [period for period in periods
                if period["isDaytime"] and start <= date.fromisoformat(period["startTime"][:10]) <= end]
        if not days:
            return weather
        temperature = round(sum(period["temperature"] for period in days) / len(days))
        words = " ".join(period["shortForecast"] for period in days).lower()
        rainy = sum("rain" in period["shortForecast"].lower() for period in days) * 2 >= len(days)
    except (HTTPError, URLError, TimeoutError, OSError, ValueError, KeyError, TypeError):
        return weather
    if "snow" in words or temperature < 40:
        condition = "cold"
    elif rainy:
        condition = "rainy"
    elif temperature < 60:
        condition = "cool"
    elif temperature < 75:
        condition = "mild"
    else:
        condition = "warm"
    return {**weather, "condition": condition, "fahrenheit": temperature, "label": "Forecast",
            "source": f"National Weather Service forecast for {len(days)} day(s) of this week"}
