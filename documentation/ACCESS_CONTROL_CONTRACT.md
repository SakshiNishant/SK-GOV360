# SK-GOV360 Access-Control Contract

**Status: Persistent assignment model, repository, administration APIs, and database-independent evaluation are implemented in source. Migration application and enforcement on Department/Grievance resource routes remain pending.** No database operation was performed.

## Authorization composition

An access decision requires the intersection of:

1. Existing centralized RBAC permission.
2. An explicit applicable scope grant when the resource is scoped.
3. A record assignment when the resource requires individual assignment.
4. An explicit classification permission for protected classes.

Missing scope data, unavailable grant resolution, a required-but-empty scope, or an unmapped protected classification denies access. The evaluator remains database-independent; `AccessScopeRepository` supplies explicit active grants through its resolver interface.

## Scope dimensions

- Geography is an exact `(level, identifier)` pair at Constituency, District, or State level.
- Organization is an exact `(level, identifier)` pair at Department or Office level.
- Record assignments are optional restrictions within a matching scope. A record assignment cannot override a geography or organization mismatch.
- For Grievance, the resolver can verify the existing `grievances.assigned_to_id` relationship when a caller marks individual assignment as required. No second grievance-assignment table is created; other record types fail closed until their owner provides an approved assignment source.
- A grant is one explicit tuple. Separate geography and office grants are not combined to manufacture a scope tuple. No parent/child inheritance is inferred.

## Classification permissions

The existing grievance permissions map as follows:

| Classification | Explicit permission |
|---|---|
| General operational | Existing endpoint/domain permission only |
| Citizen grievance case | `grievances.view` |
| Grievance contact | `grievances.contact.view` |
| Grievance narrative/content | `grievances.content.view` |
| Restricted Political Analysis | Not implemented; denied by the evaluator |
| System credentials/encryption secrets | Not a user-facing data permission; denied by the evaluator |

No Political Analysis permission or production role mapping is invented here.

## Super Admin

Super Admin remains authoritative by role membership; `User.is_super_admin` is not used for authorization. Ordinary administrative permissions retain the existing Super Admin bypass. Grievance contact and content permissions require explicit RolePermission checks even for Super Admin. The RBAC seed policy excludes those two codes from automatic assignment. Existing database role-permission rows were not inspected or changed; any current explicit grants remain effective.

No emergency-access bypass is provided. `AccessScopeRepository` resolves explicit, unexpired, non-revoked assignments. The empty resolver remains fail-closed. Resource routes are not yet wired to this resolver, and scope enforcement is therefore not complete for existing business APIs.

## Assignment persistence and administration

- `core.user_scope_assignments` stores exact geography and/or organization tuples, the grant actor, reason, expiry, update actor, and revocation actor/timestamp.
- Scope grants require an expiry, are append/revoke oriented, and cannot be deleted through the application grant API. The migration gives the application role no DELETE privilege.
- Constituency scopes reference the existing constituency entity. District and State scopes are accepted only when their names exist in existing Constituency district/state attributes; no geography entities are recreated.
- Department and Office scopes reference existing directory entities. Department scopes do not authorize offices; Office scopes do not authorize the whole Department.
- Access-scope administration endpoints use `access_scopes.view` and `access_scopes.manage`. The RBAC seeder registers these permission codes but does not assign them to ordinary roles.
- Grant, expiry update, and revoke operations write mandatory audit events in the same transaction. Emergency access remains unavailable and has no bypass endpoint.
- `expires_at` is required by the API and database model. Existing role/permission rows were not modified; the migration was not applied.

## Sensitive information handling

Content Team receives no grievance permission by default. Research Team receives no grievance permission by default. Viewer/Auditor receives no contact or narrative permission by default. Sensitive data must not be copied to routine notifications, logs, or AI prompts without separately approved controls.


## Latest access-scope activation status — 2026-12-11

- The `core.user_scope_assignments` migration is included in the current isolated test database chain, whose verified revision is `fb7a1c9d3e20`. This does not mean persistent scope assignment is active.
- Existing route modules use the shared `get_scope_resolver` / `require_scoped_access` helpers. Because `SCOPE_ASSIGNMENTS_ENABLED=false`, the resolver intentionally avoids querying the assignment table and returns no ordinary-user grants; scoped operations therefore fail closed. The configured Super Admin role-membership bypass remains limited to permitted data classifications; protected Grievance contact/content still requires explicit permissions.
- Do not enable persistent scope assignments until the dedicated scope-assignment PostgreSQL acceptance, role matrix, exact tuple semantics and route coverage have passed review. The main database remains untouched.
