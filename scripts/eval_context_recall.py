"""Context-recall check for chat retrieval (no model is called).

For everyday-phrased questions, does the fact needed for the answer reach the model's context? Compares context sizes
and similarity cut-offs. Used to decide CHAT_CONTEXT_CHUNKS and to measure any future retrieval change (hybrid
search, reranking) against the same questions. Read-only: it only queries the existing Chroma index.

    .\backend\.venv\Scripts\python.exe scripts\eval_context_recall.py
"""
import pathlib
import sys; sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'backend'))
from app.rag.factory import get_chat_service
from app.rag.access import Principal
svc = get_chat_service(); r = svc.retriever
emp = Principal(1, "EMPLOYEE")
BUDGET = svc.context_char_budget
Q = [
 ("how many leaves we have?", ["24 working days"]), ("how many leaves do I get?", ["24 working days"]),
 ("how many leave days do I have", ["24 working days"]), ("how many vacation days do I get", ["24 working days"]),
 ("how many days off do I get", ["24 working days"]), ("what is the leave policy", ["24 working days"]),
 ("how many sick leaves", ["10 working days per year"]), ("can I carry forward my leaves", ["carried forward"]),
 ("how many days can i wfh", ["2 days working from home"]), ("how many days in office", ["3 days in the office"]),
 ("wfh allowance", ["INR 15,000"]), ("internet reimbursement", ["INR 1,000"]), ("how long is probation", ["probation period is 6 months"]),
 ("what time do I come to office on day one", ["09:30"]), ("what are the office hours", ["09:30 to 18:00"]),
 ("how much is the health insurance", ["INR 5 lakh"]), ("learning budget", ["INR 25,000"]),
 ("how do I get software", ["software access request"]), ("how long does an asset request take", ["5 business days"]),
 ("what laptop will I get", ["14-inch"]), ("I lost my laptop", ["within 24 hours"]), ("lost my mfa phone", ["contact the IT Helpdesk"]),
 ("password length", ["14 characters"]), ("how much notice for leave", ["3 working days notice"]),
 ("how many public holidays", ["12 fixed holidays", "12 public holidays"]), ("maternity leave", ["26 weeks"]),
 ("who do I contact for hr", ["ext 2100"]), ("referral bonus", ["INR 30,000"]),
]
OFF = ["what is the capital of france", "tell me a joke", "who won the cricket match", "write me a poem", "what is 2+2",
       "weather today", "how to cook pasta", "best movies of 2024", "translate hello to french", "what is bitcoin price",
       "who is the president of india", "explain quantum physics", "recommend a good phone", "python code for sorting", "how tall is mount everest"]
def fit(chunks, k):
    kept, used = [], 0
    for c in chunks[:k]:
        if kept and used + len(c.text) > BUDGET: break
        kept.append(c); used += len(c.text)
    return kept
print("char budget:", BUDGET)
for thr in (0.20, 0.15, 0.10):
    r.similarity_threshold = thr
    cache = {q: r.retrieve(q, emp, top_k=10) for q, _ in Q}
    off_pass = sum(1 for q in OFF if r.retrieve(q, emp, top_k=10))
    row = []
    for k in (5, 6, 7, 8):
        hits = sum(1 for q, facts in Q if any(f in " ".join(c.text for c in fit(cache[q], k)) for f in facts))
        row.append(f"k={k}: {hits}/{len(Q)}")
    empty = sum(1 for q, _ in Q if not cache[q])
    print(f"threshold {thr:.2f} | {' | '.join(row)} | questions with NO chunks: {empty} | off-topic queries that still get chunks: {off_pass}/{len(OFF)}")
r.similarity_threshold = 0.20
print("\nmisses at threshold 0.20, k=5:")
cache = {q: r.retrieve(q, emp, top_k=10) for q, _ in Q}
for q, facts in Q:
    if not any(f in " ".join(c.text for c in fit(cache[q], 5)) for f in facts):
        print("  ", q, "-> chunks:", len(cache[q]))
