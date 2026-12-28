"""V6 public DEV closed-domain route with explicit independent pins."""
import argparse,json
from pathlib import Path
from atomic_route_d3 import run
p=argparse.ArgumentParser()
for arg in ("bundle","vocabulary","trusted-bundle-sha256","trusted-vocabulary-sha256",
            "trusted-domain"): p.add_argument("--"+arg,required=True)
p.add_argument("--trusted-revision",type=int,required=True)
a=p.parse_args()
o=run(Path(a.bundle).read_bytes(),Path(a.vocabulary).read_bytes(),
      trusted_bundle_sha256=a.trusted_bundle_sha256,
      trusted_vocabulary_sha256=a.trusted_vocabulary_sha256,
      trusted_domain=a.trusted_domain,trusted_revision=a.trusted_revision)
print(json.dumps(o,sort_keys=True,ensure_ascii=False,separators=(",",":")))
raise SystemExit(0 if o["status"]=="RULE_BASED_CLOSED_DOMAIN_ONLY" else 2)
