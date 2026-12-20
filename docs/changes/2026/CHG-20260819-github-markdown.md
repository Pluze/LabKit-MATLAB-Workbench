# Preserve paragraph boundaries in GitHub contributions

```labkit-change
id: CHG-20260819-github-markdown
date: 2026-08-19
type: chore
compatibility: compatible
component: repository
```

## Why

Hard wrapping prose to a local column width can create unwanted line breaks in GitHub descriptions. Blindly joining all lines can also damage code examples and lists.

## What changed

The repository introduced a Markdown normalizer for GitHub text. It joins wrapped prose while retaining structural boundaries such as code fences and list items. Templates can be checked without rewriting them.

## Impact

Maintainers can prepare issue, pull request and release text that wraps to the reader’s window.

## Compatibility and limits

Formatting does not establish that the selected template, release scope or technical claims are correct.
