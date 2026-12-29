import numpy as np

index = np.zeros((1_000_000, 128), dtype=np.float32)   # row-major order

index[42]          # 128 adjacent numbers: eight neighbouring 64-byte lines
index[:, 42]       # 1,000,000 numbers, 512 bytes apart: a line for each

index.flags["C_CONTIGUOUS"]    # True: the rows lie consecutively
index.T.flags["C_CONTIGUOUS"]  # False: the transpose has a different order
