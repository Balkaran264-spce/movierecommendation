"""Download the MovieLens "latest-small" dataset and place the four CSV files in data/.

    python data/download_data.py

Source: GroupLens Research, https://grouplens.org/datasets/movielens/latest/
MovieLens data is free for research/education but may not be redistributed, which is why it is
downloaded here instead of being bundled with the project. Please cite:
F. Maxwell Harper and Joseph A. Konstan. 2015. The MovieLens Datasets: History and Context.
ACM TiiS 5(4), Article 19. https://doi.org/10.1145/2827872
"""
import shutil
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

URL = "https://files.grouplens.org/datasets/movielens/ml-latest-small.zip"
DATA_DIR = Path(__file__).resolve().parent
FILES = ("movies.csv", "ratings.csv", "tags.csv", "links.csv")


def main() -> int:
    if all((DATA_DIR / name).is_file() for name in FILES):
        print("Dataset already present in", DATA_DIR)
        return 0

    print(f"Downloading {URL} ...")
    with tempfile.TemporaryDirectory() as tmp:
        zip_path = Path(tmp) / "ml-latest-small.zip"
        try:
            urllib.request.urlretrieve(URL, zip_path)
        except (urllib.error.URLError, OSError) as exc:
            print(f"\nDownload failed: {exc}")
            print("Manual alternative: open https://grouplens.org/datasets/movielens/latest/ , download")
            print(f"'ml-latest-small.zip', and copy {', '.join(FILES)} into {DATA_DIR}")
            return 1
        with zipfile.ZipFile(zip_path) as zf:
            for name in FILES:
                member = next((m for m in zf.namelist() if m.endswith("/" + name) or m == name), None)
                if member is None:
                    print(f"ERROR: {name} not found inside the zip.")
                    return 1
                with zf.open(member) as src, open(DATA_DIR / name, "wb") as dst:
                    shutil.copyfileobj(src, dst)
    print("Done. Files copied to", DATA_DIR)
    return 0


if __name__ == "__main__":
    sys.exit(main())
