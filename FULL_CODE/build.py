"""Reproduce organizer benchmark independently of model training."""

from pathlib import Path
import subprocess, sys

ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT.parent / "R1_Phantom_StockOut_Detector"
A = ROOT.parent / "artifacts"


def run(*args):
    subprocess.run([sys.executable, *args], check=True)


def benchmark(pack=PACK, a=A, data=None, evaluator=None):
    data = data or pack / "data"
    a.mkdir(exist_ok=True, parents=True)
    run(pack / "baseline/baseline.py", "--data", data, "--out-dir", a / "baseline")
    run(
        evaluator or pack / "evaluate.py",
        "--submission",
        a / "baseline/R1_predictions_dev.csv",
        "--truth",
        data / "dev_truth.csv",
        "--out",
        a / "baseline.json",
    )


if __name__ == "__main__":
    benchmark()
