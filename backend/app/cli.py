"""python -m app.cli build-synthetic | import-homecredit /path/application_train.csv"""
import sys

from . import data


def main() -> None:
    if len(sys.argv) < 2:
        print(__doc__)
        return
    cmd = sys.argv[1]
    if cmd == "build-synthetic":
        ds = data.build_synthetic()
        print(f"synthetic: dev={len(ds['dev'])} test={len(ds['test'])}")
    elif cmd == "import-homecredit" and len(sys.argv) > 2:
        ds = data.import_home_credit(sys.argv[2])
        print(f"home_credit: dev={len(ds['dev'])} test={len(ds['test'])}")
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
