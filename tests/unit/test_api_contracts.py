from fastapi import FastAPI
import json

from fastapi.exceptions import RequestValidationError

from app.core.api_errors import (
    install_api_error_handlers,
    request_validation_handler,
    sanitize_validation_errors,
    validation_error_response,
)


def test_validation_handler_keeps_legacy_shape_and_hides_input():
    secret_value = "citizen-private-value-7f9e"
    safe_errors = sanitize_validation_errors(
        [{
            "type": "string_too_long",
            "loc": ("body", "subject"),
            "msg": "String should have at most 3 characters",
            "input": secret_value,
            "ctx": {"max_length": 3, "submitted_value": secret_value},
        }]
    )

    assert isinstance(safe_errors, list)
    assert "input" not in safe_errors[0]
    assert "ctx" not in safe_errors[0]
    assert secret_value not in repr(safe_errors)


def test_handler_is_registered_for_all_routes():
    app = FastAPI()
    install_api_error_handlers(app)

    assert app.exception_handlers[RequestValidationError] is request_validation_handler


def test_validation_response_preserves_detail_envelope_without_input():
    secret_value = "private-response-value-3e1a"
    response = validation_error_response(
        [{
            "type": "string_too_long",
            "loc": ("body", "subject"),
            "msg": "String should have at most 3 characters",
            "input": secret_value,
            "ctx": {"max_length": 3},
        }]
    )
    body = json.loads(response.body)

    assert response.status_code == 422
    assert list(body) == ["detail"]
    assert "input" not in body["detail"][0]
    assert "ctx" not in body["detail"][0]
    assert secret_value not in response.body.decode()
