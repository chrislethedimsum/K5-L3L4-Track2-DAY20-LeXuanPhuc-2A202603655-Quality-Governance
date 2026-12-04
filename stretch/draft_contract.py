import argparse
import re
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lib.contracts import load_contract
from lib.io import canonical, read_jsonl, write_json, write_text
from lib.llm import draft
from lib.paths import CONTRACTS, DATA, RESULTS
from stretch.draft_review import review


def _strip_fence(text: str) -> str:
    return re.sub(r"\A\s*```(?:ya?ml)?\s*\n|\n```\s*\Z", "", text.strip())


def _valid_shape(doc: object) -> bool:
    if not isinstance(doc, dict):
        return False
    schema = doc.get("schema")
    if not isinstance(schema, list) or not schema or not isinstance(schema[0], dict):
        return False
    props = schema[0].get("properties")
    if not isinstance(props, list):
        return False
    return all(isinstance(prop, dict) and isinstance(prop.get("name"), str) for prop in props)


def run(out):
    """Nhận thư mục results cần ghi bản nháp, đối chiếu và usage.
    Trả danh sách vấn đề từ bản nháp so với hợp đồng chuẩn.
    Xử lý YAML sai hoặc YAML bọc trong code fence. Mặc định mock.
    Mẫu tối đa 50 lần nhận cho bản nháp mock có 4 sai lệch.

    Khi bị kẹt, xem docs/PSEUDOCODE.md và B-M1 s97.
    """
    out = Path(out)
    rows = read_jsonl(DATA / "integration/order_events.jsonl")[:50]
    samples = []
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("after"), dict):
            continue
        after = row["after"]
        samples.append({
            key: after.get(key)
            for key in ("order_id", "customer_id", "status", "amount_vnd", "currency", "event_at")
        })

    messages = [
        {
            "role": "system",
            "content": (
                "Generate an ODCS v3.2.0 YAML DataContract with schema[0].properties "
                "describing fields, logicalType, required, enum, primaryKey, and classification."
            ),
        },
        {
            "role": "user",
            "content": f"Draft an ODCS v3.2.0 contract from these order event samples:\n{canonical(samples)}",
        },
    ]

    raw_reply = draft(messages, out)
    cleaned = _strip_fence(raw_reply)
    write_text(out / "stretch/draft.odcs.yaml", cleaned + "\n")

    try:
        doc = yaml.safe_load(cleaned)
    except yaml.YAMLError:
        doc = None

    if not _valid_shape(doc):
        issues = ["INVALID_DRAFT"]
    else:
        orders = load_contract(CONTRACTS / "orders.odcs.yaml")
        customers = load_contract(CONTRACTS / "customers.odcs.yaml")
        issues = review(doc, orders, customers)

    write_json(out / "stretch/draft_review.json", {"issues": issues})
    return issues


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="So bản nháp ODCS với hợp đồng chuẩn")
    parser.add_argument("--out", type=Path, default=RESULTS)
    print("\n".join(run(parser.parse_args().out)))
