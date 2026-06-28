#!/usr/bin/env python3
"""LongMemEval evaluation harness.

Usage:
    # Against running server with sample fixture:
    python scripts/eval_longmemeval.py

    # Against full dataset:
    python scripts/eval_longmemeval.py --dataset /path/to/longmemeval.json --verbose
"""

import argparse
import asyncio
import json
import time
from collections import defaultdict
from pathlib import Path

import httpx


async def _wait_for_job(
    client: httpx.AsyncClient, tenant_id: str, job_id: str, max_wait: float = 30.0
) -> None:
    deadline = time.monotonic() + max_wait
    while time.monotonic() < deadline:
        resp = await client.get(f"/v1/jobs/{job_id}", params={"tenant_id": tenant_id})
        if resp.status_code == 200:
            data = resp.json()
            if data["status"] == "ready":
                return
            if data["status"] == "failed":
                raise RuntimeError(f"job {job_id} failed: {data.get('error')}")
        await asyncio.sleep(0.1)
    raise TimeoutError(f"job {job_id} did not complete in {max_wait}s")


async def run_eval(examples: list[dict], base_url: str, verbose: bool) -> int:
    category_results: dict[str, dict[str, int]] = defaultdict(lambda: {"correct": 0, "total": 0})

    async with httpx.AsyncClient(base_url=base_url, timeout=60.0) as client:
        for example in examples:
            example_id = example["id"]
            category = example.get("category", "unknown")
            gold = example["gold_answer"]

            # ephemeral tenant per example keeps sessions isolated
            resp = await client.post("/v1/tenants", json={"name": f"eval-{example_id}"})
            resp.raise_for_status()
            tenant_id = resp.json()["id"]

            # ingest each session as a single memory
            for idx, session in enumerate(example["sessions"]):
                content = "\n".join(
                    f"{turn['role'].upper()}: {turn['content']}" for turn in session
                )
                mem_resp = await client.post(
                    "/v1/memories",
                    json={
                        "tenant_id": tenant_id,
                        "user_id": "eval_user",
                        "session_id": f"session_{idx}",
                        "content": content,
                    },
                )
                mem_resp.raise_for_status()
                job_id = mem_resp.json()["job_id"]
                await _wait_for_job(client, tenant_id, job_id)

            # retrieve
            retrieve_resp = await client.post(
                "/v1/retrieve",
                json={"tenant_id": tenant_id, "query": example["question"], "limit": 5},
            )
            retrieve_resp.raise_for_status()
            retrieved_text = " ".join(r["content"] for r in retrieve_resp.json()["results"])

            # substring match: gold answer appears in retrieved context
            correct = gold.lower() in retrieved_text.lower()
            category_results[category]["total"] += 1
            if correct:
                category_results[category]["correct"] += 1

            if verbose:
                tag = "PASS" if correct else "FAIL"
                print(f"[{tag}] {example_id} ({category}): expected '{gold}'")

    total_correct = sum(v["correct"] for v in category_results.values())
    total = sum(v["total"] for v in category_results.values())
    accuracy = total_correct / total * 100 if total else 0.0

    print("\n=== LongMemEval Results ===")
    print(f"Overall: {total_correct}/{total} = {accuracy:.1f}%")
    for cat, counts in sorted(category_results.items()):
        acc = counts["correct"] / counts["total"] * 100 if counts["total"] else 0.0
        print(f"  {cat}: {counts['correct']}/{counts['total']} = {acc:.1f}%")

    return 0 if accuracy == 100.0 else 1


def main() -> None:
    parser = argparse.ArgumentParser(description="LongMemEval evaluation harness")
    parser.add_argument(
        "--dataset",
        default="tests/fixtures/longmemeval_sample.json",
        help="Path to dataset JSON (list of {id, category, sessions, question, gold_answer})",
    )
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument("--verbose", action="store_true")
    args = parser.parse_args()
    examples = json.loads(Path(args.dataset).read_text())
    raise SystemExit(asyncio.run(run_eval(examples, args.base_url, args.verbose)))


if __name__ == "__main__":
    main()
