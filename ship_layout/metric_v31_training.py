"""Run the same learning curve on the separately gated V3.1 producer."""
import argparse,re
from pathlib import Path
from .metric_dataset_v31 import VERSION
from .metric_learning_curve import run
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",required=True)
    p.add_argument("--dataset",type=Path,default=Path("data/processed/metric-v31"))
    p.add_argument("--output",type=Path,default=Path("results/metric-v31-learning-curve"))
    a=p.parse_args()
    if not re.fullmatch("[0-9a-f]{40}",a.source):raise ValueError("exact producer commit required")
    run(a.dataset,a.output,expected_source=a.source,expected_version=VERSION)
if __name__=="__main__":main()
