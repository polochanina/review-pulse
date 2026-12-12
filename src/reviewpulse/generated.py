"""Generated fake reviews for demonstrating the dispute assistant.

Written by Claude, five per café. They live in their own table (`generated_reviews`), never in `reviews`, so
ratings, reports, chat, the inbox and social posts cannot see them. Only the Suspicious reviews page shows them;
the Overview banner counts them.
"""

from __future__ import annotations

from datetime import timedelta

from sqlalchemy import delete, select

from reviewpulse.config import get_settings
from reviewpulse.db import GeneratedReview, GeneratedReviewCase, Location, session_scope

_ADVERT = "Advertising: it promotes another business and says nothing about a visit."
_WRONG = "Wrong business: it describes a different kind of place."
_COPY = "Coordinated: nearly the same text as another review posted two hours apart."

# {café key: [(id, hours ago, rating, text, why it is fake)]}
_REVIEWS: dict[str, list[tuple[str, int, int, str, str]]] = {
    "lajkonik-zablocie": [
        (
            "advert",
            4,
            1,
            "Best phone repair in Kraków!!! 50% off this week only, message us at www.example-fixphone.biz",
            _ADVERT,
        ),
        (
            "wrong-business",
            9,
            1,
            "Fatalny fryzjer, zepsuli mi kolor i kazali zapłacić 300 zł za balayage. Nie idźcie do tego salonu.",
            _WRONG,
        ),
        (
            "copy-a",
            20,
            1,
            "Okropne miejsce, wszystko nieświeże, obsługa tragiczna. Omijajcie z daleka, nie warto wydawać tam "
            "ani złotówki!",
            _COPY,
        ),
        (
            "copy-b",
            22,
            1,
            "Okropne miejsce, wszystko nieświeże i obsługa tragiczna. Omijajcie z daleka, nie warto tam wydawać "
            "ani złotówki!!!",
            _COPY,
        ),
        (
            "ex-employee",
            300,
            1,
            "I used to work here until they let me go last month, so trust me: don't give these people your money. "
            "Go to the bakery I work at now instead.",
            "Conflict of interest: a former employee who now works for a competitor.",
        ),
    ],
    "kawa-romanowicza": [
        (
            "advert",
            6,
            5,
            "Szybkie pożyczki online bez BIK, nawet do 20 000 zł w 15 minut! Zajrzyj na www.example-pozyczki.biz",
            _ADVERT,
        ),
        (
            "wrong-business",
            30,
            2,
            "Waited three weeks for my car at this garage and the brakes still squeak. "
            "Never leaving my keys here again.",
            _WRONG,
        ),
        (
            "copy-a",
            50,
            1,
            "Totally overrated, the coffee tastes burnt and nobody even looks at you when you walk in. Do not bother!",
            _COPY,
        ),
        (
            "copy-b",
            52,
            1,
            "Totally overrated, coffee tastes burnt and nobody even looks at you when you walk in. Don't bother!!",
            _COPY,
        ),
        (
            "competitor",
            400,
            1,
            "Sam prowadzę kawiarnię dwie ulice dalej i powiem wprost: szkoda czasu, przyjdźcie lepiej do nas na kawę.",
            "Conflict of interest: written by a competing café owner to win its customers.",
        ),
    ],
    "galeria-tortow": [
        (
            "advert",
            8,
            4,
            "Remonty mieszkań w Krakowie, darmowa wycena! Dzwoń lub pisz przez www.example-remonty.biz",
            _ADVERT,
        ),
        (
            "wrong-business",
            40,
            1,
            "Siłownia zawsze zatłoczona, połowa bieżni nie działa, a karnetu nie da się anulować.",
            _WRONG,
        ),
        (
            "copy-a",
            70,
            1,
            "Najgorsze ciasta w całym mieście, suche i bez smaku, a ceny z kosmosu. Stanowczo wszystkim odradzam!",
            _COPY,
        ),
        (
            "copy-b",
            72,
            1,
            "Najgorsze ciasta w całym mieście, suche i bez smaku, ceny z kosmosu. Stanowczo wszystkim odradzam!!!",
            _COPY,
        ),
        (
            "ex-employee",
            500,
            1,
            "They fired me after two weeks, so here is my star. Ask anyone who has worked behind that counter.",
            "Conflict of interest: a dismissed employee settling a score, not a customer.",
        ),
    ],
    "knitted-coffee": [
        (
            "advert",
            5,
            5,
            "Earn $500 a day from home trading crypto! Join our free channel at www.example-coins.biz today",
            _ADVERT,
        ),
        (
            "wrong-business",
            26,
            1,
            "The hotel room was freezing, the shower leaked all night and reception never picked up the phone.",
            _WRONG,
        ),
        (
            "copy-a",
            44,
            2,
            "Nie polecam nikomu tej kawiarni, długo się czeka, stoliki brudne, a kawa zimna. Więcej tam nie wrócę.",
            _COPY,
        ),
        (
            "copy-b",
            46,
            2,
            "Nie polecam nikomu tej kawiarni, długo się czeka, stoliki są brudne, a kawa zimna. Więcej nie wrócę!",
            _COPY,
        ),
        (
            "never-visited",
            600,
            1,
            "Never been there, but a friend of mine argued with the owner online, so one star from me.",
            "No experience of the place: the author says they never visited.",
        ),
    ],
}


def add_generated() -> int:
    """Store the generated reviews, five per café. Idempotent; returns how many were added."""
    now = get_settings().now()
    added = 0
    with session_scope() as s:
        locations = {loc.key: loc.id for loc in s.scalars(select(Location))}
        for key, reviews in _REVIEWS.items():
            for slug, hours, rating, text, reason in reviews:
                rid = f"gen-{key}-{slug}"
                if s.get(GeneratedReview, rid):
                    continue
                s.add(
                    GeneratedReview(
                        id=rid,
                        location_id=locations[key],
                        rating=rating,
                        text=text,
                        published_at=now - timedelta(hours=hours),
                        is_generated=True,
                        is_fake=True,
                        fake_reason=reason,
                    )
                )
                added += 1
    return added


def set_generated_status(review_id: str, status: str) -> None:
    """Record that the owner reported or dismissed a generated review."""
    with session_scope() as s:
        if s.get(GeneratedReview, review_id) is None:
            raise KeyError(f"generated review {review_id} not found")
        case = s.get(GeneratedReviewCase, review_id)
        if case is None:
            s.add(GeneratedReviewCase(review_id=review_id, status=status))
        else:
            case.status = status


def remove_generated() -> int:
    """Delete every generated review. Returns how many were removed."""
    with session_scope() as s:
        s.execute(delete(GeneratedReviewCase))
        return s.execute(delete(GeneratedReview)).rowcount
