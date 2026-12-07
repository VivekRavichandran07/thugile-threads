"""India Post Parcel (Retail) checkout estimates for parcels sent from PIN 635126."""

from bisect import bisect_left
from decimal import Decimal, ROUND_HALF_UP
import re


ORIGIN_PIN = "635126"
ITEM_WEIGHT_GRAMS = 600
FREE_SHIPPING_THRESHOLD = Decimal("4599")
METRO_PREFIXES = {"110", "400", "500", "560", "600", "700"}

# India Post Parcel (Retail), S.O. 4241(E), effective 1 August 2026.
WEIGHT_LIMITS = (500, 1000, 1500, 2000, 3000, 4000, 5000)
RATES = {
    "local": ((28, 48, 60, 87, 116, 145, 174), 30),
    "state": ((65, 91, 117, 160, 219, 268, 324), 50),
    "metro": ((70, 106, 142, 198, 277, 344, 420), 70),
    "rest": ((72, 114, 171, 239, 337, 420, 515), 90),
}


def shipping_charge(pincode, item_count, merchandise_total):
    pin = (pincode or "").strip()
    if not re.fullmatch(r"[1-9][0-9]{5}", pin):
        raise ValueError("Enter a valid six-digit shipping PIN code.")
    if merchandise_total >= FREE_SHIPPING_THRESHOLD:
        return Decimal("0")

    prefix = pin[:3]
    if prefix == ORIGIN_PIN[:3]:
        zone = "local"
    elif pin[:2] in {"60", "61", "62", "63", "64"}:
        zone = "state"
    elif prefix in METRO_PREFIXES:
        zone = "metro"
    else:
        zone = "rest"

    slabs, extra_per_kg = RATES[zone]
    weight = item_count * ITEM_WEIGHT_GRAMS
    max_slab = WEIGHT_LIMITS[-1]
    slab_index = bisect_left(WEIGHT_LIMITS, min(weight, max_slab))
    extra_kg = (max(0, weight - max_slab) + 999) // 1000
    base = slabs[slab_index] + extra_kg * extra_per_kg
    return (Decimal(base) * Decimal("1.18")).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
