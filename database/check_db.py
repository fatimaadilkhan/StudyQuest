import sqlite3
from pathlib import Path

db_path = Path(__file__).parent / "studyquest.db"
conn = sqlite3.connect(db_path)

tables = conn.execute(
    "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
).fetchall()

for (name,) in tables:
    print(name)

print(f"\n{len(tables)} tables found")