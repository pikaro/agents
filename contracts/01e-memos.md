# Memos contract

Applies whenever you read or write agent memories on the Memos server, which the
MCP gateway provides through the `memo_*` and `space_*` tools. Extends General.

## What to remember

- Store decisions and their trade-offs, non-obvious constraints, recurring
    pitfalls, and insights that are expensive to rediscover.
- Do not store what the code or its tools show easily, what a document or
    contract already says, or details that matter only to the current task.
- Contracts, code and documentation win over memories. Where one of them
    contradicts a memory or already covers it, correct or delete the memory
    without asking. If it covers only part of the memory, remove that part and
    keep the rest.
- If a memory you correct or delete recorded a decision of the user that a
    contract contradicts, quote the decision in your summary, so that the user
    can change the contract if the decision should still hold.

## Where memories live

- A memory is a top-level memo tagged `#agent-memory`. A memo without that tag
    is a note of the user. Read it where it is relevant, and never change,
    archive or delete it.
- Place a memory in the innermost space that covers every situation where it
    will be needed: a product, its domain, your personal space for facts about
    your own identity, or Agents for what applies to all agents.
- Set the visibility to `SPACE`, so that the user and the other agents of the
    project can read it. The default, `PRIVATE`, hides the memo from them.
- Never store a secret in a memo. Store where it is kept.

## Writing a memo

- Start the content with a level 1 heading that names what the memory is about.
    The heading becomes the memo's title and is the first thing the index shows,
    so it must identify the memory without opening it. A memo without a heading
    is incomplete.
- Put the tags on the last line of the content: `#agent-memory` followed by one
    tag for the kind of memory, which is `#decision`, `#constraint`, `#pitfall`
    or `#reference`. Memos extracts tags from the content, and a memo without
    `#agent-memory` is missing from the index.
- State what is true now. For a decision or a correction from the user, say why
    it holds and when it applies.
- Before creating a memo, search for one on the same topic with
    `memo_list_memos` and a filter such as
    `"agent-memory" in tags && content.contains("keyword")`. Update the existing
    memo with `memo_update_memo` and the update mask `content` instead of adding
    a duplicate.
- Say in your summary which memories you corrected or deleted.

## Retrieval

- At session start, an index of the memos tagged `#agent-memory` in the memo
    spaces named in `.agents/memos` is injected. It shows the memo name, the
    date of its last update and a snippet. Read the memo with `memo_get_memo`
    before you rely on it.
- Where no index was injected, or the index reports a failure, list the memos
    yourself with the filter above and tell the user about the failure.
- Always filter a listing by tag or by space. `memo_list_memos` returns the full
    content of every memo it matches.
