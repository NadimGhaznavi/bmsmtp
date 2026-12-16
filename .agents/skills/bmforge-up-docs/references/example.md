# UC-07 · Reschedule a collection

Worked example for a fictional dispatch application. The sample paths
illustrate links from `docs/up/UC-07.md`. Replace them with real project paths.

**Intent** — The dispatcher may change a collection time until the driver
starts the route. Assume the architect approved this rule in decision D-04.
The interaction below is a proposed design.

## Use case

A dispatcher opens a scheduled collection and chooses a new time. The
dispatcher and driver should then see the same new time. If the driver
has already left, the old time must remain and the dispatcher must see why.

## Analysis

The dispatcher proposes a time. The route knows whether it has started.
Scheduling owns the decision. The schedule is authoritative for both readers.

## Design

The editor submits the proposed time through the application's HTTP boundary.
The scheduling activity requests a conditional update through the schedule
interface. It checks route state at write time, so a stale view cannot
overwrite a departure recorded while the editor was open.

```mermaid
sequenceDiagram
    actor Dispatcher
    participant Editor
    participant Scheduling
    participant Schedule
    Dispatcher->>Editor: Move collection
    Editor->>Scheduling: Submit time and collection ID
    Scheduling->>Schedule: Change time if route has not started
    alt Changed
        Schedule-->>Scheduling: Committed time
        Scheduling-->>Editor: Confirm time
        Editor-->>Dispatcher: Show saved time
    else Route started
        Schedule-->>Scheduling: Rejected
        Scheduling-->>Editor: Return rejection
        Editor-->>Dispatcher: Restore old time and explain
    end
```

## Artifacts

In the application page, write actual links such as the following.

```markdown
- [Timeline editing](components/timeline.md) owns the displayed result.
- [Scheduling activity](../../dispatch/activity/Reschedule.py) decides the response.
- [Schedule interface](../../dispatch/interface/ScheduleDb.py) owns the conditional write.
- [Scenario tests](../../tests/test_reschedule.py) exercise both route states.
```

The timeline page links back with `[UC-07](../UC-07.md)`. Searching for
`ScheduleDb.py` finds the decision even when the source file has no comments.

## Acceptance and gap

- Before departure, move a collection from 09:00 to 10:00. Reload both views.
  Both must show 10:00. Planned, not run.
- Open the editor at 09:00, record departure, then submit an edit to 10:00.
  Both views must retain 09:00 and the editor must explain the rejection.
  Planned, not run.

Suppose inspection finds only a browser-side check. Record the missing
write-time guard as a gap against D-04. Keep the approved rule intact.
A documentation-only iteration ends with that finding.
