"""Every sector and subsector must have a beginner explanation (run from the repo root, no DB needed)."""
import sys
from app.services.subsector_taxonomy import TAXONOMY
from app.services.subsector_blurbs import SECTORS, SUBSECTORS, STYLES

slugs = {s["slug"] for sec in TAXONOMY for s in sec["subsectors"]}
sectors = {sec["slug"] for sec in TAXONOMY}
bad = []
bad += [f"missing subsector blurb: {s}" for s in sorted(slugs - set(SUBSECTORS))]
bad += [f"blurb for unknown subsector: {s}" for s in sorted(set(SUBSECTORS) - slugs)]
bad += [f"missing sector blurb: {s}" for s in sorted(sectors - set(SECTORS))]
for s, row in SUBSECTORS.items():
    if len(row) != 4 or row[0] not in STYLES or not all(isinstance(x, str) and x.strip() for x in row):
        bad.append(f"malformed: {s}")
for b in bad:
    print("FAIL", b)
print(f"{len(slugs)} subsectors, {len(sectors)} sectors checked")
sys.exit(1 if bad else 0)
