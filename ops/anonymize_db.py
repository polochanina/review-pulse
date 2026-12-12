"""Make a copy of the real review database without reviewer names, for the public AWS demo.

    python ops/anonymize_db.py                  # local/reviews.db -> deploy/reviews.db
    python ops/anonymize_db.py --src X --dst Y

The original is never modified. What happens to the copy:
- reviews.author is emptied; owner replies (they often greet the reviewer by name) become a placeholder;
- review ids are hashed (Google ids can lead back to a profile); sample-/syn- ids are kept;
- saved reports, reply drafts, dispute cases and social posts are deleted (they quote reviews);
- VACUUM, so deleted values do not stay inside the file.
Names mentioned inside review text, summaries and evidence quotes are intentionally NOT redacted: that text is
public on Google Maps (POC decision). This removes the author column, it does not make reviewers untraceable.
"""

from __future__ import annotations

import argparse
import hashlib
import secrets
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLACEHOLDER_REPLY = "(reply text removed)"
KEEP_ID_PREFIXES = ("sample-", "syn-")
# tables whose review_id points at reviews.id
REVIEW_ID_COLUMNS = [("review_tags", "review_id"), ("review_aspects", "review_id")]
DELETE_TABLES = ["reports", "reply_drafts", "dispute_cases", "social_posts"]


def new_id(old: str, salt: str) -> str:
    if old.startswith(KEEP_ID_PREFIXES):
        return old
    return "r" + hashlib.sha256((salt + old).encode()).hexdigest()[:20]


def anonymize(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    source = sqlite3.connect(f"file:{src.as_posix()}?mode=ro", uri=True)
    db = sqlite3.connect(dst)
    source.backup(db)
    source.close()
    authors = db.execute("select count(*) from reviews where author is not null and author != ''").fetchone()[0]

    # 1. author and owner replies
    db.execute("update reviews set author = null")
    db.execute(
        "update reviews set owner_reply = ? where owner_reply is not null and owner_reply != ''", (PLACEHOLDER_REPLY,)
    )

    # 2. review ids (also inside the tag JSON, which repeats them)
    salt = secrets.token_hex(16)  # not stored: the mapping cannot be recomputed
    for (old,) in db.execute("select id from reviews").fetchall():
        new = new_id(old, salt)
        if new == old:
            continue
        db.execute("update reviews set id = ? where id = ?", (new, old))
        for table, column in REVIEW_ID_COLUMNS:
            db.execute(f"update {table} set {column} = ? where {column} = ?", (new, old))  # noqa: S608
        db.execute("update review_tags set raw = replace(raw, ?, ?) where review_id = ?", (old, new, new))

    # 3. tables that quote reviews
    for table in DELETE_TABLES:
        db.execute(f"delete from {table}")  # noqa: S608
    db.commit()
    db.execute("vacuum")

    # 4. check
    problems = find_leftovers(db)
    db.close()

    print(f"wrote {dst}")
    print(f"  {authors} authors removed; names inside review text are left as they are")
    if problems:
        print(f"  WARNING: {problems}")
        sys.exit(1)
    print("  check passed: no author, no owner reply text")


def find_leftovers(db: sqlite3.Connection) -> list[str]:
    problems = []
    if n := db.execute("select count(*) from reviews where author is not null and author != ''").fetchone()[0]:
        problems.append(f"{n} reviews still have an author")
    if n := db.execute(
        "select count(*) from reviews where owner_reply is not null and owner_reply not in ('', ?)",
        (PLACEHOLDER_REPLY,),
    ).fetchone()[0]:
        problems.append(f"{n} reviews still have an owner reply")
    return problems


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--src", type=Path, default=ROOT / "local" / "reviews.db")
    ap.add_argument("--dst", type=Path, default=ROOT / "deploy" / "reviews.db")
    args = ap.parse_args()
    if args.dst.exists():
        sys.exit(f"{args.dst} exists; delete it first.")
    anonymize(args.src, args.dst)
