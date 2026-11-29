from app.models.constituency import Constituency, ConstituencyArea


def test_constituency_has_case_insensitive_unique_code_index():
    indexes = {
        index.name: index
        for index in Constituency.__table__.indexes
    }
    assert "uq_constituency_code_ci" in indexes
    assert indexes["uq_constituency_code_ci"].unique is True


def test_area_has_case_insensitive_unique_code_index():
    indexes = {
        index.name: index
        for index in ConstituencyArea.__table__.indexes
    }
    assert "uq_constituency_area_code_ci" in indexes
    assert indexes["uq_constituency_area_code_ci"].unique is True


def test_area_parent_relationship_uses_composite_foreign_key():
    constraints = {
        constraint.name: constraint
        for constraint in ConstituencyArea.__table__.constraints
    }

    fk = constraints["fk_constituency_area_parent_same_constituency"]
    assert [column.name for column in fk.columns] == [
        "constituency_id",
        "parent_id",
    ]
    assert [element.target_fullname for element in fk.elements] == [
        "constituency.areas.constituency_id",
        "constituency.areas.id",
    ]


def test_area_composite_foreign_key_target_has_unique_constraint():
    constraints = {
        constraint.name: constraint
        for constraint in ConstituencyArea.__table__.constraints
    }

    unique = constraints["uq_constituency_areas_constituency_id_id"]
    assert tuple(column.name for column in unique.columns) == (
        "constituency_id",
        "id",
    )
