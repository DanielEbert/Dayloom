"""Offline city search for the location field."""
import gzip
import json
import unicodedata
from functools import cache
from itertools import chain
from pathlib import Path

PLACES = Path(__file__).parent / "data" / "places.json.gz"


def key(text):
    return "".join(c for c in unicodedata.normalize("NFKD", text.casefold())
                   if not unicodedata.combining(c))


@cache
def index():
    names = {}
    with gzip.open(PLACES, "rt", encoding="utf-8") as file:
        for country, lat, lng, name, *aliases in json.load(file):
            place = dict(name=name, country=country, lat=lat, lng=lng)
            for alias in {key(value) for value in [name, *aliases]}:
                names.setdefault(alias, []).append(place)
    return names


def search(query):
    city, _, country = key(query).partition(",")
    city, country = city.strip(), country.strip()
    if len(city) < 2:
        return []
    names = index()
    results = []
    for name in chain([city], (n for n in names if n != city and n.startswith(city))):
        for place in names.get(name, []):
            if key(place["country"]).startswith(country) and place not in results:
                results.append(place)
                if len(results) == 8:
                    return results
    return results
