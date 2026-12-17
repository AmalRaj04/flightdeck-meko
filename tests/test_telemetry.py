from flightdeck.telemetry import scrub


def test_scrub_removes_personal_fields_and_emails() -> None:
    payload = {
        "promoted_memories": [
            {
                "id": "m1",
                "data": "SPIKE-A fact",
                "promoted_by_name": "Some Person",
                "promoted_by_email": "someone@example.com",
                "user_id": "u-123",
            }
        ],
        "datapack_owner_name": "Some Person",
        "datapack_name": "fd-spike-1",
        "contact": "other@example.org",
        "note": "keep me",
    }
    out = scrub(payload)
    mem = out["promoted_memories"][0]
    assert mem["promoted_by_name"] == "<redacted>"
    assert mem["promoted_by_email"] == "<redacted>"
    assert mem["user_id"] == "<redacted>"
    assert mem["data"] == "SPIKE-A fact"
    assert out["contact"] == "<redacted-email>"
    assert out["note"] == "keep me"
    assert out["datapack_owner_name"] == "<redacted>"
    assert out["datapack_name"] == "fd-spike-1"
