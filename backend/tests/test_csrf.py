"""CSRF token signing and refresh-rotation binding tests."""
from app.security.csrf import issue_csrf_token, verify_csrf_token


def test_csrf_token_is_bound_to_session_and_current_refresh_token():
    session_id = "session-123"
    first_refresh = "first-refresh-secret-value"
    second_refresh = "second-refresh-secret-value"
    token = issue_csrf_token(session_id, first_refresh)

    assert verify_csrf_token(token, session_id, first_refresh)
    assert not verify_csrf_token(token, "different-session", first_refresh)
    assert not verify_csrf_token(token, session_id, second_refresh)
    assert not verify_csrf_token("malformed-token", session_id, first_refresh)
