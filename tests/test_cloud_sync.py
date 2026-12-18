"""Unit tests verifying Convex/Cloud DB serialization and atomic relational restoration."""

from __future__ import annotations

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.cloud_sync import restore_db_snapshot, serialize_db_snapshot
from backend.app.database import Base
from backend.app.demo_seed import ensure_base_records, seed_demo_patients
from backend.app.models import ClinicalReview, Department, EscalationAlert, Patient, QueueEntry


def test_cloud_snapshot_serialize_and_restore_roundtrip(tmp_path):
    db_a = tmp_path / "db_a.sqlite"
    db_b = tmp_path / "db_b.sqlite"

    eng_a = create_engine(f"sqlite:///{db_a}", future=True)
    eng_b = create_engine(f"sqlite:///{db_b}", future=True)
    Base.metadata.create_all(bind=eng_a)
    Base.metadata.create_all(bind=eng_b)

    SessA = sessionmaker(autocommit=False, autoflush=False, bind=eng_a, future=True)
    SessB = sessionmaker(autocommit=False, autoflush=False, bind=eng_b, future=True)

    with SessA() as sa:
        ensure_base_records(sa)
        seed_demo_patients(sa)
        snap = serialize_db_snapshot(sa)
        orig_pts = sa.query(Patient).count()
        orig_depts = sa.query(Department).count()
        orig_q = sa.query(QueueEntry).count()
        orig_alerts = sa.query(EscalationAlert).count()
        orig_revs = sa.query(ClinicalReview).count()

    with SessB() as sb:
        restore_db_snapshot(sb, snap)
        assert sb.query(Patient).count() == orig_pts
        assert sb.query(Department).count() == orig_depts
        assert sb.query(QueueEntry).count() == orig_q
        assert sb.query(EscalationAlert).count() == orig_alerts
        assert sb.query(ClinicalReview).count() == orig_revs
        first_p = sb.query(Patient).order_by(Patient.id).first()
        assert first_p is not None
        assert first_p.patient_code.startswith("MNX-")

