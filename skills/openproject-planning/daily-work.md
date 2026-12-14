# Daily work with the user

This is the routine for a working day with the user. It clears small items and
decisions quickly, so the rest of the day goes to the larger work. The user
approves from chat and cannot approve what the chat does not show. Commands are
in [SKILL.md](SKILL.md). Steps that depend on the project, such as where to
check premises, how to validate and commit, and which statuses to set, are in
the project's own instructions and memory.

## Order of the day

1. **Stats.** Run `milestones.py` and show the deadline table and any version
    conflicts.
2. **Unclear items.** Run `unclear.py` and go through the items with the user so
    their specifications can be clarified. This is the first agenda item.
    Remove the label once an item's gap is closed.
3. **Findings.** Run `milestones.py --items --until` with today's date and go
    through the findings under "No deadline" with the user, one line each:
    agents file them without a version, and the user has not decided on them
    yet. Leave out the tasks the user has accepted but not scheduled. For each
    finding, the user names a version and, where it belongs to one, a parent,
    puts it on hold or rejects it. A finding left undecided comes up again the
    next day. A finding that blocks scheduled work has that work's deadline, so
    it comes up under the blockers instead.
4. **Agent batch.** Run `ready.py` and offer a batch of small items, in the
    format below. Implement the items the user checks.
5. **Blockers.** Run `blockers.py` and discuss the items that are small
    themselves but hold up the most work, nearest deadline first. A decision
    that takes more than a sentence to describe is raised here, in its own
    message if it needs one.
6. **Loop.** Run `ready.py` and `blockers.py` again after the decisions and the
    batch land, and repeat steps 4 and 5 until no new small item is ready and
    no blocker can be settled in the session.
7. **Push list.** Run `blockers.py --others` and list the inputs others still
    owe, with the owner, the date they are needed by and what they hold up. The
    user decides whom to ask, and may choose not to.
8. **Larger tasks.** Name a few larger ready items for the day. The user works
    on them in separate sessions.
9. **End of day.** When the user returns, report what was done and the actions
    the user must take, then run `milestones.py` and show the updated stats.
    Then run `deficits.py` and show its table, and name the open deficits that
    show 100% of work done, because a deficit is closed by hand.

## Agent batch

**What goes in:**

- Items the agent can do alone: ready, small, simple and without coordination. A
    substantial item, such as a new module that needs design and coordination,
    never goes in, even when the agent could write it.
- A breaking change goes in only once the user has asked for it, and is marked
    as breaking.
- An item that would be trivial after the user's approval goes in, with the
    approval named in its line.
- A decision of the user's that one sentence can describe goes in with the
    option the agent recommends and the alternative in the same line. "Check"
    settles it that way.
- A likely invalid finding goes in as its own line, where "check" means it is
    rejected.

**Priority:** items with the nearest deadline first, then smaller items.

**Before writing a line,** read the item, its comments and the decisions on its
closed predecessors (`Closed predecessors` in `ready.py`) with `details.py`. A
recorded decision overrides older comments, so never offer a variant again that
it settled. Check the item's premise in the code. Before listing an item that
removes something, search the plan for items that still need it.

**Format:** about ten numbered items, one line each, never a bare list of Refs.
Each line has the linked Ref, what the change does, whether it is breaking, what
it needs to take effect, such as a deployment, and the milestone. A short "Left
out" list names what waits on whom.

**Answers:** the user answers per number with "check", "defer", a question or a
correction. Implement only the checked items. An unmarked item stays out and is
raised again. "Defer" takes an item out of this batch and never means it is
dropped.

**After the batch:** implement the checked items, update their statuses with
`update.py` and report the results, especially the actions the user must take.
