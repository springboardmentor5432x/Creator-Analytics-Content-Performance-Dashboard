"""Idempotent demo seeding entry point.

Run with: ``python -m app.scripts.seed_demo``
(equivalent to ``python -m app.seed_demo``).

Seeding only fills records that do not already exist, so running it twice
never duplicates demo data.
"""
from app.seed_demo import main

if __name__ == "__main__":
    main()
