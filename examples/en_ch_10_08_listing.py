# Extracted from the book automatically. Lines above the mark are not part of the listing.
from stubs import np, vector  # noqa: F401
# --- the listing ---
full = np.zeros((1_000_000, 256), dtype=np.float32)
half = full[:, ::2]                    # a view: neighbouring numbers are apart
scores = half @ vector                 # slow path: the numbers are not adjacent
compact = np.ascontiguousarray(half)   # one copy, made at index build time
scores = compact @ vector              # fast path
