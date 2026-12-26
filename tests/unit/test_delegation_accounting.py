from scripts.delegation import meter


def test_claude_breakdown_across_initial_and_resumed_calls_and_aggregate():
    initial = {
        "usage": {
            "input_tokens": 10,
            "cache_read_input_tokens": 100,
            "cache_creation_input_tokens": 30,
            "output_tokens": 5,
        }
    }
    resumed = {
        "usage": {
            "input_tokens": 2,
            "cache_read_input_tokens": 140,
            "cache_creation_input_tokens": 4,
            "output_tokens": 3,
        }
    }

    first = meter.claude(initial)
    second = meter.claude(resumed)

    assert first == {
        "input": 10,
        "cache_read": 100,
        "cache_write": 30,
        "output": 5,
        "total": 145,
    }
    assert second == {
        "input": 2,
        "cache_read": 140,
        "cache_write": 4,
        "output": 3,
        "total": 149,
    }
    assert meter.aggregate([first, second]) == {
        "known": 294,
        "missing": 0,
        "total": 294,
    }


def test_aggregate_marks_total_unknown_when_any_attempt_lacks_usage():
    complete = meter.claude(
        {
            "usage": {
                "input_tokens": 10,
                "cache_read_input_tokens": 100,
                "cache_creation_input_tokens": 30,
                "output_tokens": 5,
            }
        }
    )
    failed = meter.claude({"is_error": True, "result": "CLI failed"})
    zero = meter.claude(
        {
            "usage": {
                "input_tokens": 0,
                "cache_read_input_tokens": 0,
                "cache_creation_input_tokens": 0,
                "output_tokens": 0,
            }
        }
    )

    assert complete["total"] == 145
    assert failed is None
    assert zero == {
        "input": 0,
        "cache_read": 0,
        "cache_write": 0,
        "output": 0,
        "total": 0,
    }
    assert meter.aggregate([complete, failed, zero]) == {
        "known": 145,
        "missing": 1,
        "total": None,
    }
