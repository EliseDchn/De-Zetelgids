#!/usr/bin/env python3
"""Haalt alle films en reeksen op Netflix, Streamz, VRT MAX, Apple TV, Disney+ en
Prime Video in Belgie op via TMDB
en schrijft ze naar data.json, de lijst die De Zetelgids toont.

Draait elke nacht vanzelf via GitHub Actions (zie .github/workflows/update.yml).
Nodig: een TMDB "API Read Access Token" in de omgevingsvariabele TMDB_TOKEN.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

TOKEN = os.environ.get("TMDB_TOKEN", "").strip()
if not TOKEN:
    sys.exit("TMDB_TOKEN ontbreekt. Zet hem als secret in GitHub (zie stappenplan).")

API = "https://api.themoviedb.org/3"
REGION = "BE"
LANGUAGE = os.environ.get("TMDB_LANGUAGE", "nl-NL")   # Nederlandse titels en beschrijvingen
# Naam in de app -> stukjes tekst waaraan we de dienst herkennen in de lijst van TMDB/JustWatch.
# TMDB verandert soms een naam (bv. "Apple TV Plus" -> "Apple TV"), daarom zoeken we op stukjes.
PROVIDERS = {
    "Netflix": ["netflix"],
    "Streamz": ["streamz"],
    "VRT MAX": ["vrt max", "vrt"],
    "Apple TV": ["apple tv"],
    "Disney+": ["disney"],
    "Prime Video": ["prime video"],
}
MAX_PAGES = int(os.environ.get("MAX_PAGES", "40"))    # 20 titels per pagina

# TMDB-genre (id) -> categorieen in de app.
# TMDB heeft aparte genrelijsten voor films en reeksen.
CATS = {
    "movie": {
        35: ["Comedy"], 36: ["Historisch"], 37: ["Western"], 53: ["Thriller"],
        9648: ["Mystery"], 18: ["Drama"], 80: ["Misdaad"], 10749: ["Romantiek"],
        10751: ["Familie"],
    },
    "tv": {
        35: ["Sitcom"], 37: ["Western"], 9648: ["Mystery"], 18: ["Dramaserie"],
        80: ["Politie- en misdaadserie"], 10751: ["Familie"], 10766: ["Soap"],
        10764: ["Lifestyle"],  # TMDB heeft geen 'lifestyle'; 'Reality' komt het dichtst
    },
}


def get(path, **params):
    url = f"{API}{path}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={
        "Authorization": f"Bearer {TOKEN}", "accept": "application/json"})
    for attempt in range(5):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 401:
                sys.exit("TMDB weigert de sleutel (401). Kijk na of TMDB_TOKEN het "
                         "'API Read Access Token' is, niet de korte 'API Key'.")
            if e.code != 429 and e.code < 500:
                raise
        except urllib.error.URLError:
            pass
        time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"TMDB antwoordt niet: {path}")


def provider_ids(kind):
    """Geeft per dienst in de app de TMDB-nummers terug, bv. {"Disney+": "337"}.
    Varianten zoals "Netflix basic with Ads" tellen mee; extra kanalen via Amazon
    ("... Amazon Channel") niet."""
    names = {p["provider_name"]: p["provider_id"]
             for p in get(f"/watch/providers/{kind}", watch_region=REGION)["results"]}
    found = {}
    for label, keys in PROVIDERS.items():
        ids = [str(pid) for n, pid in names.items()
               if any(k in n.lower() for k in keys) and "channel" not in n.lower()]
        if ids:
            found[label] = "|".join(ids)
            matched = [n for n, pid in names.items() if str(pid) in ids]
            print(f"{kind} / {label}: {', '.join(matched)}")
        else:
            print(f"Let op: '{label}' niet gevonden voor {kind}.")
    return found


def main():
    items = {}
    for kind in ("movie", "tv"):
        genres = "|".join(str(g) for g in CATS[kind])
        for name, pid in provider_ids(kind).items():
            page, total = 1, 1
            while page <= min(total, MAX_PAGES):
                d = get(f"/discover/{kind}", watch_region=REGION, with_watch_providers=pid,
                        with_watch_monetization_types="flatrate|free|ads",
                        with_genres=genres, language=LANGUAGE,
                        sort_by="popularity.desc", include_adult="false", page=page)
                total = d.get("total_pages", 1)
                for r in d.get("results", []):
                    cats = sorted({c for g in r.get("genre_ids", []) for c in CATS[kind].get(g, [])})
                    if not cats:
                        continue
                    date = r.get("release_date" if kind == "movie" else "first_air_date") or ""
                    it = items.setdefault(f"{kind}{r['id']}", {
                        "titel": r.get("title") or r.get("name") or "?",
                        "soort": "Film" if kind == "movie" else "Reeks",
                        "jaar": int(date[:4]) if date[:4].isdigit() else None,
                        "genres": cats,
                        "waar": [],
                        "over": r.get("overview", ""),
                        "poster": r.get("poster_path"),
                    })
                    if name not in it["waar"]:
                        it["waar"].append(name)
                page += 1
                time.sleep(0.05)
            print(f"{kind} / {name}: klaar")

    titels = list(items.values())  # volgorde = populariteit
    if len(titels) < 50:
        sys.exit(f"Maar {len(titels)} titels gevonden; de oude lijst blijft staan.")
    with open("data.json", "w", encoding="utf-8") as f:
        json.dump({"bijgewerkt": time.strftime("%Y-%m-%d"), "titels": titels},
                  f, ensure_ascii=False, separators=(",", ":"))
    print(f"{len(titels)} titels opgeslagen in data.json")


if __name__ == "__main__":
    main()
