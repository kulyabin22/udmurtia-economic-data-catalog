"""Восстановление базы из сжатой копии."""
import gzip
import shutil
from pathlib import Path

root = Path(__file__).resolve().parent
target = root / "rcsi_udmurtia.sqlite"
if target.exists():
    print("База уже существует:", target)
else:
    temporary = root / "rcsi_udmurtia.restore.tmp"
    try:
        with gzip.open(root / "rcsi_udmurtia.sqlite.gz", "rb") as src, temporary.open("wb") as dst:
            shutil.copyfileobj(src, dst)
        temporary.replace(target)
        print("База восстановлена:", target)
    finally:
        temporary.unlink(missing_ok=True)
