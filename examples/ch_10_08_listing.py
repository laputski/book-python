# Extracted from the book automatically. Lines above the mark are not part of the listing.
from stubs import np, vector  # noqa: F401
# --- the listing ---
full = np.zeros((1_000_000, 256), dtype=np.float32)
half = full[:, ::2]                    # представление: соседние числа разделены
scores = half @ vector                 # медленный путь: числа лежат не подряд
compact = np.ascontiguousarray(half)   # одна копия при построении индекса
scores = compact @ vector              # быстрый путь
