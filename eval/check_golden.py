"""檢查黃金測試集的格式，並確認每個 expected_articles 都真的存在於 chunks.jsonl。

用法：
    python eval/check_golden.py
"""
import json
import sys

GOLDEN_FILE = "eval/golden.jsonl"
CHUNKS_FILE = "data/chunks.jsonl"
REQUIRED = {"id", "lang", "category", "question", "should_answer",
            "expected_articles", "reference_answer", "key_facts", "notes"}
CATEGORIES = {"definition", "fact", "procedure", "multi_article", "refusal"}


def main():
    # 條文層級的 key：「G0380252-13」，不管這條被切成幾塊（-p1、-p2）都算同一條
    with open(CHUNKS_FILE, encoding="utf-8") as f:
        articles = {f"{c['pcode']}-{c['article']}" for c in map(json.loads, f)}

    errors, ids = [], set()
    with open(GOLDEN_FILE, encoding="utf-8") as f:
        rows = [json.loads(line) for line in f if line.strip()]

    for r in rows:
        rid = r.get("id", "?")
        if missing := REQUIRED - r.keys():
            errors.append(f"{rid}: missing fields {sorted(missing)}")
            continue
        if rid in ids:
            errors.append(f"{rid}: duplicate id")
        ids.add(rid)
        if r["lang"] not in {"en", "zh"}:
            errors.append(f"{rid}: lang must be en or zh")
        if r["category"] not in CATEGORIES:
            errors.append(f"{rid}: unknown category {r['category']}")
        # 應拒答的題目不該有應引用條文；應回答的題目一定要有
        if not isinstance(r.get("bonus_facts", []), list):
            errors.append(f"{rid}: bonus_facts must be a list")
        if r["should_answer"] and not r["expected_articles"]:
            errors.append(f"{rid}: answerable question needs expected_articles")
        if not r["should_answer"] and r["expected_articles"]:
            errors.append(f"{rid}: refusal question should have no expected_articles")
        for a in r["expected_articles"]:
            if a not in articles:
                errors.append(f"{rid}: {a} is not in {CHUNKS_FILE}")

    print(f"{len(rows)} questions checked")
    for e in errors:
        print("ERROR", e)
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
