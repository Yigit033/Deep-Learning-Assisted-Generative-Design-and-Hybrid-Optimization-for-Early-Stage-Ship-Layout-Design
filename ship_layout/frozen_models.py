"""Digests of frozen model checkpoints and the datasets they were trained on.

Product module. A checkpoint is loaded only when its SHA-256 matches the value
recorded at freeze time. These constants are the audit trail linking a shipped
model to its training data; change them only together with a new frozen run.
"""
import hashlib

# Metric engineering dataset (V2) behind the metric rankers.
METRIC_V2_DATASET_HASH="8a3d72d84c71f06829a4a9bc89fa5df6b56b4ea2f8204f6d28ac20f0ae0e049a"
METRIC_V2_DATASET_SOURCE="ba9941df795c17650a477ea532ed95743b5cef56"

# Network-aware rankers (P0.7) used by Studio for corridor-network projects.
NETWORK_DIGESTS={"pairwise.json":"73b572568acd07600b93e888559c17f40e185fa6aa1cbb4f581b973ef518ebe0",
 "graph.pt":"164eb042331ed8871016cce1aa9765a1f643dc5fcb825e0f97d4e3108947ba10",
 "no_edges.pt":"133d813d0e0e1d9acd5a94db722c6b2207c8adf7468f8fc6480188555dcb8a60",
 "tabular.pt":"4ce7f7ccd25b6dec8153c82d176b91f2d046627cd03cb4d273862d9079d46e41"}


def verify_hashes(root,expected):
    for name,digest in expected.items():
        if hashlib.sha256((root/name).read_bytes()).hexdigest()!=digest:
            raise ValueError("frozen file digest mismatch: "+name)
