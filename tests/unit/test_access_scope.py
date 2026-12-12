from app.core.access_scope import (
    DataClassification,
    EmptyScopeGrantResolver,
    GeographyLevel,
    GeographyScope,
    OrganizationLevel,
    OrganizationScope,
    ScopeGrant,
    ScopeRequirement,
    access_is_allowed,
    scope_matches,
)


CONSTITUENCY_NANDGAON = GeographyScope(GeographyLevel.CONSTITUENCY, "nandgaon")
DISTRICT_NASHIK = GeographyScope(GeographyLevel.DISTRICT, "nashik")
STATE_MAHARASHTRA = GeographyScope(GeographyLevel.STATE, "maharashtra")
DEPARTMENT_REVENUE = OrganizationScope(OrganizationLevel.DEPARTMENT, "revenue")
DEPARTMENT_RURAL = OrganizationScope(OrganizationLevel.DEPARTMENT, "rural")
OFFICE_NANDGAON = OrganizationScope(OrganizationLevel.OFFICE, "nandgaon-office")
OFFICE_MANMAD = OrganizationScope(OrganizationLevel.OFFICE, "manmad-office")


def test_exact_scope_match_is_allowed():
    requirement = ScopeRequirement(geography=CONSTITUENCY_NANDGAON)
    assert scope_matches(requirement, [ScopeGrant(geography=CONSTITUENCY_NANDGAON)])


def test_missing_scope_grants_deny_by_default():
    requirement = ScopeRequirement(geography=CONSTITUENCY_NANDGAON)
    resolver = EmptyScopeGrantResolver()
    assert not scope_matches(requirement, resolver.resolve("user-1"))
    assert not scope_matches(requirement, None)


def test_constituency_grant_does_not_imply_district_or_state():
    grant = ScopeGrant(geography=CONSTITUENCY_NANDGAON)
    assert not scope_matches(ScopeRequirement(geography=DISTRICT_NASHIK), [grant])
    assert not scope_matches(ScopeRequirement(geography=STATE_MAHARASHTRA), [grant])


def test_department_grant_does_not_grant_another_department():
    grant = ScopeGrant(organization=DEPARTMENT_REVENUE)
    assert not scope_matches(ScopeRequirement(organization=DEPARTMENT_RURAL), [grant])


def test_office_grant_does_not_grant_another_office():
    grant = ScopeGrant(organization=OFFICE_NANDGAON)
    assert not scope_matches(ScopeRequirement(organization=OFFICE_MANMAD), [grant])


def test_record_assignment_narrows_matching_scope():
    grant = ScopeGrant(
        geography=CONSTITUENCY_NANDGAON,
        record_ids=frozenset({"case-1"}),
    )
    assigned = ScopeRequirement(
        geography=CONSTITUENCY_NANDGAON,
        record_id="case-1",
        record_assignment_required=True,
    )
    unassigned = ScopeRequirement(
        geography=CONSTITUENCY_NANDGAON,
        record_id="case-2",
        record_assignment_required=True,
    )
    assert scope_matches(assigned, [grant])
    assert not scope_matches(unassigned, [grant])


def test_record_limited_grant_does_not_authorize_a_collection_or_new_record():
    grant = ScopeGrant(
        geography=CONSTITUENCY_NANDGAON,
        record_ids=frozenset({"case-1"}),
    )
    collection_requirement = ScopeRequirement(geography=CONSTITUENCY_NANDGAON)
    new_record_requirement = ScopeRequirement(
        geography=CONSTITUENCY_NANDGAON,
        record_id=None,
    )

    assert not scope_matches(collection_requirement, [grant])
    assert not scope_matches(new_record_requirement, [grant])


def test_record_assignment_cannot_expand_geographic_scope():
    grant = ScopeGrant(
        geography=CONSTITUENCY_NANDGAON,
        record_ids=frozenset({"case-1"}),
    )
    out_of_scope_record = ScopeRequirement(
        geography=DISTRICT_NASHIK,
        record_id="case-1",
        record_assignment_required=True,
    )
    assert not scope_matches(out_of_scope_record, [grant])


def test_rbac_and_scope_are_both_required():
    requirement = ScopeRequirement(geography=CONSTITUENCY_NANDGAON)
    grant = [ScopeGrant(geography=CONSTITUENCY_NANDGAON)]
    assert access_is_allowed(
        rbac_permission_granted=True,
        classification=DataClassification.GENERAL_OPERATIONAL,
        classification_permissions=frozenset(),
        requirement=requirement,
        grants=grant,
    )
    assert not access_is_allowed(
        rbac_permission_granted=False,
        classification=DataClassification.GENERAL_OPERATIONAL,
        classification_permissions=frozenset(),
        requirement=requirement,
        grants=grant,
    )
    assert not access_is_allowed(
        rbac_permission_granted=True,
        classification=DataClassification.GENERAL_OPERATIONAL,
        classification_permissions=frozenset(),
        requirement=requirement,
        grants=[],
    )


def test_sensitive_classification_requires_explicit_existing_permission():
    requirement = ScopeRequirement(geography=CONSTITUENCY_NANDGAON)
    grant = [ScopeGrant(geography=CONSTITUENCY_NANDGAON)]
    assert not access_is_allowed(
        rbac_permission_granted=True,
        classification=DataClassification.GRIEVANCE_CONTACT,
        classification_permissions=frozenset(),
        requirement=requirement,
        grants=grant,
    )
    assert access_is_allowed(
        rbac_permission_granted=True,
        classification=DataClassification.GRIEVANCE_CONTACT,
        classification_permissions=frozenset({"grievances.contact.view"}),
        requirement=requirement,
        grants=grant,
    )


def test_unimplemented_classifications_fail_closed():
    requirement = ScopeRequirement(geography=CONSTITUENCY_NANDGAON)
    grant = [ScopeGrant(geography=CONSTITUENCY_NANDGAON)]
    assert not access_is_allowed(
        rbac_permission_granted=True,
        classification=DataClassification.RESTRICTED_POLITICAL_ANALYSIS,
        classification_permissions=frozenset(),
        requirement=requirement,
        grants=grant,
    )
    assert not access_is_allowed(
        rbac_permission_granted=True,
        classification=DataClassification.SYSTEM_CREDENTIALS,
        classification_permissions=frozenset(),
        requirement=requirement,
        grants=grant,
    )


def test_required_but_empty_scope_information_denies():
    assert not scope_matches(ScopeRequirement(), [ScopeGrant()])


def test_scope_tuple_requires_one_matching_explicit_grant():
    requirement = ScopeRequirement(
        geography=CONSTITUENCY_NANDGAON,
        organization=OFFICE_NANDGAON,
    )
    grants = [
        ScopeGrant(geography=CONSTITUENCY_NANDGAON),
        ScopeGrant(organization=OFFICE_NANDGAON),
    ]
    assert not scope_matches(requirement, grants)
