

#!/usr/bin/env python3
from decimal import Decimal, InvalidOperation, ROUND_FLOOR
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from datetime import datetime, timezone

SOURCE_URL = "https://geminisport.ua/price/drop-ru.xml"
OUTPUT = Path("gemini-sport-ru.xml")

ALLOWED_BRANDS = {"gemini", "gemini sport"}
ALLOWED_VENDORS = {"gemini", "gemini sport"}

request = urllib.request.Request(
    SOURCE_URL,
    headers={
        "User-Agent": "Mozilla/5.0 (compatible; GeminiSportFeedFilter/1.0)"
    }
)

with urllib.request.urlopen(request, timeout=180) as response:
    source_data = response.read()

root = ET.fromstring(source_data)

shop = root.find("shop")
if shop is None:
    raise RuntimeError("The XML has no <shop> element.")

offers = shop.find("offers")
if offers is None:
    raise RuntimeError("The XML has no <offers> element.")


def round_up_to_9(value: Decimal) -> int:
    tens = (value / Decimal("10")).to_integral_value(
        rounding=ROUND_FLOOR
    )
    result = tens * Decimal("10") + Decimal("9")

    if result < value:
        result += Decimal("10")

    return int(result)


def is_gemini_offer(offer):
    # Перевірка виробника
    vendor = (offer.findtext("vendor") or "").strip().casefold()

    if vendor in ALLOWED_VENDORS:
        return True

    # Перевірка параметра Бренд
    for param in offer.findall("param"):
        param_name = (param.get("name") or "").strip().casefold()
        param_value = (param.text or "").strip().casefold()

        if param_name == "бренд" and param_value in ALLOWED_BRANDS:
            return True

    return False


all_offers = offers.findall("offer")
selected = []

for offer in all_offers:
    if not is_gemini_offer(offer):
        continue

    raw = (
        offer.findtext("pricedrop") or ""
    ).strip().replace(",", ".")

    try:
        wholesale = Decimal(raw)
    except InvalidOperation:
        raise RuntimeError(
            f"Offer {offer.get('id', '(no id)')} "
            f"has missing/invalid <pricedrop>: {raw!r}"
        )

    if wholesale <= 0:
        raise RuntimeError(
            f"Offer {offer.get('id', '(no id)')} "
            f"has non-positive <pricedrop>: {raw!r}"
        )

    if wholesale <= Decimal("200"):
        margin = Decimal("0.55")
        markup = Decimal("1.50")
    else:
        margin = Decimal("0.40")
        markup = Decimal("1.00")

    promo_price = round_up_to_9(
        wholesale / (Decimal("1") - margin)
    )

    regular_price = wholesale * (Decimal("1") + markup)

    # Видаляємо групування товарів
    offer.attrib.pop("group_id", None)

    # Додаємо префікс g до ID
    original_id = offer.get("id")

    if not original_id:
        raise RuntimeError("A selected offer has no id.")

    if not original_id.startswith("g"):
        offer.set("id", "g" + original_id)

    # Акційна ціна
    price = offer.find("price")

    if price is None:
        price = ET.SubElement(offer, "price")

    price.text = str(promo_price)

    # Звичайна ціна
    oldprice = offer.find("oldprice")

    if oldprice is None:
        oldprice = ET.SubElement(offer, "oldprice")

    oldprice.text = format(regular_price.normalize(), "f")

    selected.append(offer)


if not selected:
    raise RuntimeError(
        "No Gemini / Gemini Sport offers found; "
        "refusing to overwrite the published feed."
    )

for offer in list(offers):
    offers.remove(offer)

for offer in selected:
    offers.append(offer)

xml_body = ET.tostring(root, encoding="utf-8")

OUTPUT.write_bytes(
    b'<?xml version="1.0" encoding="UTF-8"?>\n'
    + b'<!DOCTYPE yml_catalog SYSTEM "shops.dtd">\n'
    + xml_body
)

print(
    f"Updated {OUTPUT}: {len(selected)} offers; "
    f"selected by vendor or brand; "
    f"<=200 margin 55% / oldprice +150%; "
    f">200 margin 40% / oldprice +100%; "
    f"promo price rounded up to ...9; "
    f"{datetime.now(timezone.utc).isoformat()}"
)




