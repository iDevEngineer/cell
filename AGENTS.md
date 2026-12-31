# Cell development instructions

## Keep the implementation lean

- Do not add backwards-compatibility code, legacy aliases, shims, dual configuration paths, migration layers, or fallback APIs without a concrete reason. An existing released version, active consumer, or real data migration can justify it; hypothetical future compatibility cannot.
- For local, unpublished development, change the implementation and all callers directly. Remove obsolete names, code paths and settings instead of maintaining deprecated alternatives.
- If compatibility is genuinely necessary, explain the affected consumer or requirement, keep the solution narrow, and remove it when the requirement ends.
- Preserve actual user data and security guarantees; avoiding compatibility scaffolding is not a reason to discard live data, weaken approval checks, or remove intentional interoperability features.
