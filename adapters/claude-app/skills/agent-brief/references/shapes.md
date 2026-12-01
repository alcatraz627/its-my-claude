# Shapes, models and traps

Name the shape from the goal. A goal with two shapes is two agents. Pick the
smallest model that is adequate, and move up one step only on evidence, such as
a failed check or a thin spec.

| Shape | The agent's job | Model |
|---|---|---|
| build | change files toward a stated end | mid-size, strongest if the spec is thin |
| review | find what is wrong in work it did not do | strongest |
| judge | rule on a claim or options | strongest |
| plan | produce one plan or design call | strongest |
| research | bring back evidence from outside | mid-size |
| digest | compress a large input to what matters | mid-size |

## Traps to name in the brief

Name the two likeliest for the shape, worded for this job.

- **build.** Rebuilds something the user already reviewed (list the surfaces that
  must survive first). Calls it done off a compile or a lint instead of running it.
  Give a build agent the exact paths it may write.
- **review.** Gives findings without a file and line. Widens past the diff.
  Agrees with the author. Review work the agent did not do.
- **judge.** Is handed the conclusion of the case it rules on, so it rubber-stamps.
- **plan.** Writes "X stays unchanged" and never turns it into a check. Each such
  claim becomes a named constraint with the check that would catch its loss.
- **research.** Quotes a count from a document instead of measuring it. Cites one
  source as settled. Ask for two independent sources on anything load-bearing.
- **digest.** Keeps the interesting story and drops the user's criteria. Put the
  criteria in the brief.
