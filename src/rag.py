"""Basit RAG (R1/R2/L10): repodaki dokumanlardan soru cevaplama, AI Gateway uzerinden LLM.

- Parcalama (chunking): basliklara ve paragraflara gore, ortusmeli
- Getirme: BM25 (ek bagimlilik yok). Sonraki adim: Qdrant + embedding ile hibrit arama.
- Uretim: gateway /v1/chat/completions (model "auto" ya da "qwen"); yanitta kaynaklar listelenir
- Degerlendirme: rag_eval.yaml'daki sorular icin hit@k ve MRR

Kullanim:
  python src/rag.py --eval                                  # getirme kalitesi
  set RAG_API_KEY=demo-chat-key
  python src/rag.py "Sandbox 30 gun sonra ne olur?" --gateway https://<route>
"""
from __future__ import annotations

import argparse
import math
import os
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
DOCS = ["REHBER.md", "YOL_HARITASI_ILAN.md", "EGZERSIZLER.md", "README.md", "SENARYOLAR.md"]
TOKEN = re.compile(r"[a-z0-9çğıöşü]+")


@dataclass
class Chunk:
    source: str
    heading: str
    text: str


def tokenize(text: str) -> list[str]:
    return TOKEN.findall(text.lower().replace("İ", "i").replace("I", "ı"))


def chunk_markdown(source: str, text: str, size: int = 900, overlap: int = 150) -> list[Chunk]:
    chunks: list[Chunk] = []
    heading = ""
    buf = ""
    for block in re.split(r"\n\s*\n", text):
        block = block.strip()
        if not block:
            continue
        if block.startswith("#"):
            if buf:
                chunks.append(Chunk(source, heading, buf.strip()))
                buf = ""
            heading = block.splitlines()[0].lstrip("#").strip()
            block = "\n".join(block.splitlines()[1:]).strip()
            if not block:
                continue
        if len(buf) + len(block) > size and buf.strip():
            chunks.append(Chunk(source, heading, buf.strip()))
            buf = buf[-overlap:]
        while len(block) > size:  # tek basina cok uzun paragraf: ortusmeli pencerelerle bol
            cut = block.rfind(" ", 0, size)
            cut = cut if cut > size // 2 else size
            chunks.append(Chunk(source, heading, (buf + "\n\n" + block[:cut]).strip()))
            buf, block = "", block[max(cut - overlap, 1):]
        buf += "\n\n" + block
    if buf.strip():
        chunks.append(Chunk(source, heading, buf.strip()))
    return chunks


class BM25:
    def __init__(self, chunks: list[Chunk], k1: float = 1.5, b: float = 0.75) -> None:
        self.chunks, self.k1, self.b = chunks, k1, b
        self.docs = [tokenize(c.heading + " " + c.text) for c in chunks]
        self.tf = [Counter(d) for d in self.docs]
        self.avgdl = sum(map(len, self.docs)) / max(len(self.docs), 1)
        df = Counter(t for d in self.docs for t in set(d))
        n = len(self.docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    def search(self, query: str, k: int = 3) -> list[tuple[float, Chunk]]:
        q = tokenize(query)
        scores = []
        for i, tf in enumerate(self.tf):
            dl = len(self.docs[i])
            s = sum(self.idf.get(t, 0) * tf[t] * (self.k1 + 1) /
                    (tf[t] + self.k1 * (1 - self.b + self.b * dl / self.avgdl)) for t in q if t in tf)
            scores.append((s, i))
        best = sorted(scores, reverse=True)[:k]
        return [(round(s, 3), self.chunks[i]) for s, i in best if s > 0]


def load_index(root: Path = ROOT, docs: list[str] = DOCS) -> BM25:
    chunks: list[Chunk] = []
    for name in docs:
        p = root / name
        if p.exists():
            chunks += chunk_markdown(name, p.read_text(encoding="utf-8"))
    return BM25(chunks)


def build_messages(question: str, hits: list[tuple[float, Chunk]]) -> list[dict]:
    context = "\n\n".join(f"[{i + 1}] ({c.source} - {c.heading})\n{c.text[:700]}"
                          for i, (_, c) in enumerate(hits))
    system = ("Sadece verilen baglama dayanarak kisa cevap ver. Baglamda yoksa 'Dokumanlarda yok' de. "
              "Cevabin sonunda kullandigin kaynak numaralarini [1] gibi yaz.")
    return [{"role": "system", "content": system},
            {"role": "user", "content": f"Baglam:\n{context}\n\nSoru: {question}"}]


def ask(question: str, gateway: str, key: str, model: str = "auto", k: int = 3) -> dict:
    import httpx  # sadece canli sorguda gerekli

    hits = load_index().search(question, k)
    body = {"model": model, "temperature": 0, "max_tokens": 200, "messages": build_messages(question, hits)}
    r = httpx.post(f"{gateway.rstrip('/')}/v1/chat/completions", json=body,
                   headers={"Authorization": f"Bearer {key}"}, timeout=90)
    r.raise_for_status()
    return {"answer": r.json()["choices"][0]["message"]["content"].strip(),
            "sources": [f"{c.source} > {c.heading} (skor {s})" for s, c in hits],
            "model": r.headers.get("x-gateway-model"), "cache": r.headers.get("x-cache")}


def evaluate(index: BM25, qa: list[dict], k: int = 3) -> dict:
    hits, rr = 0, 0.0
    detail = []
    for item in qa:
        found = [c.source for _, c in index.search(item["q"], k)]
        rank = found.index(item["source"]) + 1 if item["source"] in found else 0
        hits += rank > 0
        rr += 1 / rank if rank else 0
        detail.append({"q": item["q"], "beklenen": item["source"], "bulunan": found, "sira": rank})
    n = max(len(qa), 1)
    return {"hit_at_k": round(hits / n, 3), "mrr": round(rr / n, 3), "k": k, "n": len(qa), "detay": detail}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("question", nargs="?")
    ap.add_argument("--eval", action="store_true")
    ap.add_argument("--gateway", default=os.environ.get("RAG_GATEWAY", "http://127.0.0.1:8081"))
    ap.add_argument("--model", default="auto")
    ap.add_argument("-k", type=int, default=3)
    a = ap.parse_args()
    if a.eval:
        qa = yaml.safe_load((ROOT / "rag_eval.yaml").read_text(encoding="utf-8"))
        res = evaluate(load_index(), qa, a.k)
        for d in res["detay"]:
            print(("OK  " if d["sira"] else "YOK ") + f"{d['q']}  -> {d['bulunan']}")
        print(f"hit@{a.k}={res['hit_at_k']}  MRR={res['mrr']}  (n={res['n']})")
        return
    if not a.question:
        ap.error("bir soru yaz ya da --eval kullan")
    key = os.environ.get("RAG_API_KEY")
    if not key:
        hits = load_index().search(a.question, a.k)
        print("RAG_API_KEY yok: sadece getirilen parcalar gosteriliyor")
        for s, c in hits:
            print(f"- {c.source} > {c.heading} (skor {s})")
        return
    out = ask(a.question, a.gateway, key, a.model, a.k)
    print(out["answer"])
    print("\nKaynaklar:", *out["sources"], sep="\n- ")
    print(f"(model={out['model']}, onbellek={out['cache']})")


if __name__ == "__main__":
    main()
