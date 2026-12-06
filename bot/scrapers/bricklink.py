from __future__ import annotations

import logging
import re
from typing import Optional
from urllib.parse import quote

from bot.config import settings
from bot.models import Offer
from bot.scrapers.base import BaseScraper, detect_currency, parse_price_number
from bot.services.currency import currency_converter
from bot.services.http_client import http_client

logger = logging.getLogger(__name__)

EU_COUNTRIES: set[str] = {
    "austria", "at",
    "belgium", "be",
    "bulgaria", "bg",
    "croatia", "hr",
    "cyprus", "cy",
    "czech republic", "czechia", "cz",
    "denmark", "dk",
    "estonia", "ee",
    "finland", "fi",
    "france", "fr",
    "germany", "de",
    "greece", "gr",
    "hungary", "hu",
    "ireland", "ie",
    "italy", "it",
    "latvia", "lv",
    "lithuania", "lt",
    "luxembourg", "lu",
    "malta", "mt",
    "netherlands", "nl",
    "poland", "pl",
    "portugal", "pt",
    "romania", "ro",
    "slovakia", "sk",
    "slovenia", "si",
    "spain", "es",
    "sweden", "se",
}


class BricklinkScraper(BaseScraper):
    """
    Parser for bricklink.com for a specific LEGO set (`S={set_number}-1`):
    1) Resolves BrickLink internal item ID (`idItem`) from the set catalog page.
    2) Paginates through BrickLink's `catalogifs.ajax` JSON endpoint (`reg=-1` EU only,
       `ss=PL` ships to Poland, `cond=N&ii=0&ic=0&is=1`, `rpp=100&pi=1..N`).
    3) Converts native store inventory prices (`mInvSalePrice`) from EUR/USD/GBP/CZK/PLN
       directly to PLN via real-time NBP rates.
    4) Leaves delivery price as unknown (`delivery_price_pln=None`) because catalogifs.ajax
       does not expose shipping fees.
    """

    source_name = "bricklink.com"

    async def fetch_offers(
        self,
        set_number: str,
        msrp_pln: Optional[float] = None,
        full_scan: bool = False,
    ) -> list[Offer]:
        catalog_url = (
            f"https://www.bricklink.com/v2/catalog/catalogitem.page?S={set_number}-1"
        )
        # 1. Resolve BrickLink internal item ID (`idItem`) via fast JSON searchproduct.ajax
        #    (avoids AWS WAF HTTP 405 on catalogitem.page)
        search_ajax_url = (
            f"https://www.bricklink.com/ajax/clone/search/searchproduct.ajax"
            f"?q={set_number}-1&st=0&cond=&type=S&cat=&yf=0&yt=0&loc=&reg=0&ca=0"
            f"&ss=&pmt=&nmp=0&color=-1&min=0&max=0&minqty=0&nosuperlot=1"
            f"&incomplete=0&showempty=1&rpp=25&pi=1&ci=0"
        )
        self._record_url(search_ajax_url)
        item_id: Optional[str] = None
        set_title: str = f"LEGO {set_number}"

        s_status, s_payload = await http_client.get_json(
            search_ajax_url,
            headers={"Referer": catalog_url},
            prefer_cf_worker=True,
        )
        if s_status == 200 and isinstance(s_payload, dict):
            type_list = (s_payload.get("result") or {}).get("typeList") or []
            for t_entry in type_list:
                for it in t_entry.get("items") or []:
                    if str(it.get("strItemNo", "")).upper().startswith(f"{set_number}-"):
                        item_id = str(it.get("idItem"))
                        set_title = str(it.get("strItemName") or set_title).strip()
                        break

        # Fallback to catalogitem.page if searchproduct.ajax didn't return idItem
        if not item_id:
            self._record_url(catalog_url)
            status, html, _ = await http_client.get_text(
                catalog_url,
                use_jina_html_on_block=False,
                prefer_cf_worker=True,
            )
            if status != 200 or not html:
                self._record_failure(f"HTTP {status} on {catalog_url}")
                return []
            id_match = re.search(r"idItem\s*[:=]\s*['\"]?(\d+)['\"]?", html)
            if id_match:
                item_id = id_match.group(1)
            set_title_match = re.search(r"<title>([^<]+)</title>", html, flags=re.I)
            if set_title_match:
                set_title = set_title_match.group(1).split("|")[0].strip()

        offers: list[Offer] = []

        logged_sample_price = False
        if item_id:
            max_pages = 5
            for page in range(1, max_pages + 1):
                # Filter: cond=N (New), ii=0 (no incomplete), ic=0 (complete), is=1 (sealed),
                #         reg=-1 (European Union), ss=PL (ships to Poland), iconly=0, pi={page}
                ajax_url = (
                    f"https://www.bricklink.com/ajax/clone/catalogifs.ajax"
                    f"?itemid={item_id}&cond=N&ii=0&ic=0&is=1&reg=-1&ss=PL&iconly=0&rpp=100&pi={page}"
                )
                self._record_url(ajax_url)
                ajax_status, payload = await http_client.get_json(
                    ajax_url,
                    headers={"Referer": catalog_url},
                    prefer_cf_worker=True,
                )
                if ajax_status != 200 or not isinstance(payload, dict):
                    self._record_failure(f"HTTP {ajax_status} on {ajax_url}")
                    break

                rows = payload.get("list", []) or []
                total_count = int(payload.get("total_count", 0) or 0)
                if not rows:
                    break

                for idx, row in enumerate(rows):
                    if not isinstance(row, dict):
                        continue
                    code_new = str(row.get("codeNew", "N")).upper()
                    code_complete = str(row.get("codeComplete", "")).upper()
                    # Strictly New (N) + Sealed + Complete (S) sets only
                    if code_new != "N" or code_complete != "S":
                        continue

                    seller_country = str(
                        row.get("strSellerCountryName")
                        or row.get("strSellerCountryCode")
                        or ""
                    ).strip()
                    seller_country_code = str(row.get("strSellerCountryCode") or "").strip().lower()
                    if (
                        seller_country.lower() not in EU_COUNTRIES
                        and seller_country_code not in EU_COUNTRIES
                    ):
                        continue

                    desc = str(row.get("strDesc", "")).strip()
                    raw_price_str = str(
                        row.get("mInvSalePrice")
                        or row.get("mDisplaySalePrice")
                        or ""
                    )
                    if page == 1 and not logged_sample_price and raw_price_str:
                        logger.info(
                            "BrickLink %s sample lot %s: mInvSalePrice=%r, mDisplaySalePrice=%r, cf_worker_active=%s",
                            set_number,
                            row.get("idInv"),
                            row.get("mInvSalePrice"),
                            row.get("mDisplaySalePrice"),
                            bool(settings.cf_worker_proxy_url),
                        )
                        logged_sample_price = True
                    orig_price = parse_price_number(raw_price_str)
                    if not orig_price:
                        continue
                    curr = detect_currency(raw_price_str, default="PLN")
                    item_price_pln = await currency_converter.to_pln(
                        orig_price, curr
                    )

                    # Strictly verified above: codeNew == 'N' and codeComplete == 'S' (New + Sealed + Complete)
                    cond = "New (Sealed)"

                    store_name = str(
                        row.get("strStorename")
                        or row.get("strStoreName")
                        or row.get("strSellerUsername")
                        or "Store"
                    ).strip()
                    lot_id = str(row.get("idInv") or f"bl-{page}-{idx}")
                    store_username = str(
                        row.get("strSellerUsername") or ""
                    ).strip()
                    buy_url = (
                        f"https://store.bricklink.com/{quote(store_username, safe='')}#/shop?o=%7B%22invID%22%3A%22{lot_id}%22%7D"
                        if store_username
                        else catalog_url
                    )

                    offers.append(
                        Offer(
                            set_number=set_number,
                            title=f"LEGO {set_number} {set_title} - {desc[:60]}"
                            if desc
                            else f"LEGO {set_number} {set_title} ({code_complete})",
                            source=self.source_name,
                            store_name=f"BrickLink: {store_name} ({seller_country})"
                            if seller_country
                            else f"BrickLink: {store_name}",
                            url=buy_url,
                            external_id=lot_id,
                            item_price_original=orig_price,
                            currency_original=curr,
                            item_price_pln=item_price_pln,
                            delivery_price_pln=None,
                            delivery_is_estimated=False,
                            delivery_time=f"Ships from {seller_country}"
                            if seller_country
                            else "BrickLink Seller (EU)",
                            condition=cond,
                            image_url=f"https://img.bricklink.com/ItemImage/SN/0/{set_number}-1.png",
                        )
                    )

                if len(rows) < 100 or (total_count > 0 and page * 100 >= total_count):
                    break

        return offers
