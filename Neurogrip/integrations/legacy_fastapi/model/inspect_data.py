import numpy as np
from pathlib import Path

ROOT = Path("REHAB")

files_to_check = [
    ROOT / "Rehab_assessment" / "d02_processed_data" / "220" / "015_1.npy",
    ROOT / "Rehab_assessment" / "d02_processed_data" / "220" / "016_1.npy",
    ROOT / "Rehab_assessment" / "d02_processed_data" / "221" / "000_1.npy",
    ROOT / "Rehab_exercise" / "d02_processed_data" / "000_1.npy",
    ROOT / "Rehab_exercise" / "d02_processed_data" / "001_1.npy",
    ROOT / "Rehab_exercise" / "d01_raw_data" / "000_1.npy",
]

for path in files_to_check:
    print("\n" + "-" * 60)
    print("File:", path)

    if not path.exists():
        print("FILE NOT FOUND")
        continue

    data = np.load(path, allow_pickle=False)

    print("Shape:", data.shape)
    print("Data type:", data.dtype)

    if np.issubdtype(data.dtype, np.number):
        print("Minimum:", np.min(data))
        print("Maximum:", np.max(data))
        print("Mean:", np.mean(data))
        print("Non-zero values:", np.count_nonzero(data))
        print("Total values:", data.size)
        print("Percentage zeros:",
              round(100 * np.count_nonzero(data == 0) / data.size, 2), "%")