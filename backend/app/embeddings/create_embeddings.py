"""Build a Qdrant collection from the processed scripture files.

Run from the backend/ folder. Examples:

    # same text and model as the live app, written to a NEW test collection
    python -m app.embeddings.create_embeddings --collection mythverse_clean --text clean

    # a different embedding model
    python -m app.embeddings.create_embeddings --collection mythverse_bge \
        --model BAAI/bge-small-en-v1.5 --text clean

The live collection "mythverse" is protected: the script refuses to touch it
unless you add --overwrite-live.

--text clean     embed only the readable English (Gita translation, Bible verse text)
--text template  embed the old labelled template (Sanskrit, Hindi meaning, labels)

Whatever is embedded, the stored payload "text" stays the labelled template, so the
app's display code (passage_for_display) keeps working unchanged.
"""

import argparse
import json
import os
import uuid
from pathlib import Path

from dotenv import load_dotenv
from fastembed import SparseTextEmbedding, TextEmbedding
from qdrant_client import QdrantClient, models

load_dotenv()

BASE_DIR = Path(__file__).resolve().parents[2]
GITA_PATH = BASE_DIR / "data" / "hinduism" / "processed" / "bhagavad_gita.json"
BIBLE_PATH = BASE_DIR / "data" / "christianity" / "processed" / "bible.json"

LIVE_COLLECTION = "mythverse"
BATCH_SIZE = 256


def parse_args():
    parser = argparse.ArgumentParser(description="Build a MythVerse Qdrant collection")
    parser.add_argument("--collection", required=True, help="name of the collection to (re)create")
    parser.add_argument(
        "--model",
        default="sentence-transformers/all-MiniLM-L6-v2",
        help="fastembed dense model, e.g. BAAI/bge-small-en-v1.5",
    )
    parser.add_argument("--text", choices=["clean", "template"], default="clean")
    parser.add_argument(
        "--overwrite-live",
        action="store_true",
        help="allow deleting and rebuilding the live 'mythverse' collection",
    )
    return parser.parse_args()


# ---------------------------------------------------------------
# Text for each verse
# ---------------------------------------------------------------
def gita_stored_text(verse):
    # Same shape as before: passage_for_display() parses this template.
    return f"""
    Bhagavad Gita

    Chapter {verse['chapter']}
    Verse {verse['verse']}

    Sanskrit:
    {verse['sanskrit']}

    Translation:
    {verse['translation']}

    Meaning:
    {verse['meaning']}
    """


def bible_stored_text(verse):
    return f"""
    Bible

    Book:
    {verse['reference']}

    Chapter:
    {verse['chapter']}

    Verse:
    {verse['verse']}

    Text:
    {verse['text']}
    """


def gita_embed_text(verse, mode):
    if mode == "template":
        return gita_stored_text(verse)
    # English translation only. The "meaning" field is Hindi, which an English
    # embedding model reads as noise. It is only a fallback when the translation is empty.
    translation = (verse.get("translation") or "").strip()
    return translation or (verse.get("meaning") or "").strip()


def bible_embed_text(verse, mode):
    if mode == "template":
        return bible_stored_text(verse)
    return (verse.get("text") or "").strip()


def load_records(mode):
    """Return (stored_text, embed_text, metadata) for every verse."""
    records = []

    with open(GITA_PATH, "r", encoding="utf-8") as file:
        for verse in json.load(file):
            stored = gita_stored_text(verse)
            embed = gita_embed_text(verse, mode) or stored
            records.append(
                (
                    stored,
                    embed,
                    {
                        "religion": "Hinduism",
                        "book": "Bhagavad Gita",
                        "chapter": verse["chapter"],
                        "verse": verse["verse"],
                    },
                )
            )

    with open(BIBLE_PATH, "r", encoding="utf-8") as file:
        for verse in json.load(file):
            stored = bible_stored_text(verse)
            embed = bible_embed_text(verse, mode) or stored
            records.append(
                (
                    stored,
                    embed,
                    {
                        "religion": "Christianity",
                        "book": "Bible",
                        "reference": verse["reference"],
                        "chapter": verse["chapter"],
                        "verse": verse["verse"],
                    },
                )
            )

    return records


# ---------------------------------------------------------------
# Main
# ---------------------------------------------------------------
def main():
    args = parse_args()

    if args.collection == LIVE_COLLECTION and not args.overwrite_live:
        raise SystemExit(
            f"Refusing to rebuild the live collection '{LIVE_COLLECTION}'. "
            "Use a new name such as mythverse_clean, or add --overwrite-live if you are sure."
        )

    client = QdrantClient(
        url=os.getenv("QDRANT_URL"),
        api_key=os.getenv("QDRANT_API_KEY"),
        timeout=120,
    )

    print(f"Collection : {args.collection}")
    print(f"Dense model: {args.model}")
    print(f"Embedded   : {args.text} text")

    dense_model = TextEmbedding(model_name=args.model)
    sparse_model = SparseTextEmbedding(model_name="Qdrant/bm25")

    size = len(next(iter(dense_model.embed(["size probe"]))))
    print(f"Vector size: {size}")

    records = load_records(args.text)
    print(f"Total verses: {len(records)}")

    existing = [c.name for c in client.get_collections().collections]
    if args.collection in existing:
        client.delete_collection(collection_name=args.collection)
        print("Existing collection deleted.")

    client.create_collection(
        collection_name=args.collection,
        vectors_config={
            "dense": models.VectorParams(size=size, distance=models.Distance.COSINE)
        },
        sparse_vectors_config={
            "sparse": models.SparseVectorParams(
                # IDF modifier lets BM25 weight rare words properly
                modifier=models.Modifier.IDF,
                index=models.SparseIndexParams(on_disk=False),
            )
        },
    )

    for field in ("religion", "book"):
        client.create_payload_index(
            collection_name=args.collection,
            field_name=field,
            field_schema=models.PayloadSchemaType.KEYWORD,
        )
    print("Collection and payload indexes created.")

    for start in range(0, len(records), BATCH_SIZE):
        batch = records[start : start + BATCH_SIZE]
        texts = [embed for _, embed, _ in batch]

        dense = list(dense_model.embed(texts))
        sparse = list(sparse_model.embed(texts))

        points = [
            models.PointStruct(
                id=str(uuid.uuid4()),
                vector={
                    "dense": dense[i].tolist(),
                    "sparse": models.SparseVector(
                        indices=sparse[i].indices.tolist(),
                        values=sparse[i].values.tolist(),
                    ),
                },
                payload={"text": batch[i][0], **batch[i][2]},
            )
            for i in range(len(batch))
        ]

        client.upsert(collection_name=args.collection, points=points)
        print(f"Uploaded {min(start + BATCH_SIZE, len(records))}/{len(records)}", end="\r")

    info = client.get_collection(args.collection)
    print(f"\nDone. '{args.collection}' now holds {info.points_count} points.")


if __name__ == "__main__":
    main()
