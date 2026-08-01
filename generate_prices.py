import json
import os
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from pathlib import Path
from zoneinfo import ZoneInfo


OUTPUT_MAP = Path("public")

GOUD_USD_URL = "https://api.gold-api.com/price/XAU"
ZILVER_USD_URL = "https://api.gold-api.com/price/XAG"

WISSELKOERS_URLS = (
    ("https://api.frankfurter.dev/v2/rate/USD/EUR?providers=ECB", "ECB"),
    ("https://api.frankfurter.dev/v2/rate/USD/EUR", "Frankfurter"),
)

TROY_OUNCE_IN_GRAM = Decimal("31.1034768")
GRAM_PER_KILO = Decimal("1000")
AMSTERDAM = ZoneInfo("Europe/Amsterdam")

ROONA_LOGO_BASE64 = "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"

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
    return (
        f"€ {waarde:,.2f}"
        .replace(",", "X")
        .replace(".", ",")
        .replace("X", ".")
    )


def laad_margepercentages(
    secretnaam: str,
    gehaltes: tuple[tuple[str, str, str, Decimal], ...],
) -> dict[str, Decimal]:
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
        raise RuntimeError(
            f"{secretnaam} mist margepercentages voor: "
            + ", ".join(sorted(ontbrekend))
        )

    if onbekend:
        raise RuntimeError(
            f"{secretnaam} bevat onbekende velden: "
            + ", ".join(sorted(onbekend))
        )

    percentages: dict[str, Decimal] = {}

    for sleutel in verwachte_sleutels:
        try:
            percentage = Decimal(str(gegevens[sleutel]))
        except (InvalidOperation, TypeError) as fout:
            raise RuntimeError(
                f"Het margepercentage voor {sleutel} in {secretnaam} is ongeldig."
            ) from fout

        if not Decimal("0") <= percentage < Decimal("100"):
            raise RuntimeError(
                f"Het margepercentage voor {sleutel} valt buiten 0–100%."
            )

        percentages[sleutel] = percentage

    return percentages


def haal_json_op(url: str, pogingen: int = 3) -> dict:
    laatste_fout: Exception | None = None

    for poging in range(1, pogingen + 1):
        verzoek = urllib.request.Request(
            url,
            headers={
                "User-Agent": "Roona-Metaalprijzen/2.0",
                "Accept": "application/json",
                "Cache-Control": "no-cache",
            },
        )

        try:
            with urllib.request.urlopen(verzoek, timeout=20) as antwoord:
                if antwoord.status != 200:
                    raise RuntimeError(
                        f"HTTP-status {antwoord.status} ontvangen van {url}"
                    )

                return json.loads(
                    antwoord.read().decode("utf-8"),
                    parse_float=Decimal,
                )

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

    raise RuntimeError(
        f"Online bron kon na {pogingen} pogingen niet worden gelezen: {url}. "
        f"Laatste fout: {laatste_fout}"
    )


def parse_iso_tijd(waarde: object, metaalnaam: str) -> datetime:
    if not isinstance(waarde, str) or not waarde.strip():
        raise RuntimeError(f"De {metaalnaam}koers bevat geen geldig tijdstip.")

    try:
        tijdstip = datetime.fromisoformat(
            waarde.strip().replace("Z", "+00:00")
        )
    except ValueError as fout:
        raise RuntimeError(
            f"Het tijdstip van de {metaalnaam}koers is ongeldig."
        ) from fout

    if tijdstip.tzinfo is None:
        tijdstip = tijdstip.replace(tzinfo=timezone.utc)

    return tijdstip.astimezone(timezone.utc)


def haal_metaalprijs_usd_op(
    url: str,
    symbool: str,
    metaalnaam: str,
    minimum: Decimal,
    maximum: Decimal,
) -> tuple[Decimal, datetime]:
    gegevens = haal_json_op(url)

    if str(gegevens.get("symbol", "")).upper() != symbool:
        raise RuntimeError(
            f"De {metaalnaam}bron leverde niet het symbool {symbool}."
        )

    if str(gegevens.get("currency", "USD")).upper() != "USD":
        raise RuntimeError(
            f"De {metaalnaam}bron leverde geen prijs in USD."
        )

    try:
        prijs = Decimal(str(gegevens["price"]))
    except (KeyError, InvalidOperation, TypeError) as fout:
        raise RuntimeError(
            f"De {metaalnaam}bron leverde geen geldige prijs."
        ) from fout

    if not minimum <= prijs <= maximum:
        raise RuntimeError(
            f"De ontvangen {metaalnaam}prijs lijkt onwaarschijnlijk: "
            f"{prijs} USD/oz."
        )

    return prijs, parse_iso_tijd(gegevens.get("updatedAt"), metaalnaam)


def haal_usd_naar_eur_op() -> tuple[Decimal, str, str]:
    fouten: list[str] = []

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
                raise RuntimeError(
                    f"De ontvangen USD/EUR-koers lijkt onwaarschijnlijk: {koers}."
                )

            return koers, datum, bron

        except (
            RuntimeError,
            KeyError,
            InvalidOperation,
            TypeError,
        ) as fout:
            fouten.append(f"{bron}: {fout}")

    raise RuntimeError("Geen geldige wisselkoers gevonden. " + " | ".join(fouten))


def bereken_prijzen(
    fijnprijs: Decimal,
    percentages: dict[str, Decimal],
    gehaltes: tuple[tuple[str, str, str, Decimal], ...],
) -> list[dict[str, str]]:
    prijzen: list[dict[str, str]] = []

    for naam, gehalte, sleutel, factor in gehaltes:
        metaalwaarde = fijnprijs * factor
        marge = metaalwaarde * percentages[sleutel] / Decimal("100")
        inkoopprijs = max(Decimal("0"), metaalwaarde - marge)

        prijzen.append(
            {
                "naam": naam,
                "gehalte": gehalte,
                "prijs": geld(inkoopprijs),
            }
        )

    return prijzen


def maak_tabelregels(prijzen: list[dict[str, str]]) -> str:
    return "\n".join(
        f"""
                    <tr>
                        <td>
                            <strong>{regel['naam']}</strong>
                            <span>{regel['gehalte']}/1000</span>
                        </td>
                        <td>{regel['prijs']}</td>
                    </tr>"""
        for regel in prijzen
    )


def maak_html(
    goudprijzen: list[dict[str, str]],
    zilverprijzen: list[dict[str, str]],
    bijgewerkt: datetime,
) -> str:
    goudregels = maak_tabelregels(goudprijzen)
    zilverregels = maak_tabelregels(zilverprijzen)

    bijgewerkt_tekst = bijgewerkt.astimezone(AMSTERDAM).strftime(
        "%d-%m-%Y om %H:%M"
    )

    return f"""<!doctype html>
<html lang="nl">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <meta name="robots" content="noindex,nofollow,noarchive">
    <meta name="description"
          content="Actuele indicatieve goud- en zilverinkoopprijzen bij Roona.">
    <title>Actuele goud- en zilverinkoopprijzen | Roona</title>
    <style>
        :root {{
            --background: #f3f0eb;
            --card: #ffffff;
            --text: #202327;
            --muted: #6c7075;
            --line: #e4ded4;
            --gold-light: #f3ead8;
            --silver-light: #eef1f4;
            --success: #347454;
        }}

        * {{ box-sizing: border-box; }}

        html, body {{
            margin: 0;
            min-height: 100%;
            background: var(--background);
            color: var(--text);
            font-family: Arial, Helvetica, sans-serif;
            line-height: 1.55;
        }}

        .page {{
            width: min(920px, calc(100% - 24px));
            margin: 24px auto;
        }}

        .card {{
            overflow: hidden;
            background: var(--card);
            border: 1px solid var(--line);
            border-radius: 20px;
            box-shadow: 0 18px 48px rgba(32, 35, 39, 0.09);
        }}

        .metal-line {{
            height: 5px;
            background: linear-gradient(
                90deg,
                #74531f,
                #c9a45b 42%,
                #d9dde2 58%,
                #777f89
            );
        }}

        .content {{ padding: 42px 48px 36px; }}

        .header {{
            display: flex;
            align-items: flex-start;
            justify-content: space-between;
            gap: 32px;
            margin-bottom: 22px;
        }}

        h1 {{
            margin: 0 0 10px;
            font-family: Georgia, "Times New Roman", serif;
            font-size: clamp(30px, 5vw, 46px);
            font-weight: 500;
            letter-spacing: -0.025em;
        }}

        h2 {{
            margin: 34px 0 8px;
            font-family: Georgia, "Times New Roman", serif;
            font-size: 28px;
            font-weight: 500;
        }}

        .intro {{
            max-width: 650px;
            margin: 0;
            color: var(--muted);
            font-size: 17px;
        }}

        .section-note {{
            margin: 0 0 14px;
            color: var(--muted);
            font-size: 14px;
        }}

        .logo {{
            width: 132px;
            max-width: 25vw;
            height: auto;
            flex: 0 0 auto;
        }}

        .status {{
            display: inline-flex;
            align-items: center;
            gap: 8px;
            margin: 4px 0 2px;
            padding: 7px 12px;
            color: var(--success);
            background: #eaf5ee;
            border-radius: 999px;
            font-size: 13px;
            font-weight: 700;
        }}

        .status::before {{
            content: "";
            width: 8px;
            height: 8px;
            border-radius: 50%;
            background: currentColor;
        }}

        .table-wrap {{
            overflow: hidden;
            border: 1px solid var(--line);
            border-radius: 14px;
        }}

        table {{
            width: 100%;
            border-collapse: collapse;
        }}

        th {{
            padding: 15px 20px;
            text-align: left;
            font-size: 14px;
        }}

        .gold-table th {{
            color: #4f4637;
            background: var(--gold-light);
        }}

        .silver-table th {{
            color: #40474f;
            background: var(--silver-light);
        }}

        th:last-child, td:last-child {{ text-align: right; }}

        td {{
            padding: 16px 20px;
            border-top: 1px solid var(--line);
            font-size: 17px;
        }}

        td strong {{
            display: block;
            font-weight: 700;
        }}

        td span {{
            display: block;
            margin-top: 1px;
            color: var(--muted);
            font-size: 13px;
        }}

        td:last-child {{
            color: #2f2a22;
            font-size: 19px;
            font-weight: 700;
            white-space: nowrap;
        }}

        tbody tr:hover {{ background: #fcfaf6; }}

        .footer {{
            display: flex;
            justify-content: space-between;
            gap: 24px;
            margin-top: 28px;
            padding-top: 22px;
            border-top: 1px solid var(--line);
            color: var(--muted);
            font-size: 13px;
        }}

        .footer p {{ margin: 0; }}

        .updated {{
            color: var(--text);
            font-weight: 700;
            white-space: nowrap;
        }}

        @media (max-width: 650px) {{
            .page {{
                width: min(100% - 12px, 920px);
                margin: 6px auto;
            }}

            .content {{ padding: 28px 20px 24px; }}
            .header {{ gap: 16px; }}
            .logo {{ width: 92px; }}
            .intro {{ font-size: 15px; }}
            th, td {{ padding: 14px; }}

            .footer {{
                flex-direction: column;
                gap: 10px;
            }}

            .updated {{ white-space: normal; }}
        }}
    </style>
</head>
<body>
    <main class="page">
        <section class="card">
            <div class="metal-line"></div>
            <div class="content">
                <header class="header">
                    <div>
                        <h1>Actuele goud- en zilverinkoopprijzen</h1>
                        <p class="intro">
                            Onderstaande prijzen zijn indicatief. Goud wordt per gram
                            weergegeven en zilver per kilogram. De definitieve waarde
                            wordt vastgesteld na controle van gewicht en gehalte.
                        </p>
                    </div>
                    <img
                        class="logo"
                        src="data:image/png;base64,{ROONA_LOGO_BASE64}"
                        alt="Roona">
                </header>

                <div class="status">Actuele koers</div>

                <h2>Goudinkoopprijzen</h2>
                <p class="section-note">Indicatieve inkoopprijs per gram.</p>
                <div class="table-wrap gold-table">
                    <table>
                        <thead>
                            <tr>
                                <th>Goudgehalte</th>
                                <th>Inkoopprijs per gram</th>
                            </tr>
                        </thead>
                        <tbody>
                            {goudregels}
                        </tbody>
                    </table>
                </div>

                <h2>Zilverinkoopprijzen</h2>
                <p class="section-note">Indicatieve inkoopprijs per kilogram.</p>
                <div class="table-wrap silver-table">
                    <table>
                        <thead>
                            <tr>
                                <th>Zilvergehalte</th>
                                <th>Inkoopprijs per kilogram</th>
                            </tr>
                        </thead>
                        <tbody>
                            {zilverregels}
                        </tbody>
                    </table>
                </div>

                <footer class="footer">
                    <p>
                        Koersen kunnen gedurende de dag wijzigen.
                        De uiteindelijke uitbetaling volgt na controle en analyse.
                    </p>
                    <p class="updated">
                        Laatst bijgewerkt: {bijgewerkt_tekst}
                    </p>
                </footer>
            </div>
        </section>
    </main>
</body>
</html>
"""


def main() -> None:
    goudmarges = laad_margepercentages(
        "ROONA_MARGES_JSON",
        GOUD_GEHALTES,
    )
    zilvermarges = laad_margepercentages(
        "ROONA_ZILVER_MARGES_JSON",
        ZILVER_GEHALTES,
    )

    goud_usd, goud_koers_tijd = haal_metaalprijs_usd_op(
        GOUD_USD_URL,
        "XAU",
        "goud",
        Decimal("500"),
        Decimal("10000"),
    )

    zilver_usd, zilver_koers_tijd = haal_metaalprijs_usd_op(
        ZILVER_USD_URL,
        "XAG",
        "zilver",
        Decimal("5"),
        Decimal("500"),
    )

    usd_naar_eur, wisselkoersdatum, wisselkoersbron = haal_usd_naar_eur_op()

    fijn_goud_eur_per_gram = (
        goud_usd * usd_naar_eur / TROY_OUNCE_IN_GRAM
    )

    fijn_zilver_eur_per_kilo = (
        zilver_usd
        * usd_naar_eur
        / TROY_OUNCE_IN_GRAM
        * GRAM_PER_KILO
    )

    if not Decimal("10") <= fijn_goud_eur_per_gram <= Decimal("500"):
        raise RuntimeError(
            "De berekende goudprijs lijkt onwaarschijnlijk: "
            f"{fijn_goud_eur_per_gram} EUR/g."
        )

    if not Decimal("100") <= fijn_zilver_eur_per_kilo <= Decimal("10000"):
        raise RuntimeError(
            "De berekende zilverprijs lijkt onwaarschijnlijk: "
            f"{fijn_zilver_eur_per_kilo} EUR/kg."
        )

    goudprijzen = bereken_prijzen(
        fijn_goud_eur_per_gram,
        goudmarges,
        GOUD_GEHALTES,
    )

    zilverprijzen = bereken_prijzen(
        fijn_zilver_eur_per_kilo,
        zilvermarges,
        ZILVER_GEHALTES,
    )

    bijgewerkt = datetime.now(timezone.utc)

    OUTPUT_MAP.mkdir(parents=True, exist_ok=True)

    (OUTPUT_MAP / "index.html").write_text(
        maak_html(goudprijzen, zilverprijzen, bijgewerkt),
        encoding="utf-8",
    )

    (OUTPUT_MAP / "robots.txt").write_text(
        "User-agent: *\nDisallow: /\n",
        encoding="utf-8",
    )

    (OUTPUT_MAP / ".nojekyll").write_text("", encoding="utf-8")

    (OUTPUT_MAP / "data.json").write_text(
        json.dumps(
            {
                "updated_at": bijgewerkt.isoformat(),
                "gold_quote_time": goud_koers_tijd.isoformat(),
                "silver_quote_time": zilver_koers_tijd.isoformat(),
                "exchange_rate_date": wisselkoersdatum,
                "exchange_rate_source": wisselkoersbron,
                "gold_unit": "per_gram",
                "silver_unit": "per_kilogram",
                "gold_prices": goudprijzen,
                "silver_prices": zilverprijzen,
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    print("Roona-prijspagina succesvol gemaakt.")
    print(f"Fijn goud: {geld(fijn_goud_eur_per_gram)} per gram.")
    print(f"Fijn zilver: {geld(fijn_zilver_eur_per_kilo)} per kilogram.")
    print(f"Aantal goudgehaltes: {len(goudprijzen)}.")
    print(f"Aantal zilvergehaltes: {len(zilverprijzen)}.")


if __name__ == "__main__":
    main()
