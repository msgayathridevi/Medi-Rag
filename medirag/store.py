"""SQLite storage: chunk text and metadata, FTS5 (BM25) index, sqlite-vec index."""
import hashlib
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path

import sqlite_vec

from medirag import config

MAX_CHARS = 900


@dataclass(frozen=True)
class Chunk:
    id: int
    doc: str      # file name
    title: str    # H1 of the file
    section: str  # H2/H3 heading
    text: str

    @property
    def full_text(self) -> str:
        # Headings carry the subject ("Metformin"), which the body often omits.
        return f"{self.title} - {self.section}\n{self.text}"


def connect(path: Path = None) -> sqlite3.Connection:
    path = path or config.DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.enable_load_extension(True)
    sqlite_vec.load(conn)
    conn.enable_load_extension(False)
    return conn


def split_markdown(text: str, filename: str) -> list[tuple[str, str, str]]:
    """Return (title, section, body) tuples, one per section, splitting long ones by paragraph."""
    title, section, lines, out = filename, "Introduction", [], []

    def flush():
        body = "\n".join(lines).strip()
        lines.clear()
        part = ""
        for para in re.split(r"\n\s*\n", body):
            if part and len(part) + len(para) > MAX_CHARS:
                out.append((title, section, part))
                part = ""
            part = f"{part}\n\n{para}".strip()
        if part:
            out.append((title, section, part))

    for line in text.splitlines():
        heading = re.match(r"(#{1,3})\s+(.*)", line)
        if heading:
            flush()
            if len(heading[1]) == 1:
                title, section = heading[2].strip(), "Introduction"
            else:
                section = heading[2].strip()
        else:
            lines.append(line)
    flush()
    return out


def _create_tables(conn: sqlite3.Connection, dimensions: int):
    for table in ("chunks", "chunks_fts", "chunks_vec", "chunk_hashes", "meta"):
        conn.execute(f"DROP TABLE IF EXISTS {table}")
    conn.execute("CREATE TABLE chunks (id INTEGER PRIMARY KEY, doc TEXT, title TEXT, section TEXT, text TEXT)")
    conn.execute("CREATE VIRTUAL TABLE chunks_fts USING fts5(body, tokenize='porter unicode61')")
    conn.execute(f"CREATE VIRTUAL TABLE chunks_vec USING vec0(embedding float[{dimensions}])")
    conn.execute("CREATE TABLE chunk_hashes (id INTEGER PRIMARY KEY, hash TEXT)")
    conn.execute("CREATE TABLE meta (embed_model TEXT)")
    conn.execute("INSERT INTO meta VALUES (?)", (config.EMBED_MODEL,))


def _built_with(conn: sqlite3.Connection) -> str | None:
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'meta'").fetchone():
        return None
    return conn.execute("SELECT embed_model FROM meta").fetchone()[0]


def sync(conn: sqlite3.Connection, data_dir: Path, embed) -> dict[str, int]:
    """Bring the index in line with data_dir, embedding only new or edited sections.

    Everything is rebuilt if there is no index yet or the embedding model changed,
    because vectors from different models cannot be compared.
    """
    rows = []
    for path in sorted(Path(data_dir).glob("*.md")):
        for title, section, body in split_markdown(path.read_text(encoding="utf-8"), path.stem):
            rows.append((path.name, title, section, body))
    if not rows:
        raise ValueError(f"No .md files with content in {data_dir}")

    full = _built_with(conn) != config.EMBED_MODEL
    old = {}  # hash -> ids already indexed with that exact content
    if not full:
        for chunk_id, digest in conn.execute("SELECT id, hash FROM chunk_hashes"):
            old.setdefault(digest, []).append(chunk_id)

    new = []
    for row in rows:
        digest = hashlib.sha256("\x1f".join(row).encode()).hexdigest()
        if old.get(digest):
            old[digest].pop()  # unchanged: keep its stored vector
        else:
            new.append((digest, row))
    stale = [chunk_id for ids in old.values() for chunk_id in ids]

    # Embed before writing, so a failure here leaves the index untouched.
    vectors = embed([f"{title} - {section}\n{body}" for _, (_, title, section, body) in new]) if new else []
    with conn:  # one transaction: all changes or none
        conn.execute("BEGIN")
        if full:
            _create_tables(conn, len(vectors[0]))
        for chunk_id in stale:
            for sql in ("DELETE FROM chunks WHERE id = ?", "DELETE FROM chunk_hashes WHERE id = ?",
                        "DELETE FROM chunks_fts WHERE rowid = ?", "DELETE FROM chunks_vec WHERE rowid = ?"):
                conn.execute(sql, (chunk_id,))
        for (digest, row), vec in zip(new, vectors):
            chunk_id = conn.execute("INSERT INTO chunks (doc, title, section, text) VALUES (?,?,?,?)", row).lastrowid
            conn.execute("INSERT INTO chunk_hashes VALUES (?,?)", (chunk_id, digest))
            conn.execute("INSERT INTO chunks_fts (rowid, body) VALUES (?,?)", (chunk_id, " ".join(row[1:])))
            conn.execute("INSERT INTO chunks_vec (rowid, embedding) VALUES (?,?)",
                         (chunk_id, sqlite_vec.serialize_float32(vec)))
    return {"added": len(new), "removed": len(stale), "unchanged": len(rows) - len(new)}
