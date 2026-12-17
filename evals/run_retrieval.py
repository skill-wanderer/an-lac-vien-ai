"""
Measures search on a labelled set of visitor questions, and shows which score threshold separates
questions the collection answers from ones it doesn't.

    python evals/run_retrieval.py [evals/retrieval.jsonl]

Needs the settings for Gemini and Qdrant, as the app does (dev-op/try_against_prod.py --no-app
provides them). Each line of the set has a question and `pages`: words from the addresses of the
lessons that answer it, any one of which counts as found. Off-topic questions have no pages.
Re-run it after the collection or the embedding model changes.
"""

import asyncio
import json
import statistics
import sys
from pathlib import Path

from app.config import get_settings
from app.dependencies import get_embeddings, get_qdrant
from app.services.retriever import retrieve

THRESHOLDS = (0.5, 0.55, 0.6, 0.62, 0.64, 0.66, 0.68)


async def main(path: Path) -> None:
    settings = get_settings()
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    domains = settings.allowed_domains or None
    found = []
    for row in rows:
        everything = settings.model_copy(update={"RAG_SCORE_THRESHOLD": 0.0})
        passages = await retrieve(row["question"], embeddings=get_embeddings(), qdrant=get_qdrant(), settings=everything, domains=domains)
        found.append((row, [(p.url, p.score) for p in passages]))

    on = [(row, hits) for row, hits in found if row["pages"]]
    off = [hits for row, hits in found if not row["pages"]]

    def rank(row, hits):
        return next((i + 1 for i, (url, _) in enumerate(hits) if any(page in url for page in row["pages"])), None)

    ranks = [rank(row, hits) for row, hits in on]
    print(f"{len(on)} questions with answers, {len(off)} off topic; top {settings.RAG_TOP_K} different passages\n")
    for k in (1, 3, 5, settings.RAG_TOP_K):
        print(f"found in the top {k}: {sum(1 for r in ranks if r and r <= k) / len(ranks):.0%}")
    print(f"mean reciprocal rank: {statistics.mean(1 / r if r else 0 for r in ranks):.3f}")
    print("not found:", [row["question"] for (row, _), r in zip(on, ranks) if not r] or "none")

    best_on, best_off = [hits[0][1] for _, hits in on if hits], [hits[0][1] for hits in off if hits]
    print(f"\nbest score: answered questions {min(best_on):.3f}..{max(best_on):.3f}, off topic {min(best_off):.3f}..{max(best_off):.3f}")
    print(f"\n{'threshold':>9}  found  answered questions left with nothing  off-topic questions left with nothing")
    for t in THRESHOLDS:
        kept = [(row, [u for u, s in hits if s >= t]) for row, hits in on]
        hit = sum(1 for row, urls in kept if any(page in u for u in urls for page in row["pages"]))
        empty_on = sum(1 for _, urls in kept if not urls)
        empty_off = sum(1 for hits in off if not [s for _, s in hits if s >= t])
        marker = "  <- RAG_SCORE_THRESHOLD" if abs(t - settings.RAG_SCORE_THRESHOLD) < 1e-9 else ""
        print(f"{t:9.2f}  {hit:3}/{len(on)}  {empty_on:36}  {empty_off:3}/{len(off)}{marker}")


if __name__ == "__main__":
    asyncio.run(main(Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).with_name("retrieval.jsonl"))))
