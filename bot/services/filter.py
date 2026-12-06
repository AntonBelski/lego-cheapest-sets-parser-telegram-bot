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
    "łuk naklejek",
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

# Structured website condition statuses (ignoring free-text item descriptions)
WEBSITE_USED_STATUSES: frozenset[str] = frozenset(
    {
        "used",
        "używany",
        "używane",
        "używana",
        "pre-owned",
        "second hand",
        "gebraucht",
        "zadowalający",
        "dobry",
        "bardzo dobry",
        "good",
        "very good",
        "very_good",
        "satisfactory",
        "acceptable",
        "for parts or not working",
        "uszkodzony",
        "u",
        "3000",
        "4000",
        "5000",
        "6000",
        "7000",
    }
)

WEBSITE_OPEN_BOX_STATUSES: frozenset[str] = frozenset(
    {
        "1500",
        "new other",
        "new (other)",
        "nowy (inny)",
        "new_without_tags",
        "nowy bez metki",
        "open box",
        "open_box",
    }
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


def classify_condition(
    title: str = "",
    description: str = "",
    raw_condition: str = "",
) -> Optional[str]:
    """
    Classify item condition strictly from the website's structured status (`raw_condition`),
    never from free-text item descriptions or titles:
    - Returns None when the website status indicates a used/damaged item.
    - Returns "New (Open Box, Sealed Bags)" for open-box / new-without-tags website statuses.
    - Returns "New (Sealed)" for new statuses (or empty when the query URL already filtered new-only).
    """
    raw_lower = (raw_condition or "").strip().lower()
    if raw_lower in WEBSITE_USED_STATUSES:
        return None
    if raw_lower in WEBSITE_OPEN_BOX_STATUSES:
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
