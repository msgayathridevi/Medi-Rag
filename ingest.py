"""Update the search index from data/*.md. Only new or edited sections are embedded."""
from medirag import config, models, store

if __name__ == "__main__":
    changes = store.sync(store.connect(), config.DATA_DIR, models.embed)
    print(", ".join(f"{name}: {count}" for name, count in changes.items()))
