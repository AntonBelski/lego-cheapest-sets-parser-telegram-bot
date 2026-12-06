from __future__ import annotations

from typing import Optional, Sequence

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from bot.models import (
    MONITORED_SITES,
    OPTIONAL_PER_SITE_SOURCES,
    Subscription,
    format_source_label,
)


def main_menu_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="➕ Add LEGO Set", callback_data="menu:add"),
                InlineKeyboardButton(text="📋 My Subscribed Sets", callback_data="menu:list"),
            ],
            [
                InlineKeyboardButton(text="🔄 Check Prices Now", callback_data="menu:check_all"),
                InlineKeyboardButton(text="⏳ Retirement Dates", callback_data="menu:retire"),
            ],
            [
                InlineKeyboardButton(text="📡 Scraper & FX Status", callback_data="menu:status"),
                InlineKeyboardButton(text="📜 Run Logs (DB)", callback_data="menu:logs"),
            ],
        ]
    )


def subscriptions_list_keyboard(subs: Sequence[Subscription]) -> InlineKeyboardMarkup:
    """
    One clickable button per subscribed set (opens detailed set view),
    followed by all main menu buttons below.
    """
    rows: list[list[InlineKeyboardButton]] = []
    for sub in subs:
        label = f"🧱 LEGO {sub.set_number} — {sub.set_name or 'LEGO Set'}"
        if len(label) > 60:
            label = label[:59].rstrip() + "…"
        rows.append(
            [InlineKeyboardButton(text=label, callback_data=f"set:view:{sub.set_number}")]
        )
    rows.extend(main_menu_keyboard().inline_keyboard)
    return InlineKeyboardMarkup(inline_keyboard=rows)


def set_actions_keyboard(set_number: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text=f"🔍 Check {set_number}", callback_data=f"set:check:{set_number}"),
                InlineKeyboardButton(text=f"📈 Chart {set_number}", callback_data=f"set:chart:{set_number}"),
                InlineKeyboardButton(text="🛒 Top Deals", callback_data=f"set:deals:{set_number}"),
            ],
            [
                InlineKeyboardButton(text="✏️ Edit General Price", callback_data=f"set:edit:{set_number}"),
                InlineKeyboardButton(text="🌐 Per-Site Prices", callback_data=f"set:sites:{set_number}"),
            ],
            [
                InlineKeyboardButton(text=f"🗑 Remove {set_number}", callback_data=f"set:remove:{set_number}"),
                InlineKeyboardButton(text="🏠 Main Menu", callback_data="menu:main"),
            ],
        ]
    )


def site_scope_picker_keyboard(
    prefix: str,
    include_all_sites: bool = True,
    back_callback: Optional[str] = None,
) -> InlineKeyboardMarkup:
    """Inline keyboard letting the user pick All Sites (general) or a specific monitored website."""
    rows: list[list[InlineKeyboardButton]] = []
    if include_all_sites:
        rows.append(
            [
                InlineKeyboardButton(
                    text="🌐 All Sites (General Price Range)",
                    callback_data=f"{prefix}all",
                )
            ]
        )
    pair: list[InlineKeyboardButton] = []
    for src in MONITORED_SITES:
        label = format_source_label(src)
        if src in OPTIONAL_PER_SITE_SOURCES:
            label = f"{label} (site-only)"
        pair.append(
            InlineKeyboardButton(
                text=label,
                callback_data=f"{prefix}{src}",
            )
        )
        if len(pair) == 2:
            rows.append(pair)
            pair = []
    if pair:
        rows.append(pair)
    if back_callback:
        rows.append([InlineKeyboardButton(text="⬅️ Back", callback_data=back_callback)])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def set_site_ranges_keyboard(sub: Subscription) -> InlineKeyboardMarkup:
    """
    Keyboard for managing per-website price overrides on a subscribed set:
    - Edit / remove existing per-site ranges
    - Add an override for any remaining monitored website
    - Optionally clear the general all-sites range if site-specific rules exist
    """
    rows: list[list[InlineKeyboardButton]] = []
    for src in sorted(sub.site_ranges.keys(), key=lambda s: format_source_label(s).lower()):
        sr = sub.site_ranges[src]
        label = format_source_label(src)
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"✏️ {label}: {sr.formatted_compact_range}",
                    callback_data=f"set:siteedit:{sub.set_number}:{src}",
                ),
                InlineKeyboardButton(
                    text="❌ Remove",
                    callback_data=f"set:sitedel:{sub.set_number}:{src}",
                ),
            ]
        )

    pair: list[InlineKeyboardButton] = []
    for src in MONITORED_SITES:
        if src in sub.site_ranges:
            continue
        label = format_source_label(src)
        if src in OPTIONAL_PER_SITE_SOURCES:
            label = f"{label} (site-only)"
        pair.append(
            InlineKeyboardButton(
                text=f"➕ {label}",
                callback_data=f"set:siteedit:{sub.set_number}:{src}",
            )
        )
        if len(pair) == 2:
            rows.append(pair)
            pair = []
    if pair:
        rows.append(pair)

    if sub.has_general_range and sub.site_ranges:
        rows.append(
            [
                InlineKeyboardButton(
                    text="🗑 Clear General Range (keep site rules only)",
                    callback_data=f"set:cleargen:{sub.set_number}",
                )
            ]
        )

    rows.append(
        [
            InlineKeyboardButton(text=f"⬅️ Back to LEGO {sub.set_number}", callback_data=f"set:view:{sub.set_number}"),
            InlineKeyboardButton(text="🏠 Main Menu", callback_data="menu:main"),
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)
