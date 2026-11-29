import pytest
from pydantic import ValidationError

from app.schemas.constituency import (
    AreaCreate,
    ConstituencyCreate,
    ConstituencyUpdate,
)


def test_constituency_patch_accepts_valid_partial_update():
    payload = ConstituencyUpdate(name="Nandgaon")
    assert payload.name == "Nandgaon"
    assert payload.model_fields_set == {"name"}


@pytest.mark.parametrize(
    "payload",
    [
        {"name": None},
        {"district": None},
        {"state": None},
        {"is_active": None},
        {},
    ],
)
def test_constituency_patch_rejects_null_or_empty_payload(payload):
    with pytest.raises(ValidationError):
        ConstituencyUpdate(**payload)


def test_constituency_patch_allows_nullable_description():
    payload = ConstituencyUpdate(description=None)
    assert payload.description is None


@pytest.mark.parametrize("field", ["name", "code", "district", "state"])
@pytest.mark.parametrize("value", ["", " ", "   ", "\t"])
def test_constituency_create_rejects_blank_required_text(field, value):
    payload = {
        "name": "Nandgaon",
        "code": "NAN",
        "district": "Nashik",
        "state": "Maharashtra",
    }
    payload[field] = value

    with pytest.raises(ValidationError):
        ConstituencyCreate(**payload)


def test_constituency_create_trims_required_text():
    payload = ConstituencyCreate(
        name="  Nandgaon  ",
        code="  nan  ",
        district="  Nashik  ",
        state="  Maharashtra  ",
    )

    assert payload.name == "Nandgaon"
    assert payload.code == "nan"
    assert payload.district == "Nashik"
    assert payload.state == "Maharashtra"


@pytest.mark.parametrize("field", ["name", "district", "state"])
@pytest.mark.parametrize("value", ["", " ", "   ", "\t"])
def test_constituency_update_rejects_blank_text(field, value):
    with pytest.raises(ValidationError):
        ConstituencyUpdate(**{field: value})


@pytest.mark.parametrize("field", ["name", "code"])
@pytest.mark.parametrize("value", ["", " ", "   ", "\t"])
def test_area_create_rejects_blank_required_text(field, value):
    payload = {
        "constituency_id": "11111111-1111-1111-1111-111111111111",
        "name": "Village",
        "code": "VIL",
    }
    payload[field] = value

    with pytest.raises(ValidationError):
        AreaCreate(**payload)


def test_area_create_trims_required_text():
    payload = AreaCreate(
        constituency_id="11111111-1111-1111-1111-111111111111",
        name="  Village  ",
        code="  vil  ",
    )

    assert payload.name == "Village"
    assert payload.code == "vil"
