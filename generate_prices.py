import html
"""Roona prijspagina: exact ontwerp, charts rechts op desktop, zonder logo."""

import json
import os
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from zoneinfo import ZoneInfo


OUTPUT_MAP = Path("public")

GOUD_USD_URL = "https://api.gold-api.com/price/XAU"
ZILVER_USD_URL = "https://api.gold-api.com/price/XAG"
HISTORY_URL = os.environ.get(
    "ROONA_HISTORY_URL",
    "https://roona-design.github.io/roona-goudprijzen/history.json",
)

WISSELKOERS_URLS = (
    ("https://api.frankfurter.dev/v2/rate/USD/EUR?providers=ECB", "ECB"),
    ("https://api.frankfurter.dev/v2/rate/USD/EUR", "Frankfurter"),
)

TROY_OUNCE_IN_GRAM = Decimal("31.1034768")
GRAM_PER_KILO = Decimal("1000")
AMSTERDAM = ZoneInfo("Europe/Amsterdam")


GOUD_GEHALTES = (
    ("24 karaat", "999", "24", Decimal("0.999")),
    ("22 karaat", "916", "22", Decimal("0.916")),
    ("21,6 karaat", "900", "21_6", Decimal("0.900")),
    ("18 karaat", "750", "18", Decimal("0.750")),
    ("14 karaat", "585", "14", Decimal("0.585")),
    ("9 karaat", "375", "9", Decimal("0.375")),
    ("8 karaat", "333", "8", Decimal("0.333")),
)

ZILVER_GEHALTES = (
    ("999 zilver", "999", "999", Decimal("0.999")),
    ("925 zilver", "925", "925", Decimal("0.925")),
    ("835 zilver", "835", "835", Decimal("0.835")),
    ("800 zilver", "800", "800", Decimal("0.800")),
    ("720 zilver", "720", "720", Decimal("0.720")),
)


def geld(bedrag: Decimal) -> str:
    waarde = bedrag.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return f"€ {waarde:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def usd_per_ounce(bedrag: Decimal) -> str:
    waarde = bedrag.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return f"$ {waarde:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def decimaal_nl(bedrag: Decimal, decimalen: int = 2) -> str:
    patroon = Decimal("1").scaleb(-decimalen)
    waarde = bedrag.quantize(patroon, rounding=ROUND_HALF_UP)
    return f"{waarde:,.{decimalen}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def laad_margepercentages(secretnaam, gehaltes):
    ruwe_secret = os.environ.get(secretnaam, "").strip()
    if not ruwe_secret:
        raise RuntimeError(f"GitHub-secret {secretnaam} ontbreekt.")

    try:
        gegevens = json.loads(ruwe_secret)
    except json.JSONDecodeError as fout:
        raise RuntimeError(f"{secretnaam} bevat geen geldige JSON.") from fout

    verwachte_sleutels = {regel[2] for regel in gehaltes}
    ontvangen_sleutels = set(gegevens)

    ontbrekend = verwachte_sleutels - ontvangen_sleutels
    onbekend = ontvangen_sleutels - verwachte_sleutels

    if ontbrekend:
        raise RuntimeError(f"{secretnaam} mist margepercentages voor: " + ", ".join(sorted(ontbrekend)))
    if onbekend:
        raise RuntimeError(f"{secretnaam} bevat onbekende velden: " + ", ".join(sorted(onbekend)))

    percentages = {}
    for sleutel in verwachte_sleutels:
        try:
            percentage = Decimal(str(gegevens[sleutel]))
        except (InvalidOperation, TypeError) as fout:
            raise RuntimeError(f"Het margepercentage voor {sleutel} in {secretnaam} is ongeldig.") from fout
        if not Decimal("0") <= percentage < Decimal("100"):
            raise RuntimeError(f"Het margepercentage voor {sleutel} valt buiten 0–100%.")
        percentages[sleutel] = percentage
    return percentages


def haal_json_op(url: str, pogingen: int = 3) -> dict:
    laatste_fout = None
    for poging in range(1, pogingen + 1):
        verzoek = urllib.request.Request(
            url,
            headers={
                "User-Agent": "Roona-Metaalprijzen/3.0",
                "Accept": "application/json",
                "Cache-Control": "no-cache",
            },
        )
        try:
            with urllib.request.urlopen(verzoek, timeout=20) as antwoord:
                if antwoord.status != 200:
                    raise RuntimeError(f"HTTP-status {antwoord.status} ontvangen van {url}")
                return json.loads(antwoord.read().decode("utf-8"), parse_float=Decimal)
        except (
            urllib.error.HTTPError,
            urllib.error.URLError,
            TimeoutError,
            UnicodeDecodeError,
            json.JSONDecodeError,
            RuntimeError,
        ) as fout:
            laatste_fout = fout
            if poging < pogingen:
                time.sleep(2 * poging)
    raise RuntimeError(f"Online bron kon na {pogingen} pogingen niet worden gelezen: {url}. Laatste fout: {laatste_fout}")


def parse_iso_tijd(waarde: object, metaalnaam: str) -> datetime:
    if not isinstance(waarde, str) or not waarde.strip():
        raise RuntimeError(f"De {metaalnaam}koers bevat geen geldig tijdstip.")
    try:
        tijdstip = datetime.fromisoformat(waarde.strip().replace("Z", "+00:00"))
    except ValueError as fout:
        raise RuntimeError(f"Het tijdstip van de {metaalnaam}koers is ongeldig.") from fout
    if tijdstip.tzinfo is None:
        tijdstip = tijdstip.replace(tzinfo=timezone.utc)
    return tijdstip.astimezone(timezone.utc)


def haal_metaalprijs_usd_op(url, symbool, metaalnaam, minimum, maximum):
    gegevens = haal_json_op(url)
    if str(gegevens.get("symbol", "")).upper() != symbool:
        raise RuntimeError(f"De {metaalnaam}bron leverde niet het symbool {symbool}.")
    if str(gegevens.get("currency", "USD")).upper() != "USD":
        raise RuntimeError(f"De {metaalnaam}bron leverde geen prijs in USD.")
    try:
        prijs = Decimal(str(gegevens["price"]))
    except (KeyError, InvalidOperation, TypeError) as fout:
        raise RuntimeError(f"De {metaalnaam}bron leverde geen geldige prijs.") from fout
    if not minimum <= prijs <= maximum:
        raise RuntimeError(f"De ontvangen {metaalnaam}prijs lijkt onwaarschijnlijk: {prijs} USD/oz.")
    return prijs, parse_iso_tijd(gegevens.get("updatedAt"), metaalnaam)


STANDARD_BULLION_URL = "https://standardbullion.com/spot-prices.json"
SOURCE_GOLD_API = "Gold API"
SOURCE_RESERVE = "Standard Bullion"


def markt_normaal_open(nu):
    lokaal = nu.astimezone(ZoneInfo("America/New_York"))
    dag, uur = lokaal.weekday(), lokaal.hour
    return (dag < 4 and uur != 17) or (dag == 4 and uur < 17) or (dag == 6 and uur >= 18)


def controleer_koerstijd(tijdstip, nu, max_minuten=None):
    leeftijd = nu - tijdstip
    if leeftijd < -timedelta(minutes=1):
        raise RuntimeError("Koerstijd ligt in de toekomst.")
    if max_minuten is not None and leeftijd > timedelta(minutes=max_minuten):
        raise RuntimeError("Koers is te oud.")


def standaard_bullion_paar(nu):
    gegevens = haal_json_op(STANDARD_BULLION_URL, pogingen=1)
    if not isinstance(gegevens, dict) or gegevens.get("source") != SOURCE_RESERVE or gegevens.get("unit") != "USD per troy ounce":
        raise RuntimeError("Reservebron of eenheid is ongeldig.")
    tijd = parse_iso_tijd(gegevens.get("updated"), "reserve")
    controleer_koerstijd(tijd, nu or datetime.now(timezone.utc), 15)
    metalen = gegevens.get("metals")
    if not isinstance(metalen, list):
        raise RuntimeError("Geen geldige metaalgegevens bij reservebron.")
    uit = []
    for symbool, minimum, maximum in (("XAU", Decimal("500"), Decimal("10000")), ("XAG", Decimal("5"), Decimal("500"))):
        regels = [m for m in metalen if isinstance(m, dict) and m.get("symbol") == symbool]
        if len(regels) != 1:
            raise RuntimeError(f"Reservekoers {symbool} ontbreekt of is dubbel.")
        try:
            bied, laat = (Decimal(str(regels[0][kant])) for kant in ("bid", "ask"))
        except (KeyError, InvalidOperation, TypeError, ValueError) as fout:
            raise RuntimeError(f"Ongeldige reservekoers voor {symbool}.") from fout
        if not (bied.is_finite() and laat.is_finite() and 0 < bied <= laat):
            raise RuntimeError(f"Ongeldige bied- of laatprijs voor {symbool}.")
        midden = (bied + laat) / 2
        if not minimum <= midden <= maximum or (laat - bied) / midden > Decimal("0.015"):
            raise RuntimeError(f"Reservekoers {symbool} ligt buiten de veiligheidsgrenzen.")
        uit.extend((midden, tijd))
    return (*uit, SOURCE_RESERVE)


def kies_koersen(nu=None):
    try:
        goud, goudtijd = haal_metaalprijs_usd_op(GOUD_USD_URL, "XAU", "goud", Decimal("500"), Decimal("10000"))
        zilver, zilvertijd = haal_metaalprijs_usd_op(ZILVER_USD_URL, "XAG", "zilver", Decimal("5"), Decimal("500"))
        controle_nu = nu or datetime.now(timezone.utc)
        for koers, tijdstip in ((goud, goudtijd), (zilver, zilvertijd)):
            if not koers.is_finite() or koers <= 0:
                raise RuntimeError("Ongeldige hoofdkoers.")
            controleer_koerstijd(tijdstip, controle_nu, 30 if markt_normaal_open(controle_nu) else None)
        return goud, goudtijd, zilver, zilvertijd, SOURCE_GOLD_API
    except (RuntimeError, ValueError, TypeError, AttributeError, InvalidOperation) as hoofd_fout:
        print(f"Hoofdbron niet bruikbaar: {hoofd_fout}")
    try:
        return standaard_bullion_paar(nu)
    except (RuntimeError, ValueError, TypeError, AttributeError, InvalidOperation) as reserve_fout:
        raise RuntimeError("Beide koersbronnen onbruikbaar; geen prijsupdate of publicatie.") from reserve_fout


def haal_usd_naar_eur_op():
    fouten = []
    for url, bron in WISSELKOERS_URLS:
        try:
            gegevens = haal_json_op(url)
            if str(gegevens.get("base", "")).upper() != "USD":
                raise RuntimeError("Onverwachte basisvaluta.")
            if str(gegevens.get("quote", "")).upper() != "EUR":
                raise RuntimeError("Onverwachte doelvaluta.")
            koers = Decimal(str(gegevens["rate"]))
            datum = str(gegevens.get("date", "onbekend"))
            if not Decimal("0.40") <= koers <= Decimal("1.50"):
                raise RuntimeError(f"De ontvangen USD/EUR-koers lijkt onwaarschijnlijk: {koers}.")
            return koers, datum, bron
        except (RuntimeError, KeyError, InvalidOperation, TypeError) as fout:
            fouten.append(f"{bron}: {fout}")
    raise RuntimeError("Geen geldige wisselkoers gevonden. " + " | ".join(fouten))


def bereken_prijzen(fijnprijs, percentages, gehaltes):
    prijzen = []
    for naam, gehalte, sleutel, factor in gehaltes:
        metaalwaarde = fijnprijs * factor
        marge = metaalwaarde * percentages[sleutel] / Decimal("100")
        inkoopprijs = max(Decimal("0"), metaalwaarde - marge)
        prijzen.append({"naam": naam, "gehalte": gehalte, "prijs": geld(inkoopprijs)})
    return prijzen


def laad_bestaande_historie() -> list[dict]:
    try:
        gegevens = haal_json_op(f"{HISTORY_URL}?v={int(time.time())}", pogingen=1)
        punten = gegevens.get("points", [])
        return punten if isinstance(punten, list) else []
    except Exception as fout:
        print(f"Geen bestaande koershistorie geladen: {fout}")
        return []


def werk_historie_bij(goud_usd: Decimal, zilver_usd: Decimal, nu: datetime, opnemen=True) -> list[dict]:
    grens = nu - timedelta(hours=24)
    geldige_punten = []

    for punt in laad_bestaande_historie():
        try:
            tijdstip = parse_iso_tijd(punt.get("timestamp"), "historie")
            goud = Decimal(str(punt["gold_usd_oz"]))
            zilver = Decimal(str(punt["silver_usd_oz"]))
        except Exception:
            continue
        if tijdstip >= grens:
            geldige_punten.append({
                "timestamp": tijdstip.isoformat(),
                "gold_usd_oz": str(goud),
                "silver_usd_oz": str(zilver),
            })

    if opnemen:
        geldige_punten.append({
            "timestamp": nu.isoformat(),
            "gold_usd_oz": str(goud_usd),
            "silver_usd_oz": str(zilver_usd),
        })

    geldige_punten.sort(key=lambda punt: punt["timestamp"])
    return geldige_punten[-120:]


def verandering_percentage(punten: list[dict], sleutel: str) -> Decimal:
    if len(punten) < 2:
        return Decimal("0")
    begin = Decimal(str(punten[0][sleutel]))
    einde = Decimal(str(punten[-1][sleutel]))
    if begin == 0:
        return Decimal("0")
    return (einde - begin) / begin * Decimal("100")


def maak_tabelregels(prijzen):
    return "\n".join(
        f'''<tr><td><strong>{html.escape(regel["naam"])}</strong><span>{html.escape(regel["gehalte"])}/1000</span></td><td>{regel["prijs"]}</td></tr>'''
        for regel in prijzen
    )


def maak_svg_chart(punten: list[dict], sleutel: str, lijnkleur: str, vulkleur: str) -> str:
    breedte, hoogte = 520, 210
    links, rechts, boven, onder = 58, 16, 18, 38
    plot_breedte = breedte - links - rechts
    plot_hoogte = hoogte - boven - onder

    waarden = [Decimal(str(punt[sleutel])) for punt in punten]
    if not waarden:
        waarden = [Decimal("0")]

    minimum = min(waarden)
    maximum = max(waarden)
    verschil = maximum - minimum
    marge = verschil * Decimal("0.15") if verschil else max(abs(maximum) * Decimal("0.005"), Decimal("0.1"))
    y_min = minimum - marge
    y_max = maximum + marge
    y_bereik = y_max - y_min or Decimal("1")

    def x_positie(index: int) -> float:
        if len(waarden) <= 1:
            return links + plot_breedte / 2
        return links + plot_breedte * index / (len(waarden) - 1)

    def y_positie(waarde: Decimal) -> float:
        verhouding = float((waarde - y_min) / y_bereik)
        return boven + plot_hoogte * (1 - verhouding)

    coordinaten = [(x_positie(i), y_positie(waarde)) for i, waarde in enumerate(waarden)]
    lijn = " ".join(("M" if i == 0 else "L") + f" {x:.2f} {y:.2f}" for i, (x, y) in enumerate(coordinaten))
    eerste_x, eerste_y = coordinaten[0]
    laatste_x, laatste_y = coordinaten[-1]
    vlak = f"M {eerste_x:.2f} {boven + plot_hoogte:.2f} L {eerste_x:.2f} {eerste_y:.2f} "
    vlak += " ".join(f"L {x:.2f} {y:.2f}" for x, y in coordinaten[1:])
    vlak += f" L {laatste_x:.2f} {boven + plot_hoogte:.2f} Z"

    raster = []
    labels = []
    for i in range(5):
        y = boven + plot_hoogte * i / 4
        waarde = y_max - y_bereik * Decimal(i) / Decimal(4)
        raster.append(f'<line x1="{links}" y1="{y:.2f}" x2="{breedte-rechts}" y2="{y:.2f}" class="grid"/>')
        labels.append(f'<text x="{links-10}" y="{y+4:.2f}" text-anchor="end" class="axis">{decimaal_nl(waarde, 2)}</text>')

    tijd_labels = []
    if punten:
        posities = sorted(set([0, max(0, (len(punten)-1)//3), max(0, 2*(len(punten)-1)//3), len(punten)-1]))
        for index in posities:
            tijdstip = parse_iso_tijd(punten[index]["timestamp"], "historie").astimezone(AMSTERDAM)
            tijd_labels.append(f'<text x="{x_positie(index):.2f}" y="{hoogte-10}" text-anchor="middle" class="axis">{tijdstip.strftime("%H:%M")}</text>')

    leegmelding = ""
    if len(punten) < 2:
        leegmelding = '<text x="260" y="106" text-anchor="middle" class="waiting">Grafiek bouwt zich op vanaf de volgende updates</text>'

    return f'''<svg viewBox="0 0 {breedte} {hoogte}" role="img" aria-label="Koersgrafiek over de afgelopen 24 uur">
        <defs><linearGradient id="fill-{sleutel}" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stop-color="{vulkleur}" stop-opacity="0.48"/><stop offset="100%" stop-color="{vulkleur}" stop-opacity="0.04"/></linearGradient></defs>
        {''.join(raster)}{''.join(labels)}{''.join(tijd_labels)}
        <path d="{vlak}" fill="url(#fill-{sleutel})"/>
        <path d="{lijn}" fill="none" stroke="{lijnkleur}" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"/>
        <circle cx="{laatste_x:.2f}" cy="{laatste_y:.2f}" r="4" fill="{lijnkleur}"/>
        {leegmelding}
    </svg>'''


def percentage_html(percentage: Decimal) -> str:
    if percentage > 0:
        css, pijl = "up", "▲"
    elif percentage < 0:
        css, pijl = "down", "▼"
    else:
        css, pijl = "flat", "•"
    return f'<span class="change {css}">{pijl} {decimaal_nl(abs(percentage), 2)}%</span>'


def maak_html(goudprijzen, zilverprijzen, historie, goud_usd, zilver_usd, bijgewerkt, koers_tijd, koersbron):
    goudregels = maak_tabelregels(goudprijzen)
    zilverregels = maak_tabelregels(zilverprijzen)
    goud_chart = maak_svg_chart(historie, "gold_usd_oz", "#c99200", "#f4e4b9")
    zilver_chart = maak_svg_chart(historie, "silver_usd_oz", "#92989d", "#eceeef")
    goud_pct = verandering_percentage(historie, "gold_usd_oz")
    zilver_pct = verandering_percentage(historie, "silver_usd_oz")
    bijgewerkt_tekst = bijgewerkt.astimezone(AMSTERDAM).strftime("%d-%m-%Y om %H:%M")
    koers_tekst = koers_tijd.astimezone(AMSTERDAM).strftime("%d-%m-%Y om %H:%M")
    oud = bijgewerkt - koers_tijd > timedelta(minutes=45)
    status_tekst = "Laatste beschikbare koers" if oud else "Actuele koers"
    bronnoot = (' · <a href="https://standardbullion.com/market-data">Data by Standard Bullion</a>'
                ' · 24u-grafieken tonen de historie van de hoofdbron.') if koersbron == SOURCE_RESERVE else ""
    goud_verandering = "" if koersbron == SOURCE_RESERVE else percentage_html(goud_pct)
    zilver_verandering = "" if koersbron == SOURCE_RESERVE else percentage_html(zilver_pct)

    return f'''<!doctype html>
<html lang="nl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex,nofollow,noarchive">
<meta name="description" content="Actuele indicatieve goud- en zilverinkoopprijzen bij Roona.">
<title>Actuele goud- en zilverinkoopprijzen | Roona</title>
<script>
(function() {{
    function planVolgendeVerversing() {{
        const nu = new Date();
        const verversMinuten = [2, 17, 32, 47];

        let volgende = new Date(nu);
        const volgendeMinuut = verversMinuten.find(
            minuut => minuut > nu.getMinutes()
        );

        if (volgendeMinuut !== undefined) {{
            volgende.setMinutes(volgendeMinuut, 0, 0);
        }} else {{
            volgende.setHours(volgende.getHours() + 1);
            volgende.setMinutes(2, 0, 0);
        }}

        const wachttijd = volgende.getTime() - nu.getTime();

        setTimeout(function() {{
            const url = new URL(window.location.href);
            url.searchParams.set("refresh", Date.now().toString());
            window.location.replace(url.toString());
        }}, wachttijd);
    }}

    planVolgendeVerversing();
}})();
</script>
<style>
:root{{--paper:#f7f4ee;--paper-2:#fbf9f5;--ink:#151b19;--muted:#626864;--line:#ded7cc;--gold:#cc9708;--gold-soft:#f6ecd5;--silver:#989da1;--silver-soft:#eceeef;--green:#15843c;--red:#d7352b;--dark:#06221d}}
*{{box-sizing:border-box}}
html,body{{margin:0;min-height:100%;background:radial-gradient(circle at 12% 4%,#fff 0,#faf8f4 35%,#f5f1ea 100%);color:var(--ink);font-family:Arial,Helvetica,sans-serif;line-height:1.45}}
body{{padding-top:22px}}
.page{{width:min(1120px,calc(100% - 32px));margin:0 auto}}
.hero{{display:block;padding:0 2px 18px}}
h1{{max-width:610px;margin:0 0 16px;font:500 clamp(42px,5.1vw,61px)/1.03 Georgia,"Times New Roman",serif;letter-spacing:-.035em;color:#0f2521}}
.intro{{max-width:610px;margin:0;color:#4e5552;font-size:16px;line-height:1.75}}
.status{{display:inline-flex;align-items:center;gap:10px;margin-top:15px;padding:8px 14px;border-radius:999px;background:#e8eee5;color:#285f39;font-size:14px;font-weight:700}}
.status:before{{content:"";width:9px;height:9px;border-radius:50%;background:#208443}}
.notice{{display:grid;grid-template-columns:52px 1fr;gap:18px;align-items:center;margin:0 0 16px;padding:17px 22px;border:1px solid #e2c779;border-radius:15px;background:rgba(255,252,246,.72)}}
.notice-icon{{width:46px;height:46px;display:grid;place-items:center;color:var(--gold)}}
.notice-icon svg{{width:38px;height:38px}}
.notice strong{{display:block;margin-bottom:3px;font-size:16px}}
.notice span{{display:block;color:#626765;font-size:14px}}
.layout{{display:grid;grid-template-columns:minmax(0,1.55fr) minmax(330px,.92fr);gap:34px;align-items:start}}
.tables{{display:grid;gap:13px}}
.table-card,.chart-card{{overflow:hidden;border:1px solid var(--line);border-radius:18px;background:rgba(255,255,255,.78);box-shadow:0 8px 23px rgba(25,31,28,.08)}}
.table-card{{padding:7px}}
table{{width:100%;border-collapse:collapse;overflow:hidden;border-radius:13px;background:rgba(255,255,255,.82)}}
th{{height:54px;padding:12px 20px;text-align:left;text-transform:uppercase;font-size:12px;font-weight:600;letter-spacing:.01em}}
th:last-child,td:last-child{{text-align:right}}
.gold-head th{{background:linear-gradient(90deg,#f4ead1 0%,#fbf8f1 100%)}}
.silver-head th{{background:linear-gradient(90deg,#e8ebed 0%,#f8f9f9 100%)}}
.metal-label{{display:flex;align-items:center;gap:13px}}
.metal-badge{{width:39px;height:39px;display:grid;place-items:center;border-radius:50%;color:#fff;font-size:19px;font-weight:700}}
.gold-badge{{background:linear-gradient(145deg,#e8b313,#c78d00)}}
.silver-badge{{background:linear-gradient(145deg,#b9bdc0,#858b90)}}
td{{height:56px;padding:9px 20px;border-top:1px solid #e8e2d9}}
td strong{{display:block;font-size:17px;line-height:1.18}}
td span{{display:block;margin-top:2px;color:var(--muted);font-size:12px}}
td:last-child{{font-size:20px;font-weight:700;white-space:nowrap}}
.market-title{{margin:13px 0 14px;font-size:20px;line-height:1.2}}
.charts{{display:grid;gap:17px}}
.chart-card{{padding:19px 16px 11px;min-height:279px}}
.chart-top{{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-bottom:3px}}
.chart-name{{font-size:15px;font-weight:700}}
.quote{{font-size:16px;font-weight:700;white-space:nowrap}}
.change{{margin-left:7px;font-size:13px}}
.up{{color:var(--green)}}.down{{color:var(--red)}}.flat{{color:#777}}
.period{{display:inline-block;margin:2px 0 5px;padding:6px 12px;border-radius:999px;background:#f3e9d2;color:#b57d00;font-size:12px;font-weight:700}}
.silver-card .period{{background:#eceeef;color:#666d72}}
svg{{display:block;width:100%;height:auto}}
.grid{{stroke:#e7e2da;stroke-width:1}}.axis{{fill:#4f5552;font-size:12px}}.waiting{{fill:#777;font-size:13px}}
.info-bar{{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:30px;align-items:center;margin:18px 0 15px;padding:14px 24px;border:1px solid #dfd3c1;border-radius:15px;background:rgba(255,255,255,.48)}}
.info-text{{display:flex;align-items:center;gap:13px;color:#5b605d;font-size:13px}}
.info-symbol{{width:32px;height:32px;display:grid;place-items:center;flex:0 0 auto;border:2px solid #a89058;border-radius:50%;color:#9c8143;font:700 20px Georgia,serif}}
.updated{{padding-left:34px;border-left:1px solid #ddd1bf;font-size:14px;font-weight:700;white-space:nowrap}}
.footer{{margin-top:0;background:linear-gradient(90deg,#082720,#06211d 55%,#041c18);color:#f2e4bf}}
.footer-inner{{width:min(1120px,calc(100% - 32px));margin:auto;display:grid;grid-template-columns:repeat(3,1fr);padding:27px 5px;gap:0}}
.trust{{display:flex;gap:14px;padding:0 29px;border-right:1px solid rgba(218,178,82,.34)}}
.trust:first-child{{padding-left:16px}}.trust:last-child{{border-right:0}}
.trust-icon{{width:34px;height:34px;display:grid;place-items:center;flex:0 0 auto;color:#d9a51a;font-size:26px}}
.trust strong{{display:block;margin-bottom:3px;font-size:14px}}
.trust span{{display:block;color:#c7c9c2;font-size:13px}}
@media(max-width:820px){{
  .layout{{grid-template-columns:minmax(0,1.35fr) minmax(285px,.9fr);gap:20px}}
  .page,.footer-inner{{width:min(100% - 20px,1120px)}}
  td,th{{padding-left:13px;padding-right:13px}}
  td:last-child{{font-size:18px}}
  .chart-card{{padding-left:12px;padding-right:12px}}
}}
@media(max-width:700px){{
  body{{padding-top:13px}}
  .page{{width:min(100% - 16px,1120px)}}
  .hero{{display:block;padding-bottom:15px}}
  h1{{max-width:none;padding-right:0;font-size:36px}}
  .intro{{padding-right:0;font-size:15px}}
  .notice{{grid-template-columns:42px 1fr;padding:14px;gap:12px;align-items:start}}
  .notice-icon{{width:40px;height:40px}}
  .layout{{grid-template-columns:1fr;gap:16px}}
  .market-title{{margin-top:2px}}
  .charts{{grid-template-columns:1fr}}
  .chart-card{{min-height:0}}
  th{{height:48px;padding:10px 12px;font-size:11px}}
  td{{height:51px;padding:8px 12px}}
  td strong{{font-size:16px}}
  td:last-child{{font-size:18px}}
  .metal-badge{{width:33px;height:33px;font-size:16px}}
  .info-bar{{grid-template-columns:1fr;gap:11px;padding:14px 16px}}
  .updated{{padding:11px 0 0;border-left:0;border-top:1px solid #ddd1bf;white-space:normal}}
  .footer-inner{{grid-template-columns:1fr;gap:18px;padding:24px 16px}}
  .trust,.trust:first-child{{padding:0;border-right:0}}
}}
</style>
</head>
<body>
<main class="page">
<header class="hero">
  <div>
    <h1>Actuele goud- en zilverinkoopprijzen</h1>
    <p class="intro">Onderstaande prijzen zijn indicatief. Goud wordt per gram weergegeven en zilver per kilogram. De definitieve waarde wordt vastgesteld na controle van gewicht en gehalte.</p>
    <div class="status" id="roona-koersstatus">{status_tekst}</div>
  </div>
</header>
<section class="notice">
  <div class="notice-icon" aria-hidden="true"><svg viewBox="0 0 48 48" fill="none"><path d="M24 4 39 10v11c0 10-6.2 18.3-15 23-8.8-4.7-15-13-15-23V10L24 4Z" stroke="currentColor" stroke-width="3"/><path d="m17 23 5 5 10-11" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/></svg></div>
  <div><strong>Onze inkoopprijzen worden doorlopend afgestemd op de actuele marktbewegingen van goud en zilver.</strong><span>De grafieken tonen uitsluitend het internationale koersverloop per troy ounce.</span></div>
</section>
<div class="layout">
  <section class="tables">
    <div class="table-card"><table><thead class="gold-head"><tr><th><span class="metal-label"><span class="metal-badge gold-badge">▰</span>Goudgehalte</span></th><th>Inkoopprijs per gram</th></tr></thead><tbody>{goudregels}</tbody></table></div>
    <div class="table-card"><table><thead class="silver-head"><tr><th><span class="metal-label"><span class="metal-badge silver-badge">▰</span>Zilvergehalte</span></th><th>Inkoopprijs per kilogram</th></tr></thead><tbody>{zilverregels}</tbody></table></div>
  </section>
  <aside>
    <h2 class="market-title">Marktbewegingen (troy ounce)</h2>
    <div class="charts">
      <div class="chart-card"><div class="chart-top"><span class="chart-name">Goud (troy oz)</span><span class="quote">{usd_per_ounce(goud_usd)} {goud_verandering}</span></div><span class="period">24u</span>{goud_chart}</div>
      <div class="chart-card silver-card"><div class="chart-top"><span class="chart-name">Zilver (troy oz)</span><span class="quote">{usd_per_ounce(zilver_usd)} {zilver_verandering}</span></div><span class="period">24u</span>{zilver_chart}</div>
    </div>
  </aside>
</div>
<section class="info-bar"><div class="info-text"><span class="info-symbol">i</span><span>Koersen kunnen gedurende de dag wijzigen. De uiteindelijke uitbetaling volgt na controle en analyse.</span></div><div class="updated">Laatst bijgewerkt: {bijgewerkt_tekst}<br>Koerstijd: <time id="roona-koerstijd" datetime="{koers_tijd.isoformat()}">{koers_tekst}</time>{bronnoot}</div></section>
<p id="roona-koerswaarschuwing" role="status" {"" if oud else "hidden"}>Deze koersen zijn ouder dan 45 minuten. Vraag ons naar de actuele inkoopprijs.</p>
<script>
(function () {{
  const tijd = document.getElementById('roona-koerstijd');
  const melding = document.getElementById('roona-koerswaarschuwing');
  const label = document.getElementById('roona-koersstatus');
  function toonKoersleeftijd() {{
    const epoch = Date.parse(tijd.dateTime);
    if (!Number.isFinite(epoch) || Date.now() - epoch > 45 * 60 * 1000) {{
      melding.hidden = false;
      label.textContent = 'Laatste beschikbare koers';
    }}
  }}
  toonKoersleeftijd();
  setInterval(toonKoersleeftijd, 60000);
}})();
</script>
</main>
<footer class="footer"><div class="footer-inner">
  <div class="trust"><span class="trust-icon">♢</span><div><strong>Betrouwbaar &amp; transparant</strong><span>Eerlijke inkoop, duidelijke prijzen</span></div></div>
  <div class="trust"><span class="trust-icon">⚖</span><div><strong>Actuele marktprijzen</strong><span>Dagelijks afgestemd op de markt</span></div></div>
  <div class="trust"><span class="trust-icon">✹</span><div><strong>Ervaring &amp; vakbekwaam</strong><span>Jarenlange expertise in edelmetalen</span></div></div>
</div></footer>
</body></html>'''

def main() -> None:
    goudmarges = laad_margepercentages("ROONA_MARGES_JSON", GOUD_GEHALTES)
    zilvermarges = laad_margepercentages("ROONA_ZILVER_MARGES_JSON", ZILVER_GEHALTES)

    goud_usd, goud_koers_tijd, zilver_usd, zilver_koers_tijd, koersbron = kies_koersen()
    koers_tijd = min(goud_koers_tijd, zilver_koers_tijd)
    usd_naar_eur, wisselkoersdatum, wisselkoersbron = haal_usd_naar_eur_op()

    fijn_goud_eur_per_gram = goud_usd * usd_naar_eur / TROY_OUNCE_IN_GRAM
    fijn_zilver_eur_per_kilo = zilver_usd * usd_naar_eur / TROY_OUNCE_IN_GRAM * GRAM_PER_KILO

    if not Decimal("10") <= fijn_goud_eur_per_gram <= Decimal("500"):
        raise RuntimeError(f"De berekende goudprijs lijkt onwaarschijnlijk: {fijn_goud_eur_per_gram} EUR/g.")
    if not Decimal("100") <= fijn_zilver_eur_per_kilo <= Decimal("10000"):
        raise RuntimeError(f"De berekende zilverprijs lijkt onwaarschijnlijk: {fijn_zilver_eur_per_kilo} EUR/kg.")

    goudprijzen = bereken_prijzen(fijn_goud_eur_per_gram, goudmarges, GOUD_GEHALTES)
    zilverprijzen = bereken_prijzen(fijn_zilver_eur_per_kilo, zilvermarges, ZILVER_GEHALTES)
    bijgewerkt = datetime.now(timezone.utc)
    historie = werk_historie_bij(goud_usd, zilver_usd, bijgewerkt, opnemen=koersbron != SOURCE_RESERVE)

    OUTPUT_MAP.mkdir(parents=True, exist_ok=True)
    (OUTPUT_MAP / "index.html").write_text(maak_html(goudprijzen, zilverprijzen, historie, goud_usd, zilver_usd, bijgewerkt, koers_tijd, koersbron), encoding="utf-8")
    (OUTPUT_MAP / "robots.txt").write_text("User-agent: *\nDisallow: /\n", encoding="utf-8")
    (OUTPUT_MAP / ".nojekyll").write_text("", encoding="utf-8")
    (OUTPUT_MAP / "history.json").write_text(json.dumps({"updated_at": bijgewerkt.isoformat(), "points": historie}, indent=2, ensure_ascii=False), encoding="utf-8")
    (OUTPUT_MAP / "data.json").write_text(json.dumps({
        "updated_at": bijgewerkt.isoformat(),
        "gold_quote_time": goud_koers_tijd.isoformat(),
        "silver_quote_time": zilver_koers_tijd.isoformat(),
        "price_source": koersbron,
        "price_source_url": "https://standardbullion.com/market-data" if koersbron == SOURCE_RESERVE else "https://gold-api.com/",
        "price_basis": "midpoint" if koersbron == SOURCE_RESERVE else "provider_spot",
        "exchange_rate_date": wisselkoersdatum,
        "exchange_rate_source": wisselkoersbron,
        "gold_spot_usd_per_troy_ounce": str(goud_usd),
        "silver_spot_usd_per_troy_ounce": str(zilver_usd),
        "gold_unit": "per_gram",
        "silver_unit": "per_kilogram",
        "gold_prices": goudprijzen,
        "silver_prices": zilverprijzen,
    }, indent=2, ensure_ascii=False), encoding="utf-8")

    print(f"Roona-prijspagina gemaakt; koersbron: {koersbron}, koerstijd: {koers_tijd.isoformat()}.")
    print(f"Fijn goud: {geld(fijn_goud_eur_per_gram)} per gram.")
    print(f"Fijn zilver: {geld(fijn_zilver_eur_per_kilo)} per kilogram.")
    print(f"Historische koerspunten: {len(historie)}.")


if __name__ == "__main__":
    main()
