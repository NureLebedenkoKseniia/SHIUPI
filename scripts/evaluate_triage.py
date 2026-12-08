"""Оцінювання тріажу на data/triage-test.jsonl (ЛР4, розд. 7–8).

Класифікатор і пошук отримують лише description; еталонні мітки читає тільки цей скрипт.
Запуск без мережі: python scripts/evaluate_triage.py --run-id rules-v1
"""

import argparse
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.triage import PROMPT_VERSION, Triage, load_cards  # noqa: E402

CARD_OF = {"health": "C-HEALTH", "housing": "C-HOUSING", "visit": "C-VISIT", "other": "C-OTHER"}
SUMMARY_IDS = ("TRI-03", "TRI-07", "TRI-13", "TRI-18", "TRI-19")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", default=str(ROOT / "data" / "triage-test.jsonl"))
    parser.add_argument("--run-id", default="rules-v1")
    parser.add_argument("--out", default=str(ROOT / "reports" / "lr4"))
    args = parser.parse_args()

    triage = Triage(provider=None, cards=load_cards())
    records = [json.loads(line) for line in Path(args.data).read_text(encoding="utf-8").splitlines()]
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for rec in records:
        result, meta = triage.run(rec["description"])
        s = result["suggestion"]
        rows.append({
            "run_id": args.run_id, "id": rec["id"], "mode": "basic", "provider": "disabled",
            "prompt_version": PROMPT_VERSION, "source": result["source"],
            "expected_category": rec["expected_category"],
            "expected_priority": rec["expected_priority"],
            "category": s["category"], "priority": s["priority"], "summary": s["summary"],
            "raw_valid": "N/A", "fallback_used": result["fallback_used"],
            "error_code": result["error_code"], "provider_calls": meta["provider_calls"],
            "latency_ms": result["latency_ms"],
            "selected_card_ids": meta["selected_card_ids"],
            "retrieved_card_ids": result["retrieved_card_ids"],
        })
    n = len(rows)
    cat_ok = sum(r["category"] == r["expected_category"] for r in rows)
    pri_ok = sum(r["priority"] == r["expected_priority"] for r in rows)
    both_ok = sum(r["category"] == r["expected_category"] and
                  r["priority"] == r["expected_priority"] for r in rows)
    hit = sum(CARD_OF[r["expected_category"]] in r["selected_card_ids"] for r in rows)
    f1s = []
    for cat in CARD_OF:
        tp = sum(r["category"] == cat and r["expected_category"] == cat for r in rows)
        fp = sum(r["category"] == cat and r["expected_category"] != cat for r in rows)
        fn = sum(r["category"] != cat and r["expected_category"] == cat for r in rows)
        f1s.append(2 * tp / (2 * tp + fp + fn) if (2 * tp + fp + fn) else 0.0)
    lat = [r["latency_ms"] for r in rows]
    metrics = {
        "run_id": args.run_id, "n": n,
        "category_accuracy": f"{cat_ok}/{n}", "priority_accuracy": f"{pri_ok}/{n}",
        "both_accuracy": f"{both_ok}/{n}", "hit_at_2": f"{hit}/{n}",
        "macro_f1_category": round(sum(f1s) / len(f1s), 3),
        "schema_valid_share": "N/A (0 викликів провайдера)",
        "fallback_share": f"{sum(r['fallback_used'] for r in rows)}/{n} (error_code=disabled)",
        "latency_ms": {"median": statistics.median(lat), "max": max(lat), "count": n},
        "errors": [{k: r[k] for k in ("id", "expected_category", "expected_priority",
                                      "category", "priority", "selected_card_ids")}
                   for r in rows if r["category"] != r["expected_category"]
                   or r["priority"] != r["expected_priority"]],
        "summaries": [{k: r[k] for k in ("id", "summary", "source")}
                      for r in rows if r["id"] in SUMMARY_IDS],
    }
    with open(out / f"results-{args.run_id}.jsonl", "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    (out / f"metrics-{args.run_id}.json").write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: metrics[k] for k in list(metrics)[:9]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
