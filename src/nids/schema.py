"""Single source of truth for NetFlow v2 columns and the model feature set.

Column names follow ``NetFlow v2 Features.csv`` shipped with both Kaggle datasets
(``dhoogla/nfunswnb15v2`` and ``dhoogla/nfcsecicids2018v2``).
"""
from __future__ import annotations

import hashlib
import json
from typing import Iterable

LABEL_COL = "Label"
FAMILY_COL = "Attack"
BENIGN_FAMILY = "Benign"

# 43 flow features of the NetFlow v2 schema, in the order of the official description.
NETFLOW_V2_FEATURES: tuple[str, ...] = (
    "IPV4_SRC_ADDR", "IPV4_DST_ADDR", "L4_SRC_PORT", "L4_DST_PORT", "PROTOCOL",
    "L7_PROTO", "IN_BYTES", "OUT_BYTES", "IN_PKTS", "OUT_PKTS",
    "FLOW_DURATION_MILLISECONDS", "TCP_FLAGS", "CLIENT_TCP_FLAGS", "SERVER_TCP_FLAGS",
    "DURATION_IN", "DURATION_OUT", "MIN_TTL", "MAX_TTL", "LONGEST_FLOW_PKT",
    "SHORTEST_FLOW_PKT", "MIN_IP_PKT_LEN", "MAX_IP_PKT_LEN", "SRC_TO_DST_SECOND_BYTES",
    "DST_TO_SRC_SECOND_BYTES", "RETRANSMITTED_IN_BYTES", "RETRANSMITTED_IN_PKTS",
    "RETRANSMITTED_OUT_BYTES", "RETRANSMITTED_OUT_PKTS", "SRC_TO_DST_AVG_THROUGHPUT",
    "DST_TO_SRC_AVG_THROUGHPUT", "NUM_PKTS_UP_TO_128_BYTES", "NUM_PKTS_128_TO_256_BYTES",
    "NUM_PKTS_256_TO_512_BYTES", "NUM_PKTS_512_TO_1024_BYTES", "NUM_PKTS_1024_TO_1514_BYTES",
    "TCP_WIN_MAX_IN", "TCP_WIN_MAX_OUT", "ICMP_TYPE", "ICMP_IPV4_TYPE", "DNS_QUERY_ID",
    "DNS_QUERY_TYPE", "DNS_TTL_ANSWER", "FTP_COMMAND_RET_CODE",
)

# Columns never fed to a model, with the reason (ARCHITECTURE.md §8, D3).
EXCLUDE_COLS: dict[str, str] = {
    "IPV4_SRC_ADDR": "host identifier (D3)",
    "IPV4_DST_ADDR": "host identifier (D3)",
    "L4_SRC_PORT": "port: testbed/service specific, leakage risk (D3)",
    "L4_DST_PORT": "port: testbed/service specific, leakage risk (D3)",
    "DNS_QUERY_ID": "random DNS transaction id: identifier, not flow behaviour",
    LABEL_COL: "target",
    FAMILY_COL: "attack family, kept separately for per-family recall",
}

# Features considered before the Stage 1 audit.
CANDIDATE_FEATURES: tuple[str, ...] = tuple(
    f for f in NETFLOW_V2_FEATURES if f not in EXCLUDE_COLS
)

# Features excluded on the basis of the Stage 1 audit (experiments/stage1_data_audit.json:
# datasets.*.label_auc_univariate, datasets.*.artifact_checks, alignment.distributions).
AUDIT_EXCLUDED: dict[str, str] = {
    "MIN_TTL": "testbed artifact: TTL separates labels almost perfectly in UNSW "
               "(univariate label AUC 0.994) via host/OS-specific values (D4)",
    "MAX_TTL": "same as MIN_TTL (D4)",
    "ICMP_TYPE": "semantic mismatch: non-zero on TCP flows, coincides with non-zero "
                 "retransmission counters; not ICMP information",
    "ICMP_IPV4_TYPE": "same as ICMP_TYPE (ICMP_TYPE // 256)",
    "FTP_COMMAND_RET_CODE": "constant 0 in NF-CSE-CIC-IDS2018-v2 (1 unique value): "
                            "extraction asymmetry, no information in one domain",
    "FLOW_DURATION_MILLISECONDS": "uint32 wrap-around values (~2**32/1000 ms, p99 ~4.29e6 in "
                                  "both datasets) correlated with the label; "
                                  "DURATION_IN / DURATION_OUT are kept",
}

# Final model feature set used for every model and both transfer directions.
COMMON_FEATURES: tuple[str, ...] = tuple(
    f for f in CANDIDATE_FEATURES if f not in AUDIT_EXCLUDED
)

# Non-feature fields the detector copies into alert metadata when present.
META_FIELDS: tuple[str, ...] = (
    "IPV4_SRC_ADDR", "IPV4_DST_ADDR", "L4_SRC_PORT", "L4_DST_PORT",
)


def feature_hash(cols: Iterable[str]) -> str:
    """Stable short hash of an ordered feature list (order matters for the model)."""
    payload = json.dumps(list(cols), separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()[:12]
