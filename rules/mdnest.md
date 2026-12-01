# mdnest: personal specifics (canonical)

The mdnest CLI ships its own agent guide. Before writing, run `mdnest docs agents` and follow
it: paths, `mdnest://` links, verbs, verifying after a write, and Mermaid inside mdnest are all
covered there. Write content through stdin with `-` (for example
`mdnest create <path> - < note.md`), never as an inline argument with hand-escaped backticks.

This file only holds what is personal to Ahsan's setup. If a rule changes, change it here.

## Where the brain lives
- The private brain is the `mahsan_brain` namespace on the `@srv-ahsan-mini` server, for example
  `@srv-ahsan-mini/mahsan_brain/CLAUDE.md`. Read that entry point first.

## Mermaid palette for mdnest notes
Group nodes by role with `classDef` and assign nodes to roles, instead of coloring each node by
hand. The living palette is `@srv-ahsan-mini/mahsan_brain/MyProjects/mdNest/mermaid-style.md`;
the copy below mirrors it, so keep the two in sync.

```
classDef frontend fill:#1971c2,stroke:#74c0fc,stroke-width:2px;
classDef backend  fill:#2f9e44,stroke:#8ce99a,stroke-width:2px;
classDef external fill:#e8590c,stroke:#ffc078,stroke-width:2px;
classDef data     fill:#6741d9,stroke:#b197fc,stroke-width:2px;
classDef infra    fill:#0c8599,stroke:#66d9e8,stroke-width:2px;
```

Roles: frontend (blue) is UI and clients, backend (green) is services and logic, external
(orange) is third-party, data (purple) is stores and queues, infra (teal) is schedulers,
proxies, brokers and links. Assign with `class A,B backend;` or `A:::backend`.

The Mermaid syntax traps that blank a whole diagram (a `;` in sequence-diagram text, unquoted
flowchart labels with special characters) are in `rules/mermaid.md`. Lint a file before writing
it: `a_s_mermaid_lint <file.md>`.

## Log unexpected mdnest problems
Whenever mdnest behaves unexpectedly (an error, data loss, or surprising results), record one
markdown file per bug in `@srv-ahsan-mini/mahsan_brain/MyProjects/mdNest/Bugs` (summary, repro
steps, expected vs actual, impact, workaround). A corrupted write caused by our own shell
escaping is not an mdnest bug: fix the procedure instead of filing it.
