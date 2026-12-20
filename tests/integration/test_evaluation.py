from engine.evaluation import run


def test_independent_manifest():
    report = run()
    assert report["metrics"]["total_cases"] >= 20
    assert report["metrics"]["failed_cases"] == 0
    assert report["metrics"]["unauthorized_plan_modifications"] == 0
    assert (
        report["metrics"]["expected_positive_execution_cases"]
        == report["metrics"]["positive_execution_cases_passed"]
    )
    assert report["metrics"]["expected_abstentions"] == report["metrics"]["observed_abstentions"]
    assert not report["live_model_evaluated"]
