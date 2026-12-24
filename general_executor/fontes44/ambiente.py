"""Pontos em WGS84 e metadados de cenas. Não estimar área por classe."""

import math
from datetime import datetime

from .base import api, integer, require, tool

WLTS = "https://data.inpe.br/bdc/wlts/v1/"
STAC = "https://data.inpe.br/bdc/stac/v1/search"
COLLECTION = "mapbiomas-v11"
CUBE = "S2-16D-2"


def _point(lat, lon):
    require(
        all(type(v) in (int, float) and math.isfinite(v) for v in (lat, lon))
        and -34.1 <= lat <= 5.5
        and -74.1 <= lon <= -28.5,
        "coordenadas_fora_do_recorte",
    )


@tool("mapbiomas_ponto")
def ponto(latitude: float, longitude: float, desde: int = 2020) -> dict[str, object]:
    """Consulta a classe MapBiomas 11 em um ponto público WGS84 via INPE WLTS."""
    _point(latitude, longitude)
    integer(desde, 1985, 2025)
    require(
        COLLECTION in api(WLTS + "list_collections")["collections"],
        "colecao_nao_disponivel",
    )
    response = api(
        WLTS + "trajectory",
        {
            "latitude": latitude,
            "longitude": longitude,
            "collections": COLLECTION,
            "start_date": desde,
        },
    )
    q = response["query"]
    require(
        q["collections"] == [COLLECTION]
        and q["latitude"] == latitude
        and q["longitude"] == longitude
        and str(q["start_date"]) == str(desde),
        "recorte_divergente",
    )
    items = response["result"]["trajectory"]
    require(type(items) is list and items, "sem_cobertura_no_ponto")
    result = {}
    for item in items:
        year = item["date"]
        require(
            isinstance(year, str)
            and len(year) == 4
            and desde <= int(year) <= 2025
            and item["collection"] == COLLECTION
            and year not in result
            and isinstance(item["class"], str)
            and item["class"].strip(),
            "serie_invalida",
        )
        result[year] = item["class"]
    return {
        "colecao": COLLECTION,
        "latitude": latitude,
        "longitude": longitude,
        "crs": "EPSG:4326",
        "classes": result,
        "anos_sem_registro": [y for y in range(desde, 2026) if str(y) not in result],
        "nota": "Somente a classe no ponto. Não mede hectares ou árvores por escola.",
    }


@tool("inpe_cenas")
def cenas(
    oeste: float, sul: float, leste: float, norte: float, ano: int, limite: int = 5
) -> dict[str, object]:
    """Lista uma página de cenas do cubo INPE Sentinel-2 16 dias. Janela de até 2°."""
    _point(sul, oeste)
    _point(norte, leste)
    require(0 < leste - oeste <= 2 and 0 < norte - sul <= 2, "janela_invalida")
    integer(ano, 2015, 2026)
    bbox = [oeste, sul, leste, norte]
    interval = f"{ano}-01-01T00:00:00Z/{ano}-12-31T23:59:59Z"
    data = api(
        STAC,
        {
            "collections": CUBE,
            "bbox": ",".join(map(str, bbox)),
            "datetime": interval,
            "limit": integer(limite, 1, 20),
        },
    )
    require(
        data["type"] == "FeatureCollection"
        and type(data["features"]) is list
        and len(data["features"]) <= limite
    )
    records = []
    for feature in data["features"]:
        props = feature["properties"]
        w, s, e, n = feature["bbox"]
        require(
            all(type(x) in (float, int) and math.isfinite(x) for x in (w, s, e, n))
            and -180 <= w < e <= 180
            and -90 <= s < n <= 90,
            "bbox_invalida",
        )
        stamp = datetime.fromisoformat(props["datetime"])
        require(stamp.tzinfo is not None and stamp.year == ano, "data_invalida")
        if props.get("end_datetime") is not None:
            end = datetime.fromisoformat(props["end_datetime"])
            require(end.tzinfo is not None and end >= stamp, "periodo_invalido")
        clouds = props.get("eo:cloud_cover")
        require(
            clouds is None or (type(clouds) in (float, int) and 0 <= clouds <= 100),
            "nuvens_invalidas",
        )
        require(
            feature["collection"] == CUBE
            and props["datetime"].startswith(f"{ano}-")
            and w <= leste
            and e >= oeste
            and s <= norte
            and n >= sul,
            "cena_divergente",
        )
        records.append(
            {
                "id": feature["id"],
                "inicio": props["datetime"],
                "fim": props.get("end_datetime"),
                "nuvens_pct": props.get("eo:cloud_cover"),
            }
        )
    return {
        "colecao": CUBE,
        "bbox": bbox,
        "ano": ano,
        "cenas": records,
        "tem_proxima": any(x["rel"] == "next" for x in data["links"]),
        "nota": "Metadados da primeira página. A cobertura de nuvens se refere à cena.",
    }
