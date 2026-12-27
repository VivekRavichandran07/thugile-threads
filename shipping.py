"""India Post Parcel (Retail) checkout estimates for parcels sent from PIN 635126."""

from bisect import bisect_left
from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
import re
import requests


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


def postal_region(pincode):
    """Look up postal geography. A temporary API outage leaves the estimate available."""
    shipping_zone(pincode)
    try:
        response = requests.get(f"https://api.postalpincode.in/pincode/{pincode}", timeout=5)
        response.raise_for_status()
        result = response.json()[0]
        if str(result.get("Status", "")).lower() == "error":
            raise ValueError("No post office found for this PIN. Please check the PIN.")
        offices = result.get("PostOffice") or []
        if offices:
            office = next((o for o in offices if o.get("DeliveryStatus") == "Delivery"), offices[0])
            return {"district": office.get("District"), "state": office.get("State"),
                    "delivery_office": any(o.get("DeliveryStatus") == "Delivery" for o in offices)}
    except (requests.RequestException, IndexError, TypeError, KeyError):
        return None
    except (ValueError,):
        raise
    return None


def shipping_zone(pincode):
    pin = (pincode or "").strip()
    if not re.fullmatch(r"[1-9][0-9]{5}", pin):
        raise ValueError("Enter a valid six-digit shipping PIN code.")

    prefix = pin[:3]
    if prefix == ORIGIN_PIN[:3]:
        zone = "local"
    elif pin[:2] in {"60", "61", "62", "63", "64"}:
        zone = "state"
    elif prefix in METRO_PREFIXES:
        zone = "metro"
    else:
        zone = "rest"

    return zone


def delivery_window(pincode):
    # Store estimates in business days, including packing. No live postal SLA.
    start, end = {"local": (3, 5), "state": (4, 6), "metro": (5, 7), "rest": (5, 8)}[shipping_zone(pincode)]
    day = datetime.now(timezone(timedelta(hours=5, minutes=30))).date()
    dates = []
    while len(dates) < end:
        day += timedelta(days=1)
        if day.weekday() < 5:
            dates.append(day.strftime("%d %b"))
    return f"{dates[start-1]} – {dates[-1]}"


def shipping_charge(pincode, item_count, merchandise_total):
    zone = shipping_zone(pincode)
    if merchandise_total >= FREE_SHIPPING_THRESHOLD:
        return Decimal("0")
    slabs, extra_per_kg = RATES[zone]
    weight = item_count * ITEM_WEIGHT_GRAMS
    max_slab = WEIGHT_LIMITS[-1]
    slab_index = bisect_left(WEIGHT_LIMITS, min(weight, max_slab))
    extra_kg = (max(0, weight - max_slab) + 999) // 1000
    base = slabs[slab_index] + extra_kg * extra_per_kg
    return (Decimal(base) * Decimal("1.18")).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
