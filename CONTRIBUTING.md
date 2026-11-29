
# CONTRIBUTING AND BRANCH MANAGEMENT

## 1. Main Branch

main

The main branch must always contain a working integrated application.

No direct feature development on main.

## 2. Workstream Branches

- frontend
- backend
- vision
- extraction
- rules
- reports-dashboard

Each branch owns a separate functional module.

## 3. File Ownership

| Directory | Owner |
|---|---|
| frontend/ | frontend |
| backend/app/api/ | backend |
| backend/app/core/ | backend |
| backend/app/database/ | backend |
| backend/app/models/ | backend |
| backend/app/vision/ | vision |
| backend/app/extraction/ | extraction |
| backend/app/rules/ | rules |
| backend/app/ingredients/ | rules |
| backend/app/reports/ | reports-dashboard |
| frontend/src/features/dashboard/ | reports-dashboard |
| backend/tests/ | Each module owns its tests |

Shared files are maintained centrally:

- backend/app/main.py
- backend/app/schemas/
- backend/app/models/__init__.py
- backend/requirements.txt
- frontend/src/types/
- API_CONTRACT.md
- DATABASE_SCHEMA.md

Do not independently modify shared files from multiple branches.

If a shared change is necessary, submit a proposal before implementation.

## 4. Development Workflow

Start from the latest main branch.

```bash
git checkout main
git pull origin main

git checkout -b vision
```

After implementation:

```bash
git add .
git commit -m "feat(vision): implement OCR pipeline"

git push origin vision
```

Create a pull request:

vision -> main

Do not merge without CI passing.

## 5. Commit Convention

feat: new functionality

fix: bug fixes

refactor: code restructuring

test: adding tests

docs: documentation

chore: maintenance

Examples:

feat(vision): add image quality detection

feat(extraction): add structured field extraction

fix(rules): correct MRP validation

docs(api): update extraction response contract

## 6. Integration Rules

- Never modify another module's internal files.
- Use public service interfaces.
- Never access another module's private database implementation.
- Use shared Pydantic schemas.
- Avoid circular imports.
- Do not duplicate dependencies.
- Do not hardcode API response structures in multiple places.
- Never change API contracts without updating the documentation.
- Add integration tests when module behavior changes.

## 7. Merge Order

Recommended initial merge order:

1. backend
2. rules
3. vision
4. extraction
5. frontend
6. reports-dashboard

The order establishes the database, API and processing interfaces before full integration.

If parallel development is required, modules must first implement against the agreed contracts and use mock adapters until dependencies are merged.

## 8. Pull Request Checklist

- [ ] Correct branch.
- [ ] No unrelated file changes.
- [ ] Tests pass.
- [ ] No secrets committed.
- [ ] No duplicate models.
- [ ] API contracts respected.
- [ ] Error handling implemented.
- [ ] Documentation updated.
- [ ] No breaking changes to other modules.

## 9. Conflict Prevention

If two workstreams need to change a shared file:

1. Stop the conflicting edits.
2. Identify the required change.
3. Agree on one interface.
4. Make the shared change through a maintainer-controlled PR.
5. Rebase dependent branches.
6. Continue development.

Do not solve conflicts by blindly accepting one branch's version.
