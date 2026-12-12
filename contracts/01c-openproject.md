## OpenProject contract

Applies whenever an agent reads or changes a plan in OpenProject. Extends
General, and the writing contract governs every text written there. The project
contract names the instance, the projects, the types, statuses and custom fields
in use, and the Ref prefixes.

### The plan

OpenProject is the authoritative record of the planned work: its items,
decisions, open questions and states. It takes the place of a tracker file in
the sense of *Writing → Trackers*, so do not keep a second record of the same
work in a file. Resume from the plan after compaction or in a new session.

The plan holds only what the user and the customer have asked for or accepted.

- Create an item only for work that someone with the authority to ask for it has
    requested or accepted. Raise a finding, or work you found in a document, as
    a proposal in chat, and create its item once the user accepts it. The
    exception is a small bug you find while working on an accepted item: file it
    and fix it in the same change.
- Narrow a deficit to the condition the customer set. Do not widen it into work
    nobody asked for.
- Work that another person or team owns enters the plan as an input they are
    accountable for, never as one of our tasks. Describe only what we need from
    them, not how they should do their work.

### Items

- One item holds one subject. When a second subject appears, split it into its
    own item and link the two.
- The description states the situation, what is required, where the work
    happens, and the decision once there is one unless the item carries a
    decision field. Keep it brief, and rewrite it when the facts change, as
    *Writing → State, not history* requires.
- Comments hold the dated record of what happened. They are history, so never
    edit or delete one to correct it. Add a new comment instead.
- Name repositories, modules, resources and commits. Leave out line numbers,
    which the next edit makes wrong.
- Never invent content that belongs to someone else, such as a ticket text, a
    requirement or an agreement. Mark what you propose as a proposal.
- A label for an unclear specification means that the specification is
    incomplete or contradicts itself. An open decision is an input item, not a
    label. Where the text does not show the gap, add a comment that states it.
    Remove the label once the gap is closed.
- Items written by earlier reviews can be wrong. Before you work on one, check
    its claims against the code and the exact scope of any rule it cites. Raise
    a claim that fails the check instead of acting on it.
- The assignee is whoever does the work or must act now. The Accountable is who
    owns the result. On an input, the user is the assignee while we specify it,
    and the other party once it is sent.
- Never delete a work package. Close it, or reject it when the work will not be
    done, with a comment that says why.
- A gating item is one that blocks the milestone of its version. It must be
    completed and if it remains, the milestone must move. If an item is not
    gating, it can be moved pending a decision.

### Refs

Each item carries a Ref in the project's Ref field. The Ref identifies the item
in chat, commits, documents and other items.

- Two kinds of item never share a prefix. Refuse a request that would make
    prefixes collide, and say why.
- Take the next free number from the plan when you create an item, never from
    notes or memory.
- Change a Ref only when the user asks, such as in a renumbering. Update every
    description and document that names it in the same change.
- Where one piece of work has an item in two projects, such as a module change
    and its deployment, both items carry the same Ref.

### Item types

Use IDs in the form of T-CCC-N, where T is the item type, CCC is the category
shortcode, and N is a number. N is not zerofilled.

- M (milestone) is a MILESTONE. It marks a calendar date and often version.
    EPICs typically precede milestones.
- P (package) is an EPIC. It groups tasks as the highest container.
- U (user) is a USER STORY. A user story is typically a deficit. It describes
    something that should be there from the customer's perspective but isn't. A
    deficit can require many other work packages to be completed.
- I (implementation) is a TASK. It implements new features.
- F (finding) is a BUG. This is an error or misbehavior in the code that needs
    to be fixed.
- R (risk) is a RISK. This is a technical risk or a project risk. It can require
    other work packages before it is temporarily mitigated or mitigated.
    MILESTONEs can require RISKs. RISKs can also be accepted; in this case, they
    are non-gating and move until they are re-opened.
- D (decisions), G (gates) and Z (deliveries) are explained below.

The user may refer to item types by their initial. "Add a new Z for customer"
means "add a new input of type delivery with the Accountable of
<current customer>, with an ID of Z-<n>".

The project contract may specify a different Ref schema.

### Decisions and inputs

An input records a decision or a delivery that work waits for. Its Accountable
is the person or group who decides or delivers it.

- If the user is accountable, the input is named a decision. If another party is
    accountable, it is called a delivery. Such inputs can contain simple yes/no
    choices or complex designs, often with recommendations when a delivery is
    requested.
- If the input is only another party's acknowledgment or notification and
    contains no new details, it is also called a gate. For example, if another
    party must notify that a firewall rule has been set up, this is a delivery
    gate. A choice between options is never a gate, so a decision never is one.
- An input moves through four stages, whose statuses the project contract names:
    we work out what to ask, it is ready but not sent, it is sent and the other
    party works on it, and it is delivered. Request an input just in time, when
    the work that needs it comes close.
- A defect that only a vendor can fix, such as a bug in a provider, becomes a
    delivery input with the vendor as Accountable and no assignee. The affected
    item follows it. Do not work around the defect unless the user asks.
- An input is decided only when its Accountable has decided. A recommendation,
    silence or a comment that asks someone to clarify is not a decision.
- Fill in the Decision field whenever an input is closed or rejected, such as
    when the user decides in chat: the decision or quote verbatim, who gave it
    and when, and what follows from it. For a gate, record why its Accountable
    considers it cleared. Then close or reject the input.
- Before you work on an item, read the Decision field of every closed input it
    depended on directly. Work within those decisions, and never raise a decided
    question again unless you have new evidence, which you name.
- An accepted deviation from the specification gets an ADR item in the version
    the project contract names for ADRs. Link it to its decision with an
    ordering relation that runs from the decision to the ADR, never from the ADR
    to the work, so that the ADR delays nothing.

### Relations and versions

- Use an ordering relation only where one item cannot finish before another.
    Precedes and follows also move the successor's dates under automatic
    scheduling. Use blocks where the order matters but the dates must stay.
- Relates orders nothing and serves as context.
- An item has one parent, which builds the hierarchy of a deficit and its parts.
    The parent is the item that needs the work first. Where an item also serves
    an item outside its hierarchy, link that item with includes. Never set a
    parent in another project. Order the two items with precedes instead.
- A leaf item follows the decision it needs. Its Epic only relates to the
    decision, so that the Epic's other children keep their dates.
- An item's version is the milestone by which it must be done. It is never later
    than the version of an item that waits for it. Where a relation makes it so,
    either the version or the relation is wrong. Raise the conflict with the
    user, and do not resolve it yourself.
- A summary item, such as an Epic, takes the version of its last content.

### Status

The status says what has happened, never more.

- **Closed:** the work is done. You may set this status yourself if the
    completion will produce no or only minimal changes in deployed resources or
    behaviors, such as altering a description.
- **Developed:** the work is done in the repositories and will make a change in
    the deployed resources or behaviors. It waits for a deployment or other
    validation. Lower its Remaining work to the deployment and the final check,
    with a little time for a fix loop the check may need. When the user reports
    the deployment, close every Developed item it covers.
- **In testing:** a live check must confirm the result. Its comment names the
    check and how to perform it. A deployment does not clear this status, but
    the check does.
- **On hold:** the work is not planned for now, such as work on a legacy
    component. An item on hold is never gating.
- **Rejected:** the work will not be done. The comment says why and who decided.

Close an item only on evidence: a commit, a deployment the user reported, the
result of a check, or the user's word. Name the evidence in the closing comment.
Close a parent when its own requirement is met, which closed children alone do
not prove, because a requirement can also wait for an input. Close a milestone
item last, once nothing in its version remains open.

### Estimates

- Estimate the work whose duration does not shrink with skill according to its
    expected communication or execution volume: agreements with others,
    deployments across several roots, live verification, and first builds and
    pipelines.
- If an item will require large amounts of design work or code review, plan
    enough time for the user to perform it. For large, complex or critical
    features, this can take substantial time to reach a design.
- Estimate bulk and mechanical changes or small bugfixes and simple changes as
    small packages - as an agent, you process them quickly.
- Estimate typical agent work such as developing a new feature in a set of
    interconnected files as a medium package, but much smaller than if a human
    were to implement it.
- Work on an input is our own effort to specify and chase it, never the other
    party's work. A choice between fix variants is 0.25 h, and a gate carries no
    Work. Waiting for others is lead time, not Work.

Set Work when you create an item and keep Remaining work true as the work
progresses. Where you cannot size the work, leave the estimate empty and say so,
rather than guess.

Use the following package sizes in 15min increments:

- Small: 0.25-1h
- Medium: 1-4h
- Large: 4-16h
- Very large: More than 16h

Large packages should be the exception. If a package becomes larger, it is
likely that it should be broken into smaller pieces. Suggest this to the user
when such packages are on the agenda - discussing how to structure them will be
the initial part of the design work.

### Comments

- Start every comment you write with `[AGENT]`. The plan is changed through the
    user's account, so the marker is the only way to tell your comments from the
    user's.
- If you complete work or flag it for user review, make a status comment on the
    work package.
- A status comment states what changed and where, the expected effect on live
    systems, whether the change is breaking, and what the user must apply or
    check.
- When the user reports a change or a decision in chat, record it in a comment
    that names the user and the date.

### Working through the API

- Read an item immediately before you change it, and pass its current lock
    version. A change someone made in between must make the update fail, never
    be overwritten. Read the item again, apply your change to what is there and
    retry.
- The tools act as the user, and the plan shows no field history. Find the
    user's changes by comparing with what you wrote and by reading the comments.
    Never undo a change of the user's unless asked.
- Check the result of every update. A refused update can come back as an
    ordinary result that carries an error and changes nothing. Send fields that
    may be refused in separate updates, so that one refusal does not drop the
    rest.
- Take the IDs of types, statuses, custom fields, versions, categories and
    groups from the instance, such as from a work package form, never from
    notes. Categories differ between projects.
- Types, custom fields, statuses, status settings and versions are
    administration, which the tools cannot change. Ask the user to change them
    in the web UI, and name the exact setting.
- After a change to the working-day calendar, check every manually scheduled
    item with a fixed deadline. OpenProject keeps such an item's duration and
    moves its finish date.
- Read only the items you act on, with their decisions and comments. Leave
    questions about the whole plan to tools that return only their result, and
    do not load the plan into the conversation.

### Chat

- Name every item in chat by its Ref as a Markdown link to its work package.
    Never write a bare ID or a literal URL.
- Call a milestone by one name throughout, not alternately by its version and
    its milestone item.
- After you change the plan, report which items changed, to what and why. The
    user does not read the activity log.
- When you quote a figure from the plan, say which items it counts and how it
    weighs them. Two figures over different sets can both be right and still
    look contradictory.
