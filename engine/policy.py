from datetime import datetime, timedelta

from engine.models import Action


def eligibility(evidence, analytics, plan, policy, now, disputed=False):
    reasons = []
    ctx = evidence.context
    if disputed:
        reasons.append("evidence_conflict")
    if plan.exercise != ctx.exercise or policy.exercise != ctx.exercise:
        reasons.append("exercise_mismatch")
    if (ctx.device, ctx.protocol) != (policy.device, policy.protocol) or not analytics.comparable:
        reasons.append("incompatible_protocol")
    if not analytics.complete:
        reasons.append("completion_unmet")
    if (
        len(ctx.prescribed) != policy.required_sets
        or plan.sets != policy.required_sets
        or plan.reps != policy.required_reps
        or any(p.reps != policy.required_reps or p.load_kg != plan.load_kg for p in ctx.prescribed)
    ):
        reasons.append("prescription_mismatch")
    if policy.require_measured_velocity and any(s.velocity_m_s is None for s in analytics.sets):
        reasons.append("velocity_missing")
    relevant = [
        v
        for v in evidence.views
        if v.authoritative
        and v.measurement.metric in ("external_load", "repetitions", "bar_velocity")
        and v.measurement.quality == "measured"
    ]
    if not relevant or any(
        not timedelta(0)
        <= now - datetime.fromisoformat(v.timestamp)
        <= timedelta(days=policy.max_evidence_age_days)
        for v in relevant
    ):
        reasons.append("evidence_stale")
    if plan.load_kg + policy.increment_kg > 2000:
        reasons.append("load_bound")
    options = (
        []
        if reasons
        else [
            Action(
                action_id="increase-load",
                action_type="increase_external_load",
                before_kg=plan.load_kg,
                after_kg=round(plan.load_kg + policy.increment_kg, 9),
            )
        ]
    )
    return options, sorted(reasons)
