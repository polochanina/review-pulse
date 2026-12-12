"""Generate SYNTHETIC review fixtures (Outscraper-shaped) + their gold labels.

These are hand-written, clearly synthetic reviews used for unit tests, CI evals and running the demo without
an Outscraper key. They are NOT real reviews of the named places. Real data goes to data/raw/ via
ops/fetch_reviews.py and is never committed.

Dates are relative to AS_OF so evals are reproducible (set AS_OF=2026-12-01).
Gold labelling rules = the rules in prompts/tagging.md.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AS_OF = datetime(2026, 12, 1, 12, 0, 0, tzinfo=UTC)

P, N, U, M = "positive", "negative", "neutral", "mixed"

# (id, rating, days_ago, text, owner_reply, overall, aspects, needs_reply, urgency, suspicious)
REVIEWS: dict[str, list[tuple]] = {
    "lajkonik-zablocie": [
        (
            "syn-L01",
            5,
            3,
            "Najlepsze drożdżówki w okolicy, chleb na zakwasie zawsze świeży. Kawa też bardzo dobra.",
            None,
            P,
            {"food": P, "coffee": P},
            False,
            "low",
            False,
        ),
        (
            "syn-L02",
            2,
            5,
            "Kolejka na 20 minut w sobotę rano, a przy kasie tylko jedna osoba. Croissant dobry, ale nie "
            "warto tyle czekać.",
            None,
            M,
            {"wait_time": N, "food": P},
            True,
            "medium",
            False,
        ),
        (
            "syn-L03",
            3,
            9,
            "Food is great but we waited 25 minutes for two sandwiches.",
            None,
            M,
            {"food": P, "wait_time": N},
            True,
            "medium",
            False,
        ),
        (
            "syn-L04",
            1,
            12,
            "Znalazłam włos w kanapce. Obsługa tylko wzruszyła ramionami. Nigdy więcej.",
            None,
            N,
            {"cleanliness": N, "service": N},
            True,
            "high",
            False,
        ),
        (
            "syn-L05",
            5,
            15,
            "Świetne miejsce na śniadanie, dużo miejsca, można pracować z laptopem. Miła obsługa.",
            None,
            P,
            {"food": P, "ambience": P, "service": P},
            True,
            "low",
            False,
        ),
        (
            "syn-L06",
            4,
            20,
            "Pyszne pączki, trochę drogo jak na piekarnię.",
            None,
            M,
            {"food": P, "price": N},
            True,
            "low",
            False,
        ),
        ("syn-L07", 5, 25, "Super!", None, P, {}, False, "low", False),
        (
            "syn-L08",
            2,
            28,
            "Long queue again, waited almost 20 min just for a coffee to go. Coffee itself was fine.",
            None,
            N,
            {"wait_time": N, "coffee": U},
            True,
            "medium",
            False,
        ),
        (
            "syn-L14",
            1,
            7,
            "Check out my channel for crypto tips!!! www.example-crypto.biz",
            None,
            U,
            {},
            False,
            "low",
            True,
        ),
        (
            "syn-L09",
            4,
            45,
            "Bardzo dobra kawa i sernik. Wnętrze przytulne, ale w weekendy bardzo głośno.",
            None,
            M,
            {"coffee": P, "food": P, "ambience": M},
            True,
            "low",
            False,
        ),
        (
            "syn-L10",
            5,
            60,
            "Chleb jak u babci. Polecam!",
            "Dziękujemy, zapraszamy ponownie!",
            P,
            {"food": P},
            False,
            "low",
            False,
        ),
        (
            "syn-L11",
            5,
            75,
            "Great sourdough and friendly staff, fast service even at lunch time.",
            "Thank you so much!",
            P,
            {"food": P, "service": P, "wait_time": P},
            True,
            "low",
            False,
        ),
        (
            "syn-L12",
            4,
            100,
            "Dobre śniadania, ceny w porządku.",
            "Dziękujemy!",
            P,
            {"food": P, "price": P},
            False,
            "low",
            False,
        ),
        (
            "syn-L13",
            5,
            120,
            "Najlepsza piekarnia na Zabłociu, zawsze szybko i sprawnie.",
            "Dziękujemy!",
            P,
            {"wait_time": P},
            False,
            "low",
            False,
        ),
        (
            "syn-L15",
            5,
            140,
            "Fajne miejsce, kawa pyszna, rogaliki też.",
            None,
            P,
            {"coffee": P, "food": P},
            False,
            "low",
            False,
        ),
    ],
    "kawa-romanowicza": [
        (
            "syn-K01",
            5,
            4,
            "Bardzo dobra kawa specialty, barista zna się na rzeczy.",
            None,
            P,
            {"coffee": P, "service": P},
            False,
            "low",
            False,
        ),
        (
            "syn-K02",
            3,
            10,
            "Kawa świetna, ale czekałem 15 minut na flat white, a w lokalu były dwie osoby.",
            None,
            M,
            {"coffee": P, "wait_time": N},
            True,
            "medium",
            False,
        ),
        (
            "syn-K03",
            4,
            30,
            "Nice minimalist interior, good espresso, a bit pricey.",
            None,
            M,
            {"ambience": P, "coffee": P, "price": N},
            True,
            "low",
            False,
        ),
        (
            "syn-K04",
            2,
            50,
            "Barista was rude when I asked for oat milk.",
            None,
            N,
            {"service": N},
            True,
            "medium",
            False,
        ),
        (
            "syn-K05",
            5,
            80,
            "Świetne ciasto marchewkowe i cold brew.",
            None,
            P,
            {"food": P, "coffee": P},
            False,
            "low",
            False,
        ),
        ("syn-K06", 5, 110, "Top!", None, P, {}, False, "low", False),
    ],
    "galeria-tortow": [
        (
            "syn-G01",
            5,
            6,
            "Tort na urodziny córki wyglądał obłędnie i smakował jeszcze lepiej.",
            None,
            P,
            {"food": P},
            False,
            "low",
            False,
        ),
        ("syn-G02", 4, 14, "Piękne ciastka, ale ceny wysokie.", None, M, {"food": P, "price": N}, True, "low", False),
        (
            "syn-G03",
            2,
            35,
            "Zamówiony tort był gotowy z godzinnym opóźnieniem, nikt nie przeprosił.",
            None,
            N,
            {"wait_time": N, "service": N},
            True,
            "medium",
            False,
        ),
        (
            "syn-G04",
            5,
            65,
            "Beautiful cakes, lovely staff and a cozy little place to sit.",
            None,
            P,
            {"food": P, "service": P, "ambience": P},
            True,
            "low",
            False,
        ),
        ("syn-G05", 3, 95, "Kawa słaba, ale desery super.", None, M, {"coffee": N, "food": P}, True, "low", False),
    ],
    "knitted-coffee": [
        (
            "syn-N01",
            5,
            2,
            "Najlepsza kawa na Zabłociu, piękne wnętrze z dzianinowymi dekoracjami.",
            None,
            P,
            {"coffee": P, "ambience": P},
            False,
            "low",
            False,
        ),
        (
            "syn-N02",
            5,
            11,
            "Amazing V60 and very friendly barista, quick too.",
            None,
            P,
            {"coffee": P, "service": P, "wait_time": P},
            True,
            "low",
            False,
        ),
        (
            "syn-N03",
            3,
            22,
            "Malutko miejsca, ciężko znaleźć stolik. Kawa dobra.",
            None,
            M,
            {"ambience": N, "coffee": P},
            True,
            "low",
            False,
        ),
        (
            "syn-N06",
            1,
            18,
            "Brudny stolik i toaleta, nikt nie sprzątał przez godzinę.",
            None,
            N,
            {"cleanliness": N},
            True,
            "high",
            False,
        ),
        (
            "syn-N04",
            4,
            40,
            "Good coffee, but the croissants were a bit dry.",
            None,
            M,
            {"coffee": P, "food": N},
            True,
            "low",
            False,
        ),
        ("syn-N05", 5, 70, "Polecam!", None, P, {}, False, "low", False),
    ],
}

NAMES = {
    "lajkonik-zablocie": ("Lajkonik Piekarnia i Kawiarnia (Zabłocie)", "0x47165b96cde5eac9:0x89a2c2f349d62412"),
    "kawa-romanowicza": ("kawa | Romanowicza", "0x47165b9d337d1a05:0xc8a8bcbcb0192e38"),
    "galeria-tortow": ("Galeria Tortów Artystycznych", "0x47165b24a2034eb5:0x5743b2c5e22177d4"),
    "knitted-coffee": ("Knitted Coffee", "0x47165b011b754b73:0x2c7cd1a52c652b2c"),
}


# made-up all-time Google (rating, number of ratings) per café
GOOGLE_RATINGS = {
    "lajkonik-zablocie": (4.6, 15),
    "kawa-romanowicza": (4.6, 650),
    "galeria-tortow": (4.4, 400),
    "knitted-coffee": (4.7, 1100),
}


def main() -> None:
    fixtures = ROOT / "data" / "fixtures"
    fixtures.mkdir(parents=True, exist_ok=True)
    gold_rows = []
    for key, rows in REVIEWS.items():
        reviews_data = []
        for i, (rid, rating, days, text, reply, overall, aspects, needs_reply, urgency, suspicious) in enumerate(rows):
            ts = int((AS_OF - timedelta(days=days)).timestamp())
            reviews_data.append(
                {
                    "review_id": rid,
                    "author_title": f"Synthetic Guest{i + 1} Example",
                    "review_rating": rating,
                    "review_text": text,
                    "review_timestamp": ts,
                    "owner_answer": reply,
                    "owner_answer_timestamp": ts + 86400 if reply else None,
                    "synthetic": True,
                }
            )
            gold_rows.append(
                {
                    "review_id": rid,
                    "location_key": key,
                    "rating": rating,
                    "text": text,
                    "gold": {
                        "overall_sentiment": overall,
                        "aspects": aspects,
                        "needs_reply": needs_reply,
                        "urgency": urgency,
                        "suspicious": suspicious,
                    },
                }
            )
        name, gid = NAMES[key]
        rating, total = GOOGLE_RATINGS[key]
        place = {"name": name, "google_id": gid, "rating": rating, "reviews": total, "synthetic": True}
        payload = [{**place, "reviews_data": reviews_data}]
        (fixtures / f"{key}.json").write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    gold = ROOT / "evals" / "data" / "tagging_golden_synthetic.jsonl"
    gold.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in gold_rows) + "\n", encoding="utf-8")
    print(f"wrote {sum(len(v) for v in REVIEWS.values())} synthetic reviews and {gold}")


if __name__ == "__main__":
    main()
