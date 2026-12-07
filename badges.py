"""Nishonlar (yutuqlar) va haftalik reyting."""
from __future__ import annotations

import db

# id, emoji, nom, shart tavsifi
CATALOG = [
    ("first", "🌱", "Birinchi qadam", "Birinchi baholangan ish"),
    ("worker", "💪", "Mehnatkash", "5 ta baholangan ish"),
    ("perfect", "💯", "Mukammal", "Biror ishga 10 baho olish"),
    ("streak", "🔥", "Seriya", "Ketma-ket 3 ishga 8+ baho"),
    ("ontime", "⏰", "Intizomli", "Kamida 3 ish, birortasi ham kechikmagan"),
    ("comeback", "🔄", "Qaytish", "Qaytarilgan ishni 8+ bahoga topshirish"),
    ("top3", "🥉", "Uchlik", "Reytingda dastlabki 3 talikka kirish"),
    ("champion", "🏆", "Peshqadam", "Reytingda 1-o'rin"),
]


def _progress(bid: str, f: dict) -> str:
    return {
        "first": f"{min(f['graded'], 1)}/1",
        "worker": f"{min(f['graded'], 5)}/5",
        "perfect": "10 baho kerak",
        "streak": f"{min(f['best_streak'], 3)}/3",
        "ontime": f"{min(f['submitted'], 3)}/3 ish" if not f["late"] else "kechikish bor",
        "comeback": "qaytarilgan ish yo'q" if not f["redone"] else "8+ baho kerak",
        "top3": "reytingda 4+ o'rin",
        "champion": "reytingda 1-o'rin kerak",
    }[bid]


def facts(user_id: int) -> dict:
    rows = db.user_latest_tasks(user_id)  # vazifa id bo'yicha tartiblangan, oxirgi topshiriqlar
    nums = [(r["task_id"], float(r["grade"])) for r in rows if r["status"] == "graded" and db._num(r["grade"]) is not None]
    best = cur = 0
    for r in rows:
        if r["status"] == "graded" and db._num(r["grade"]) is not None and float(r["grade"]) >= 8:
            cur += 1
            best = max(best, cur)
        elif r["status"] == "graded":
            cur = 0
    sm = db.student_summary(user_id)
    return {
        "graded": len(nums),
        "submitted": len(rows),
        "late": sum(1 for r in rows if r["late"]),
        "perfect": any(g >= 10 for _, g in nums),
        "best_streak": best,
        "comeback": any(r["status"] == "graded" and r["attempts"] > 1 and float(r["grade"]) >= 8 for r in rows if db._num(r["grade"]) is not None),
        "redone": any(r["attempts"] > 1 for r in rows),
        "rank": sm["rank"],
        "ranked_total": sm["ranked_total"],
    }


def earned_flags(f: dict) -> dict:
    top = f["rank"] is not None and f["ranked_total"] >= 3
    return {
        "first": f["graded"] >= 1,
        "worker": f["graded"] >= 5,
        "perfect": f["perfect"],
        "streak": f["best_streak"] >= 3,
        "ontime": f["submitted"] >= 3 and f["late"] == 0,
        "comeback": f["comeback"],
        "top3": top and f["rank"] <= 3,
        "champion": top and f["rank"] == 1 and f["graded"] >= 3,
    }


def for_user(user_id: int) -> list[dict]:
    f = facts(user_id)
    fl = earned_flags(f)
    return [{"id": b, "emoji": e, "title": t, "desc": d, "earned": fl[b], "progress": "" if fl[b] else _progress(b, f)}
            for b, e, t, d in CATALOG]


def earned_ids(user_id: int) -> set[str]:
    return {b["id"] for b in for_user(user_id) if b["earned"]}


def new_badges(before: set[str], user_id: int) -> list[dict]:
    return [b for b in for_user(user_id) if b["earned"] and b["id"] not in before]


def line(user_id: int) -> str:
    got = [b for b in for_user(user_id) if b["earned"]]
    return " ".join(f"{b['emoji']}" for b in got)
