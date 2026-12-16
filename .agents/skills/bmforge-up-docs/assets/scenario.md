# UC-ID · Verb and goal

[Project scenarios](README.md) · [Analysis](#analysis) · [Design](#design) · [Artifacts](#artifacts) · [Acceptance](#acceptance)

**Intent** — Proposed, inferred or approved. Cite the requirement or decision.
**Scope** — Name the system boundary and the iteration objective.

## Use case

- **Actor and trigger** — Who needs what, under which conditions?
- **Main flow** — What does the actor do and what observable outcome follows?
- **Alternative** — What changes or remains unchanged on the important exception?

## Analysis

Describe the domain concepts, responsibilities and collaboration without
choosing libraries. Identify shared rules and who owns the decision.

## Design

Name the activity, interfaces, entities and ownership boundaries that matter.
Explain the interaction and failure path. Link shared component scenarios.
Replace the sketch with the actual participants and messages or remove it
when prose alone explains the decision.

```mermaid
sequenceDiagram
    actor User
    participant Boundary
    participant Activity
    User->>Boundary: Request outcome
    Boundary->>Activity: Submit validated input
    alt Accepted
        Activity-->>Boundary: Confirmed result
        Boundary-->>User: Show result
    else Rejected
        Activity-->>Boundary: Reason
        Boundary-->>User: Show unchanged state
    end
```

## Artifacts

Link existing files relative to this page. Name the owning symbol beside
each link. Mark missing or planned work explicitly. Include configuration,
schema, deployment artifacts and tests only where relevant.

## Acceptance

| Scenario | Input | Expected outcome | Test or procedure | Observed result and revision |
| --- | --- | --- | --- | --- |
| Main | Define the trigger | Define the outcome | Identify a check | Not run |
| Alternative | Define the exception | Define the invariant | Identify a check | Not run |

## Open decisions

List differences between approved intent and observations. Identify the
decision needed and its impact. Remove resolved questions after recording
the decision and updating the trace.
