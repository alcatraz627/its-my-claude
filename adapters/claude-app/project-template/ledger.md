# Ledger: corrections, good calls and standing directives

This file is append only. Claude cannot edit it, so at the end of a round it
hands back entries and you paste them at the bottom. Never edit an old entry.
A repeat is a new entry with the same slug, and the count of entries with a slug
is how repeats are measured.

Three kinds of entry, each starting with a `##` line.

## Format: a correction

```
## correction | <slug> | S1|S2|S3 | YYYY-MM-DD
Words: "<what you said, verbatim>"
What Claude did: <one or two sentences>
Verdict: <very wrong | understandably wrong | ambiguous> (<the deciding fact>)
Precheck: Before <action>, <check>.
Recurrence: <n>
```

The slug names the class of mistake in kebab-case, never your one example.
Severity: S3 is lost work, a false claim, a broken rule you had stated, or a
same-chat repeat. S2 is a correction you had to make with no lasting cost.
S1 is cosmetic or caught early.

## Format: a good call

```
## good-call | <slug> | YYYY-MM-DD
Words: "<your praise, verbatim>"
What Claude did: <one or two sentences>
Why it was non-obvious: <what the default would have done>
When <trigger>: <the one-line instruction to repeat it>
```

A good call is written only when you praised it explicitly, it was not obvious,
and Claude would not repeat it unprompted.

## Format: a standing directive

```
## directive | YYYY-MM-DD | scope: all | <keywords>
When <trigger>: <directive>
```

## Graduation

At the third entry with the same slug, Claude drafts one profile line for you to
paste into your profile or Project instructions. When you paste it, add an entry
`## graduated | <slug> | YYYY-MM-DD` so the count stops.

---

## Entries

<!-- Newest at the bottom. Delete this comment after the first entry. -->
