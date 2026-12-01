# The hunt list

Check these first, in order. They are the slips that recur most. In adversarial
mode, start from items 1, 3 and 10 to 12, because those are where "done"
claims are most often false.

1. **Ungrounded structural claims.** "X is the source of truth", "Y only reads
   Z", "this is the hot path", with no line behind it. Demand the citation.
   Trigger phrases: "is the authority", "source of truth", "final check",
   "hot path", "is just a ...", "X writes / owns / refreshes Z".
2. **Absence from a narrow search.** A new helper justified by "there is no
   existing X". Check whether the search covered the whole tree. The duplicate
   usually lives in a sibling folder.
3. **Done with no run.** Called passing or fixed, where the evidence is a
   compile, a lint, an import or a test collection.
4. **Callers broken by a change.** For each changed signature, return type,
   prop or behavior, find every caller and check it still fits.
5. **Context ignored.** Read the whole enclosing function of each hunk. Did the
   change assume a shape the surrounding code contradicts?
6. **Sibling conventions broken.** Does the new code match the shape of its
   siblings of the same kind, or invent a new one?
7. **Wrong size, either way.** Over-built: a helper with one caller, a
   dependency for a few lines, a reinvented standard-library function.
   Under-built: a hand-rolled version of something the codebase already has,
   or a guard or edge case dropped to save lines. If the user asked for that
   exact shape, it is not a finding.
8. **Known smells.** Branching on error message text, raw environment reads
   past a config module, a method chained on a helper whose return type was
   never checked, missing guards on destructive actions.
9. **Comments that waste the reader's time.** A comment that restates the code,
   or one that runs long without a non-obvious constraint. Quote it and give
   the one-line rewrite. Only comments inside the diff count.
10. **One state verified, the other assumed.** One theme of two, the happy
    path only, a cached run counted twice. For UI work, both themes, empty
    and error states, and each breakpoint.
11. **Truncated reads assumed complete.** A paginated list, a log tail, a
    capped query or a `head` that the work treats as the whole set.
12. **Renames and changed rules with unswept readers.** Grep every reader of
    the old name or the old rule. A rename is not done until none is left.

If the user's own instructions or a project instruction file state a standing
directive, check the work against it. A violated directive is a high-confidence
finding. Quote the directive verbatim next to the line that breaks it.
