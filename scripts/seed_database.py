"""Create tables and seed demo data.   Usage:  python scripts/seed_database.py [--reset]"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.database.seed import seed  # noqa: E402
from app.database.session import Base, SessionLocal, engine, init_db  # noqa: E402


def main() -> None:
    if "--reset" in sys.argv:
        from app import models  # noqa: F401
        Base.metadata.drop_all(engine)
        print("Dropped all tables.")
    init_db()
    with SessionLocal() as db:
        print("Seeded demo data." if seed(db) else "Database already seeded (use --reset to rebuild).")


if __name__ == "__main__":
    main()
