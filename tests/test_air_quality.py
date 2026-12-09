import asyncio

from tools import city_air_quality_checker as air


def test_city_air_quality(monkeypatch):
    async def fetch(url, **kwargs):
        if "geocoding" in url:
            assert kwargs["params"]["name"] == "London"
            return {"results": [{"name": "London", "country": "UK",
                                 "latitude": 51.5, "longitude": -0.1}]}, 200
        return {"current": {"us_aqi": 110, "pm2_5": 12.5, "pm10": 20,
                            "ozone": 40, "time": "now"}}, 200

    monkeypatch.setattr(air, "fetch_json", fetch)
    result = asyncio.run(air.run({"args": ["London"]}))
    assert "London, UK" in result
    assert "110" in result and "Unhealthy for Sensitive Groups" in result


def test_geocoding_failure_is_reported(monkeypatch):
    async def fetch(*_args, **_kwargs):
        return None, 503

    monkeypatch.setattr(air, "fetch_json", fetch)
    assert "503" in asyncio.run(air.run({"args": ["London"]}))


def test_country_disambiguates_city(monkeypatch):
    async def fetch(url, **kwargs):
        if "geocoding" in url:
            assert kwargs["params"]["name"] == "London"
            return {"results": [
                {"name": "London", "country": "United Kingdom", "latitude": 51.5, "longitude": -0.1},
                {"name": "London", "country": "Canada", "latitude": 43.0, "longitude": -81.2},
            ]}, 200
        assert kwargs["params"]["latitude"] == 43.0
        return {"current": {"us_aqi": 40}}, 200

    monkeypatch.setattr(air, "fetch_json", fetch)
    assert "London, Canada" in asyncio.run(air.run({"args": ["London,", "Canada"]}))
