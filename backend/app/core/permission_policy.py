"""Shared permission policy constants used by authorization and RBAC seeding."""

# These permissions always require an explicit RolePermission grant, including
# for users who belong to the Super Admin role.
SENSITIVE_PERMISSION_CODES = frozenset(
    {
        "grievances.contact.view",
        "grievances.content.view",
    }
)


def super_admin_assignable_permission_codes(permission_codes):
    """Exclude sensitive permissions from automatic Super Admin seeding."""
    return frozenset(permission_codes) - SENSITIVE_PERMISSION_CODES

# No production permission code for restricted political analysis currently
# exists. Do not add one here without an approved permission design.
