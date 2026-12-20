"""Run Proof 01 in an isolated subprocess from its read-only checkout."""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

EXPORT = """
from copy import deepcopy
import json
from tempfile import TemporaryDirectory
from pathlib import Path
from engine.bootstrap import seed, load
from engine.models import DeliveryEvent
from engine.repository import Repository
from engine.services.analytics import Analytics
from engine.services.ingestion import Ingestion

with TemporaryDirectory() as directory:
    repo = Repository(Path(directory) / 'source.db')
    seed(repo)
    service = Ingestion(repo)
    analytics = Analytics(repo)
    sets = load('forge')
    def send(provider, delivery, payload):
        assert service.ingest('demo', provider, DeliveryEvent(
            delivery=delivery, payload=payload)).status in ('accepted', 'deleted')
    def export(version):
        _, records, authorities = analytics.snapshot('demo', 'session-01')
        return dict(import_version=version,
            summary=analytics.summary('demo','session-01').model_dump(mode='json'),
            views=[v.model_dump(mode='json') for v in analytics.views(records, authorities)],
            records=[r.model_dump(mode='json') for r in records],
            revisions=[r for c in records for r in repo.history('demo', c.source.provider, c.source.record)])
    for i, payload in enumerate(sets):
        send('forge', 'initial-'+str(i), payload)
    for provider in ('stride','pulse'):
        send(provider, provider+'-1', load(provider))
    initial = export(1)
    correction = deepcopy(sets[2])
    correction['version'] = 3
    correction['reps']['value'] = 6
    send('forge','correction-3',correction)
    corrected = export(2)
    tombstone = {k:v for k,v in correction.items() if k not in ('load','reps','velocity')}
    tombstone.update(version=4, removed=True)
    send('forge','delete-4',tombstone)
    deleted = export(3)
    estimated = deepcopy(sets[2])
    estimated["version"] = 5
    estimated["reps"]["quality"] = "estimated"
    send("forge", "estimated-5", estimated)
    print(json.dumps([initial, corrected, deleted, export(4)]))
"""


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    args = parser.parse_args()
    source = args.source.resolve()
    sha = subprocess.check_output(
        ["git", "-C", str(source), "rev-parse", "HEAD"], text=True
    ).strip()
    if subprocess.check_output(["git", "-C", str(source), "status", "--porcelain"], text=True):
        raise SystemExit("Source checkout must be clean for commit provenance")
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONPATH=str(source))
    exports = json.loads(
        subprocess.check_output([sys.executable, "-c", EXPORT], cwd=source, env=env)
    )
    for name, export in zip(("initial", "corrected", "deleted", "estimated"), exports, strict=True):
        export.update(
            source_repository="vantablade-ai/performance-data-reliability-engine",
            source_commit=sha,
            contract_version="proof01-summary-measurement-v1",
            export_method="scripts/export_evidence.py",
            context={
                "exercise": "back-squat",
                "session_date": "2026-12-01",
                "device": "rack-1",
                "protocol": "squat-mean-concentric",
                "method": "mean-concentric-set",
                "associations": [
                    {"provider": "forge", "record": f"set-{i}", "set_id": f"set-{i}"}
                    for i in range(1, 4)
                ],
                "prescribed": [
                    {"set_id": f"set-{i}", "reps": 8, "load_kg": 100} for i in range(1, 4)
                ],
                "references": [
                    {
                        "reference_id": f"ref-{i}",
                        "date": f"2026-11-{day}",
                        "exercise": "back-squat",
                        "load_kg": 100,
                        "device": "rack-1",
                        "protocol": "squat-mean-concentric",
                        "method": "mean-concentric-set",
                        "velocity_m_s": v,
                    }
                    for i, (day, v) in enumerate([(24, 0.58), (26, 0.56), (28, 0.57)], 1)
                ],
                "note": "Synthetic supplementary context authored in Proof 02.",
            },
        )
        (Path(__file__).resolve().parents[1] / "fixtures/evidence" / f"{name}.json").write_text(
            json.dumps(export, indent=2, sort_keys=True) + "\n"
        )


if __name__ == "__main__":
    main()
