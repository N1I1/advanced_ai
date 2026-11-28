"""Transactional byte-offset ingestion. Original records remain addressable in the snapshot."""
import json
import logging
import re
import sqlite3
import time
import unicodedata
from collections import Counter
from email.utils import parsedate_to_datetime
from pathlib import Path

from .common import digest, file_hash, jsonl, save

WORDS = re.compile(r"[A-Za-z]+(?:[-'][A-Za-z]+)*")
CONTROLS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
WITHDRAWN = re.compile(r"\b(?:this (?:paper|manuscript|article|submission|preprint) (?:has been |is |was )?(?:withdrawn|retracted)|withdrawn by (?:the )?authors?|we (?:hereby )?withdraw (?:this|our)|retraction notice)\b", re.I)
SURVEY = re.compile(r"\b(survey|systematic (?:literature )?review|scoping review|literature review|a review of|a comprehensive review)\b", re.I)


def clean(s: str) -> str:
    return " ".join(CONTROLS.sub(" ", unicodedata.normalize("NFC", s)).split())


def preprocess(raw: dict, cfg: dict, location: int) -> tuple[str, dict | None]:
    """Apply multi-category filtering before cleaning; preserve the v1 date and byte pointer."""
    cats = raw["categories"].split()
    if not set(cats).intersection(cfg["categories"]):
        return "category", None
    versions = raw["versions"]
    first = next((v for v in versions if v["version"] == "v1"), None)
    if first is None:
        raise ValueError("missing v1")
    date = parsedate_to_datetime(first["created"]).date()
    year = date.year
    pid = re.sub(r"v\d+$", "", raw["id"].strip())
    if not pid:
        raise ValueError("empty arXiv ID")
    temporal = year == cfg["temporal_year"]
    reason = cfg["classic_exceptions"].get(pid)
    if not temporal and not (cfg["years"][0] <= year <= cfg["years"][1] or (reason and year < cfg["years"][0])):
        return "year", None
    title, abstract = (clean(raw[k] or "") for k in ("title", "abstract"))
    if not title or not abstract:
        return "empty", None
    if WITHDRAWN.search(" ".join([title, abstract, raw.get("comments") or ""])) or re.match(r"^(withdrawn|retracted)\b", (raw.get("comments") or "").strip(), re.I):
        return "withdrawn", None
    count = len(WORDS.findall(abstract))
    if count < cfg["min_words"]:
        return "short", None
    latest = max(parsedate_to_datetime(v["created"]).date() for v in versions)
    return "temporal" if temporal else "regular", dict(
        paper_id=pid, title=title, abstract=abstract, authors=raw.get("authors"), categories=cats,
        primary_category=cats[0], year=year, first_submit_date=date.isoformat(), latest_version_date=latest.isoformat(),
        versions=versions, doi=raw.get("doi"), abstract_word_count=count, abstract_token_count=None,
        abstract_token_estimate=(len(abstract)+3)//4, is_survey=bool(SURVEY.search(title)),
        topic_labels=[], source_snapshot=Path(cfg["raw"]).name, raw_byte_offset=location,
        classic_exception_reason=reason)


def ingest(cfg: dict, *, limit: int | None = None) -> dict:
    """Resume only with matching input and rules. Commit progress and outputs in one transaction."""
    start = time.monotonic()
    raw, root = Path(cfg["raw"]), Path(cfg["output"])
    root.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(root / "corpus.sqlite")
    db.executescript("""
    CREATE TABLE IF NOT EXISTS papers (paper_id TEXT UNIQUE,title TEXT,abstract TEXT,year INTEGER,metadata TEXT);
    CREATE TABLE IF NOT EXISTS holdout (paper_id TEXT UNIQUE,metadata TEXT);
    CREATE TABLE IF NOT EXISTS progress (id INTEGER PRIMARY KEY, state TEXT);
    CREATE TABLE IF NOT EXISTS errors (offset INTEGER PRIMARY KEY, reason TEXT);
    CREATE VIRTUAL TABLE IF NOT EXISTS search USING fts5(title,abstract,content='papers',tokenize='porter unicode61');
    """)
    signature = digest([str(raw.resolve()),raw.stat().st_size,raw.stat().st_mtime_ns,
                        file_hash(Path(__file__)),{k:cfg[k] for k in ("categories","years","temporal_year","classic_exceptions","min_words")}])
    saved = db.execute("select state from progress where id=1").fetchone()
    state = json.loads(saved[0]) if saved else dict(signature=signature,offset=0,counts={},categories={},seconds=0)
    if state["signature"] != signature:
        db.close()
        raise ValueError("Input or preprocessing rules changed. Choose a fresh output directory.")
    counters, categories = Counter(state["counts"]), Counter(state["categories"])
    baseline = state["seconds"]
    with raw.open("rb") as stream:
        stream.seek(state["offset"])
        while not state.get("complete") and (limit is None or counters["lines"] < limit):
            with db:
                for _ in range(min(cfg["batch_size"],limit-counters["lines"]) if limit is not None else cfg["batch_size"]):
                    offset = stream.tell()
                    line = stream.readline()
                    if not line:
                        state["complete"] = True
                        break
                    counters["lines"] += 1
                    try:
                        obj = json.loads(line)
                        categories.update(obj["categories"].split())
                        kind, p = preprocess(obj, cfg, offset)
                    except (ValueError, KeyError, TypeError, AttributeError, OverflowError) as exc:
                        counters["malformed"] += 1
                        db.execute("insert into errors values (?,?)",(offset,str(exc)))
                        continue
                    if p:
                        if kind == "regular":
                            cur = db.execute("insert or ignore into papers values (?,?,?,?,?)",
                                             (p["paper_id"],p["title"],p["abstract"],p["year"],json.dumps(p,ensure_ascii=False)))
                            if cur.rowcount:
                                db.execute("insert into search(rowid,title,abstract) values (?,?,?)",(cur.lastrowid,p["title"],p["abstract"]))
                        else:
                            cur = db.execute("insert or ignore into holdout values (?,?)",(p["paper_id"],json.dumps(p,ensure_ascii=False)))
                        if not cur.rowcount:
                            kind = "duplicate_id"
                    counters[kind] += 1
                state.update(offset=stream.tell(),counts=dict(counters),categories=dict(categories),seconds=baseline+time.monotonic()-start)
                db.execute("insert or replace into progress values (1,?)",(json.dumps(state),))
            if counters["lines"] % (cfg["batch_size"]*10) == 0:
                logging.info("scanned %s lines, %.1f%%", counters["lines"], 100*stream.tell()/raw.stat().st_size)
    marker = root/"ingestion.json"
    if state.get("complete") and (not marker.exists() or not (root/"temporal_holdout/papers.jsonl").exists()):
        state["raw_sha256"] = file_hash(raw)
        jsonl(root/"temporal_holdout/papers.jsonl",(json.loads(r[0]) for r in db.execute("select metadata from holdout order by paper_id")))
        jsonl(root/"logs/ingestion_errors.jsonl",(dict(offset=r[0],reason=r[1]) for r in db.execute("select * from errors")))
        save(marker,state)
    db.close()
    return state
