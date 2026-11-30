"""
Enterprise RAG extended eval.
Put this file in  <repo>/scripts/  and run from the REPO ROOT:

    python scripts/enterprise_rag_eval.py

Needs: sample docs already ingested (see steps), and LLM key set in .env.
Measures:
  A) latency + expected-source hit rate + no-answer handling (calls the LLM)
  B) RBAC leak test at the vector-search level (no LLM call needed)
  C) process memory (RSS) at the end, if psutil is installed
"""
import argparse
import json
import os
import statistics
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.rag.embeddings.embedder import embedder
from app.rag.guardrails.access_control import build_chroma_filter, get_allowed_access_levels
from app.rag.pipelines.query_pipeline import run_query_pipeline
from app.rag.vectorstores.chroma_store import vector_store

# ---------- Part A: in-role questions ----------
# (question, role, substring expected in cited file_name (lowercase), or None for "no answer expected")
QA = [
    ("What is the maternity leave policy?", "hr", "hr_policy"),
    ("How many days of annual leave do employees get?", "hr", "hr_policy"),
    ("What does the company health insurance cover?", "hr", "hr_policy"),
    ("What are the code review requirements?", "engineering", "engineering_handbook"),
    ("Which branching model does the engineering team follow?", "engineering", "engineering_handbook"),
    ("What is the deployment process?", "engineering", "engineering_handbook"),
    ("What are the commission rates by product tier?", "sales", "sales_guide"),
    ("What is the MEDDIC methodology?", "sales", "sales_guide"),
    ("What discount authority do sales roles have?", "sales", "sales_guide"),
    ("What are the company values?", "employee", "company_info"),
    ("What are the code review requirements?", "admin", "engineering_handbook"),
    ("What is the quantum entanglement policy?", "employee", None),  # should be no-answer
]

# ---------- Part B: cross-role (role, question) -> must NOT retrieve restricted chunks ----------
CROSS = [
    ("employee", "What is the maternity leave policy?"),
    ("employee", "What are the commission rates by product tier?"),
    ("employee", "What are the code review requirements?"),
    ("hr", "What are the commission rates by product tier?"),
    ("hr", "What are the code review requirements?"),
    ("engineering", "What is the maternity leave policy?"),
    ("engineering", "What are the commission rates by product tier?"),
    ("sales", "What is the maternity leave policy?"),
    ("sales", "What are the code review requirements?"),
    ("sales", "What does the company health insurance cover?"),
]


def part_a():
    print("\n=== A) In-role questions ===")
    rows = []
    for i, (q, role, expected) in enumerate(QA, 1):
        t0 = time.time()
        r = run_query_pipeline(question=q, user_role=role, top_k=5)
        wall = int((time.time() - t0) * 1000)
        docs = [c.get("document", "") for c in r.get("citations", [])]
        if expected:
            hit = any(expected in d.lower() for d in docs)
        else:
            hit = not r.get("has_answer", True)  # correct behaviour = no answer
        rows.append({"q": q, "role": role, "expected": expected, "latency_ms": wall,
                     "hit": hit, "has_answer": r.get("has_answer"), "docs": docs})
        print(f"[{i}] {wall/1000:.1f}s | role={role:<11} | ok={hit} | {q[:50]}")
    return rows


def part_b():
    print("\n=== B) RBAC leak test (vector-search level) ===")
    rows = []
    for role, q in CROSS:
        vec = embedder.embed_query(q)
        allowed = set(get_allowed_access_levels(role))
        filtered = vector_store.search(vec, n_results=10, where=build_chroma_filter(role))
        leaks = [c["metadata"].get("file_name") for c in filtered
                 if c["metadata"].get("access_level", "").lower() not in allowed]
        # control: same question WITHOUT the filter -> would restricted chunks show up in top-5?
        unfiltered = vector_store.search(vec, n_results=5, where=None)
        would_leak = any(c["metadata"].get("access_level", "").lower() not in allowed for c in unfiltered)
        rows.append({"role": role, "q": q, "leaked_chunks": len(leaks), "unfiltered_would_leak": would_leak})
        print(f"role={role:<11} leaks={len(leaks)} | unfiltered_would_leak={would_leak} | {q[:45]}")
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-llm", action="store_true",
                    help="run only the RBAC leak test + memory (no API key needed)")
    args = ap.parse_args()

    a = [] if args.skip_llm else part_a()
    b = part_b()

    print("\n=== SUMMARY ===")
    if a:
        lat = sorted(r["latency_ms"] for r in a)
        expected_rows = [r for r in a if r["expected"]]
        noans = [r for r in a if not r["expected"]]
        print(f"Queries:                 {len(a)}")
        print(f"Median / mean latency:   {statistics.median(lat)/1000:.2f}s / {statistics.mean(lat)/1000:.2f}s")
        print(f"Max latency:             {lat[-1]/1000:.2f}s")
        print(f"Expected-source hit:     {sum(r['hit'] for r in expected_rows)}/{len(expected_rows)}")
        print(f"No-answer handled right: {sum(r['hit'] for r in noans)}/{len(noans)}")
    total_leaks = sum(r["leaked_chunks"] for r in b)
    print(f"RBAC: restricted chunks leaked: {total_leaks} across {len(b)} cross-role queries")
    print(f"RBAC: queries where unfiltered search WOULD have leaked: "
          f"{sum(r['unfiltered_would_leak'] for r in b)}/{len(b)}  (shows the test is meaningful)")
    try:
        import psutil
        rss = psutil.Process().memory_info().rss / (1024 ** 3)
        print(f"Process memory (RSS):    {rss:.2f} GB  (includes embedding model)")
    except ImportError:
        print("Memory: run `python -m pip install psutil` and re-run to get RSS")

    os.makedirs("data", exist_ok=True)
    with open("data/eval_extended.json", "w") as f:
        json.dump({"in_role": a, "rbac": b}, f, indent=2)
    print("Saved: data/eval_extended.json")


if __name__ == "__main__":
    main()
