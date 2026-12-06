from __future__ import annotations

import logging
import re
from typing import Optional
from bs4 import BeautifulSoup

from bot.models import Offer
from bot.scrapers.base import BaseScraper, detect_currency, parse_price_number
from bot.services.currency import currency_converter
from bot.services.filter import (
    classify_condition,
    contains_set_number,
    is_authentic_and_complete_set,
)
from bot.services.http_client import http_client

logger = logging.getLogger(__name__)

NON_EU_KEYWORDS: tuple[str, ...] = (
    "united states",
    "stany zjednoczone",
    "usa",
    "canada",
    "kanada",
    "united kingdom",
    "wielka brytania",
    "uk",
    "great britain",
    "australia",
    "china",
    "chiny",
    "japan",
    "japonia",
    "hong kong",
    "hongkong",
    "korea",
    "tajwan",
    "taiwan",
    "turcja",
    "turkey",
    "izrael",
    "israel",
    "nowa zelandia",
    "new zealand",
    "switzerland",
    "szwajcaria",
    "schweiz",
    "norway",
    "norwegia",
)

_EBAY_REJECT_CONDITION_MARKERS: tuple[str, ...] = (
    "nowy: inny",
    "nowy (inny)",
    "new (other)",
    "new other",
    "open box",
    "otwarte",
    "używany",
    "używane",
    "używana",
    "used",
    "pre-owned",
    "gebraucht",
    "odnowiony",
    "refurbished",
    "uszkodzony",
    "for parts",
    "1500",
    "2000",
    "2500",
    "3000",
    "4000",
    "5000",
    "6000",
    "7000",
)

_EBAY_BRAND_NEW_STATUSES: frozenset[str] = frozenset(
    {
        "fabrycznie nowy",
        "nowy",
        "nowe",
        "brand new",
        "new",
        "neu",
        "neuf",
        "nuovo",
        "nuevo",
        "1000",
    }
)

_SHIPPING_ROW_KEYWORDS: tuple[str, ...] = (
    "wysyłk",
    "dostaw",
    "shipping",
    "versand",
    "postage",
    "delivery",
    "livraison",
    "spedizione",
    "envío",
)


def _is_non_eu_listing(text: str, currency: str) -> bool:
    if currency.upper() not in ("EUR", "PLN"):
        return True
    lower = (text or "").lower()
    for kw in NON_EU_KEYWORDS:
        if re.search(rf"(?<![a-z]){re.escape(kw)}(?![a-z])", lower):
            return True
    return False


def _is_ebay_brand_new_condition(cond_raw: str) -> bool:
    """
    Strictly enforce website Condition: New (`LH_ItemCondition=1000`), rejecting
    `Nowy: inny` (1500), Used (3000+), Refurbished, and For Parts statuses.
    """
    cleaned = (cond_raw or "").strip()
    if not cleaned:
        return True
    primary = re.split(r"[|·]", cleaned, maxsplit=1)[0].strip().lower()
    if not primary:
        return True
    if any(marker in primary for marker in _EBAY_REJECT_CONDITION_MARKERS):
        return False
    if primary in _EBAY_BRAND_NEW_STATUSES:
        return True
    return classify_condition(raw_condition=primary) == "New (Sealed)"


async def _parse_ebay_shipping_pln(ship_txt: str, default_curr: str) -> Optional[float]:
    """Parse real delivery cost from an eBay shipping text snippet, or None if unspecified."""
    cleaned = (ship_txt or "").strip()
    if not cleaned:
        return None
    if re.search(r"bezpłatna|darmowa|\bfree\b|kostenlos|gratuite|\bgratis\b", cleaned, flags=re.I):
        return 0.0
    if re.search(
        r"nie została określona|nie podano|not specified|odbiór osobisty|local pickup|selbstabholung",
        cleaned,
        flags=re.I,
    ):
        return None
    ship_num = parse_price_number(cleaned)
    if ship_num is None:
        return None
    ship_curr = detect_currency(cleaned, default=default_curr)
    return await currency_converter.to_pln(ship_num, ship_curr)


def _extract_ebay_seller_name(attr_rows: list[str]) -> str:
    """Extract seller username from `.s-card__attribute-row` metadata when available."""
    for row in attr_rows:
        if re.search(r"pozytywn|positive", row, flags=re.I):
            m = re.match(r"^([^\s(]+)\s+\d", row.strip())
            if m:
                return f"eBay: {m.group(1).strip()}"
    return "eBay Seller (ships to PL)"


class EbayScraper(BaseScraper):
    """
    Parser for ebay.pl (covering Polish & European Union eBay sellers shipping to Poland).
    Filters strictly to EU sellers (`LH_PrefLoc=3`), Buy It Now (`LH_BIN=1`), and
    website Condition: New (`LH_ItemCondition=1000`). Uses real delivery price when listed
    on eBay or leaves delivery unknown (`delivery_price_pln=None`).
    """

    source_name = "ebay.pl"

    async def fetch_offers(
        self,
        set_number: str,
        msrp_pln: Optional[float] = None,
        full_scan: bool = False,
    ) -> list[Offer]:
        urls_to_fetch: list[str] = []
        if full_scan:
            for page in (1, 2, 3):
                urls_to_fetch.append(
                    f"https://www.ebay.pl/sch/i.html?_nkw=LEGO+{set_number}"
                    f"&LH_ItemCondition=1000&LH_BIN=1&LH_PrefLoc=3&_sop=15&_ipg=120&_pgn={page}"
                )
            urls_to_fetch.append(
                f"https://www.ebay.pl/sch/i.html?_nkw=LEGO+{set_number}"
                f"&LH_ItemCondition=1000&LH_BIN=1&LH_PrefLoc=3&_sop=10&_ipg=120&_pgn=1"
            )
        else:
            # 15-minute run: check Newly Listed (_sop=10) AND Lowest Price+Shipping (_sop=15)
            urls_to_fetch = [
                f"https://www.ebay.pl/sch/i.html?_nkw=LEGO+{set_number}"
                f"&LH_ItemCondition=1000&LH_BIN=1&LH_PrefLoc=3&_sop=10&_ipg=120&_pgn=1",
                f"https://www.ebay.pl/sch/i.html?_nkw=LEGO+{set_number}"
                f"&LH_ItemCondition=1000&LH_BIN=1&LH_PrefLoc=3&_sop=15&_ipg=120&_pgn=1",
            ]

        offers: list[Offer] = []

        for url in urls_to_fetch:
            self._record_url(url)
            status, html, _ = await http_client.get_text(
                url,
                use_jina_html_on_block=False,
            )
            if status != 200 or not html:
                self._record_failure(f"HTTP {status} on {url}")
                continue

            page_offers, count_raw_items = await self._parse_ebay_html(
                html, set_number, msrp_pln
            )
            offers.extend(page_offers)

            # Stop pagination early if this page had fewer than 20 raw items
            if full_scan and count_raw_items < 20:
                break

        if offers:
            self.last_error = None
        return offers

    async def _build_offer_from_fields(
        self,
        *,
        idx: int,
        set_number: str,
        msrp_pln: Optional[float],
        title: str,
        href: str,
        price_raw: str,
        cond_raw: str,
        loc_text: str,
        ship_txt: str,
        store_name: str,
        img_url: Optional[str],
    ) -> Optional[Offer]:
        cleaned_title = re.sub(
            r"\s*(?:Otwiera się w nowym oknie lub nowej karcie|Opens in a new window or tab)\s*$",
            "",
            (title or "").strip(),
            flags=re.I,
        )
        cleaned_title = re.sub(
            r"^(?:Nowa oferta|New Listing)[:\s]*",
            "",
            cleaned_title,
            flags=re.I,
        ).strip()
        if not cleaned_title or "shop on ebay" in cleaned_title.lower():
            return None
        if "lego" not in cleaned_title.lower():
            return None
        if not contains_set_number(cleaned_title, set_number):
            return None

        clean_href = (href or "").split("?")[0].strip()
        if not clean_href or "/itm/" not in clean_href.lower():
            return None

        raw_price_text = (price_raw or "").strip()
        if not raw_price_text or " do " in raw_price_text.lower() or " to " in raw_price_text.lower():
            return None

        orig_price = parse_price_number(raw_price_text)
        if not orig_price:
            return None
        curr = detect_currency(raw_price_text, default="PLN")

        if _is_non_eu_listing(loc_text, curr):
            return None

        if not _is_ebay_brand_new_condition(cond_raw):
            return None

        item_price_pln = await currency_converter.to_pln(orig_price, curr)
        if not is_authentic_and_complete_set(
            title=cleaned_title,
            description=cond_raw,
            set_number=set_number,
            msrp_pln=msrp_pln,
            item_price_pln=item_price_pln,
        ):
            return None

        delivery_pln = await _parse_ebay_shipping_pln(ship_txt, curr)
        ext_id_match = re.search(r"/itm/(?:[^/]+/)?(\d+)", clean_href)
        ext_id = ext_id_match.group(1) if ext_id_match else f"ebay-{idx}"

        return Offer(
            set_number=set_number,
            title=cleaned_title,
            source=self.source_name,
            store_name=store_name,
            url=clean_href,
            external_id=ext_id,
            item_price_original=orig_price,
            currency_original=curr,
            item_price_pln=item_price_pln,
            delivery_price_pln=delivery_pln,
            delivery_is_estimated=False,
            delivery_time=(
                "EU / International (3-7 dni)"
                if delivery_pln is not None
                else "Shipping cost not specified on eBay"
            ),
            condition="New (Sealed)",
            image_url=img_url,
        )

    async def _parse_ebay_html(
        self,
        html: str,
        set_number: str,
        msrp_pln: Optional[float],
    ) -> tuple[list[Offer], int]:
        soup = BeautifulSoup(html, "lxml")
        offers: list[Offer] = []

        # Modern eBay search layout: `ul.srp-results li.s-card`
        cards = soup.select("ul.srp-results li.s-card")
        if cards:
            for idx, card in enumerate(cards):
                title_el = card.select_one(".s-card__title")
                link_el = card.select_one("a.s-card__link[href]")
                price_el = card.select_one(".s-card__price")
                if not title_el or not link_el or not price_el:
                    continue

                subtitle_el = card.select_one(".s-card__subtitle")
                cond_raw = subtitle_el.get_text(" ", strip=True) if subtitle_el else ""

                attr_rows = [
                    r.get_text(" ", strip=True)
                    for r in card.select(".s-card__attribute-row")
                ]
                loc_text = next(
                    (
                        r
                        for r in attr_rows
                        if re.match(r"^(?:z:|from\s|aus\s|lokalizacja:)", r.strip(), flags=re.I)
                    ),
                    "",
                )
                ship_txt = next(
                    (
                        r
                        for r in attr_rows
                        if "kupon" not in r.lower()
                        and "coupon" not in r.lower()
                        and any(kw in r.lower() for kw in _SHIPPING_ROW_KEYWORDS)
                    ),
                    "",
                )
                img_el = card.select_one("img.s-card__image, img[src]")
                img_url = str(img_el.get("src", "")) if img_el else None

                offer = await self._build_offer_from_fields(
                    idx=idx,
                    set_number=set_number,
                    msrp_pln=msrp_pln,
                    title=title_el.get_text(" ", strip=True),
                    href=str(link_el.get("href", "")),
                    price_raw=price_el.get_text(" ", strip=True),
                    cond_raw=cond_raw,
                    loc_text=loc_text,
                    ship_txt=ship_txt,
                    store_name=_extract_ebay_seller_name(attr_rows),
                    img_url=img_url,
                )
                if offer is not None:
                    offers.append(offer)
            return offers, len(cards)

        # Legacy eBay search layout fallback: `li.s-item, div.s-item__wrapper`
        items = soup.select("li.s-item, div.s-item__wrapper")
        for idx, item in enumerate(items):
            title_el = item.select_one(".s-item__title")
            link_el = item.select_one("a.s-item__link[href]")
            price_el = item.select_one(".s-item__price")
            if not title_el or not link_el or not price_el:
                continue

            subtitle_el = item.select_one(".s-item__subtitle, .SECONDARY_INFO")
            cond_raw = subtitle_el.get_text(" ", strip=True) if subtitle_el else ""
            loc_el = item.select_one(".s-item__location, .s-item__itemLocation")
            loc_text = loc_el.get_text(" ", strip=True) if loc_el else ""
            ship_el = item.select_one(".s-item__shipping, .s-item__logisticsCost")
            ship_txt = ship_el.get_text(" ", strip=True) if ship_el else ""
            img_el = item.select_one(".s-item__image-img, img")
            img_url = str(img_el.get("src", "")) if img_el else None

            offer = await self._build_offer_from_fields(
                idx=idx,
                set_number=set_number,
                msrp_pln=msrp_pln,
                title=title_el.get_text(" ", strip=True),
                href=str(link_el.get("href", "")),
                price_raw=price_el.get_text(" ", strip=True),
                cond_raw=cond_raw,
                loc_text=loc_text,
                ship_txt=ship_txt,
                store_name="eBay Seller (ships to PL)",
                img_url=img_url,
            )
            if offer is not None:
                offers.append(offer)

        return offers, len(items)
