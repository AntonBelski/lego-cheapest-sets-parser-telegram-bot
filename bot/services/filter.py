from __future__ import annotations

import re
from typing import Optional

# Terms that indicate a replica / fake / knock-off brand instead of original LEGO
REPLICA_KEYWORDS: tuple[str, ...] = (
    "lepin",
    "mould king",
    "mouldking",
    "cada ",
    "cobi ",
    "mega bloks",
    "megabloks",
    "sluban",
    "qman",
    "xingbao",
    "bela ",
    "decool",
    "sy block",
    "sembo",
    "wange",
    "kompatybilne z lego",
    "kompatybilny z lego",
    "compatible with lego",
    "zamiennik lego",
    "klocki typu lego",
    "klocki a'la lego",
    "klocki ala lego",
    "not lego",
    "replika",
    "podróbka",
    "podrobka",
    "jak lego",
    "jak klocki lego",
    "w stylu lego",
    "na wzór lego",
    "wzór lego",
    "nieoryginalne",
    "klon lego",
    "odpowiednik",
    "zamiennik",
    "inny-producent",
    "inny producent",
    "kompatibel",
    "nachbau",
    "baustein",
    "bausteine",
    "klemmbausteine",
    "passt lego",
    "passt zu lego",
    "moc ",
    "custom moc",
    "aliexpress",
)

# Terms that indicate the listing is NOT a complete LEGO set (e.g. empty box, instructions, LED kit, display case, minifigs excluded)
PARTIAL_OR_ACCESSORY_KEYWORDS: tuple[str, ...] = (
    "puste pudełko",
    "samo pudełko",
    "tylko pudełko",
    "empty box",
    "box only",
    "leerkarton",
    "nur karton",
    "nur ovp",
    "sama instrukcja",
    "tylko instrukcja",
    "instrukcja obsługi",
    "instructions only",
    "instruction only",
    "manual only",
    "bauanleitung",
    "nur anleitung",
    "bez figurek",
    "brak figurek",
    "bez minifigurek",
    "brak minifigurek",
    "no minifigures",
    "no minifigs",
    "without minifigures",
    "keine minifiguren",
    "ohne minifiguren",
    "ohne figuren",
    "nur bauen",
    "nur aschenputtel",
    "same figurki",
    "tylko figurki",
    "minifigurki z zestawu",
    "minifigurka z zestawu",
    "lego minifigures",
    "lego minifigure",
    "minifigures ",
    "minifigurki ",
    "minifigurka ",
    "minifiguren",
    "oświetlenie led",
    "oświetlenie do",
    "podświetlenie",
    "zestaw oświetlenia",
    "zestaw led",
    "led do lego",
    "led light kit",
    "light kit",
    "lighting kit",
    "light my bricks",
    "lmb 2.0",
    "beleuchtung",
    "beleuchtungsset",
    "briksmax",
    "lightailing",
    "gablota",
    "gablotka",
    "witryna",
    "ekspozytor",
    "podstawka do",
    "stojak do",
    "ramka do",
    "do zestawu lego",
    "für lego",
    "for lego",
    "for 213",
    "für 213",
    "drewlandia",
    "blacked brick",
    "wicked brick",
    "brickbox",
    "display case",
    "display box",
    "display stand",
    "dustproof",
    "dust cover",
    "acrylic",
    "acryl",
    "plexiglas",
    "plexi",
    "showcase",
    "vitrine",
    "schaukasten",
    "uchwyt ścienny",
    "wall mount",
    "naklejki do",
    "arkusz naklejek",
    "sticker sheet",
    "woreczek nr",
    "woreczki nr",
    "części z zestawu",
    "incomplete",
    "niekompletny",
    "brakuje",
    "skianzug",
    "schneeanzug",
    "snowsuit",
    "lego tec",
    "lego wear",
)

# Terms indicating Open Box with Sealed Bags (explicitly allowed by user!)
OPEN_BOX_SEALED_BAGS_PATTERNS: tuple[str, ...] = (
    "woreczki zamknięte",
    "woreczki fabrycznie zamknięte",
    "worki zamknięte",
    "worki fabrycznie zamknięte",
    "torebki zamknięte",
    "woreczki nierozpakowane",
    "woreczki zaplombowane",
    "sealed bags",
    "bags sealed",
    "all bags sealed",
    "factory sealed bags",
    "unopened bags",
    "otwarte pudełko, woreczki",
    "pudełko otwarte, woreczki",
    "open box, sealed",
    "open box sealed",
)

# Terms indicating Used / Pre-built condition (rejected unless open-box with sealed bags)
USED_KEYWORDS: tuple[str, ...] = (
    "używany",
    "używane",
    "używana",
    "złożony",
    "raz złożony",
    "poskładany",
    "zbudowany",
    "rozłożony",
    "used",
    "pre-owned",
    "second hand",
    "built once",
    "already built",
    "neuwertig",
    "gebraucht",
    "stan dobry",
    "stan bardzo dobry",
)


def contains_set_number(text: str, set_number: str) -> bool:
    """
    Ensure the exact LEGO set number appears as a distinct number in the title/URL
    (e.g. '10316' matches 'LEGO 10316' or '10316-1', but NOT '103165' or '210316').
    """
    esc = re.escape(str(set_number).strip())
    pattern = rf"(?<!\d){esc}(?:-\d)?(?!\d)"
    return bool(re.search(pattern, text or "", flags=re.IGNORECASE))


def is_authentic_and_complete_set(
    title: str,
    description: str = "",
    set_number: str = "",
    msrp_pln: Optional[float] = None,
    item_price_pln: Optional[float] = None,
) -> bool:
    """
    Verify that the offer is:
    1) For the requested LEGO set number
    2) An original LEGO set (not a replica/knock-off)
    3) A full set (not box-only, instructions-only, LED kit, or missing minifigures)
    4) Not suspiciously priced like a single minifigure/manual (< 15% of MSRP when MSRP is known)
    """
    combined = f"{title} {description}".lower()

    if set_number and not contains_set_number(combined, set_number):
        return False

    for kw in REPLICA_KEYWORDS:
        if kw in combined:
            return False
    if re.search(r"(?<![a-ząćęłńóśźż])nie\s+lego\b", combined):
        return False

    for kw in PARTIAL_OR_ACCESSORY_KEYWORDS:
        if kw in combined:
            return False

    # Sanity check against tiny accessories/manuals/minifig lots slipping through when MSRP is known
    if msrp_pln and msrp_pln > 100 and item_price_pln is not None:
        if item_price_pln < (msrp_pln * 0.35):
            return False

    return True


_NEGATION_PREFIX_RE = re.compile(
    r"(?<![a-ząćęłńóśźżäöüß])"
    r"(?:nie|nigdy|not|never|nicht)"
    r"(?:\s+(?:był|była|było|były|jest|są|been|was|were|ist|war))?"
    r"(?:\s+(?:nigdy|wcześniej|ani\s+razu|raz))?"
    r"\s+$"
)


def _contains_unnegated_used_keyword(text: str, kw: str) -> bool:
    """
    Match `kw` on Polish/German/English word boundaries so compounds like
    'nieużywany' / 'unused' / 'niezłożony' / 'ungebraucht' / 'focused' never
    false-positive, and ignore matches immediately preceded by negation phrases
    like 'nie używany', 'nie był złożony', or 'never used'.
    """
    pattern = rf"(?<![a-ząćęłńóśźżäöüß]){re.escape(kw)}(?![a-ząćęłńóśźżäöüß])"
    for match in re.finditer(pattern, text):
        prefix = text[max(0, match.start() - 32) : match.start()]
        if not _NEGATION_PREFIX_RE.search(prefix):
            return True
    return False


def classify_condition(
    title: str,
    description: str = "",
    raw_condition: str = "",
) -> Optional[str]:
    """
    Classify the item condition according to the user's rules:
    - Returns "New (Sealed)" for brand new factory-sealed sets.
    - Returns "New (Open Box, Sealed Bags)" if the box was opened/damaged but bags are sealed.
    - Returns None if the set is used/built.
    """
    combined = f"{title} {description} {raw_condition}".lower()

    # Check if it's explicitly Open Box with Sealed Bags first
    for pat in OPEN_BOX_SEALED_BAGS_PATTERNS:
        if pat in combined:
            return "New (Open Box, Sealed Bags)"

    # Also detect combinations like ("otwarte pudełko" or "open box") AND ("woreczki" or "bags" + "zamknięte"/"nowe"/"sealed")
    has_open_box = any(
        p in combined
        for p in ("otwarte pudełko", "pudełko otwarte", "open box", "opened box", "uszkodzone pudełko")
    )
    has_sealed_bags = any(
        p in combined
        for p in (
            "zamknięte",
            "fabrycznie",
            "nierozpakowane",
            "sealed",
            "unopened",
            "nowe woreczki",
        )
    )
    if has_open_box and has_sealed_bags:
        return "New (Open Box, Sealed Bags)"

    # Reject if used keywords appear (and not overridden by sealed bags above)
    for kw in USED_KEYWORDS:
        if _contains_unnegated_used_keyword(combined, kw):
            return None

    # Check raw marketplace condition tags
    raw_lower = (raw_condition or "").strip().lower()
    if raw_lower in (
        "used",
        "używany",
        "używane",
        "zadowalający",
        "dobry",
        "bardzo dobry",
        "good",
        "very_good",
        "satisfactory",
        "3000",  # eBay Used condition ID
    ):
        return None

    if raw_lower in ("1500", "new other", "new_without_tags", "nowy bez metki"):
        return "New (Open Box, Sealed Bags)"

    return "New (Sealed)"


def is_valid_offer_url(url: str) -> bool:
    """
    Reject links to lego.com promo/general pages or generic marketplace homepages/search pages
    that are not specific item/offer pages. Allow direct lego.com/<locale>/product/<slug> URLs.
    """
    u = (url or "").strip().lower()
    if not u.startswith(("http://", "https://")):
        return False
    bad_fragments = (
        "lego-offers-promotions",
        "/szukaj",
        "/search?",
        ";szukaj-",
        "allegro.pl/kategoria/",
        "allegro.pl/listing",
        "rebrickable.com",
    )
    if any(b in u for b in bad_fragments):
        return False
    if "lego.com/" in u or "shop.lego.com/" in u:
        return bool(re.search(r"lego\.com/[a-z]{2}-[a-z]{2}/product/[^/?#]+", u))
    return True
