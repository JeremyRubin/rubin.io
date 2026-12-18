# rubin.io

The site uses Hugo 0.147.1, Make and Python 3.9 or newer. The standard
Hugo binary is sufficient. No theme, Ruby gems or npm packages are needed.

## Preview and build

- Run `hugo server` to preview at <http://localhost:1313/>.
- Run `make build` to generate and check the publication tree in `dist/`.
  The source assets live in `public/`. Never use it as a destination.
- To compare with a published sitemap, run
  `make build PREVIOUS_SITEMAP=/path/to/sitemap.xml`. The check allows
  additions and fails if a published URL goes missing.

## Write a post

Create a Markdown file such as `content/bitcoin/2026-12-18-example.md`.
Hugo reads the date and slug from the filename. The title is required.
An optional abstract appears below the title and in the blog listing.

```markdown
---
title: "Example"
abstract: "A short introduction."
---

Write the article here.
```

- Use `bitcoin`, `blog`, `shenzhen`, `musings` or `talks` for dated posts.
  The blog combines the first three sections. Both Atom feeds include
  all five. For an explicit timestamp, set both `date` and `slug`.
  Also set `slug` for names containing dots, such as `sz-adventure-4.1`.
- Use `content/projects/name.md` with a front matter `date` for a project.
  The optional `pic` and `shorttitle` fields control its card.
- Use `url` to preserve an established path when moving a post. Keep
  published capitalization and trailing slashes. The archive uses
  `weight` for same-day ordering and project cards use `card_order`.
- Link images and downloads directly under `/public/`. The sitemap
  includes the PDFs in `public/pdfs/`. Update `params.pdfLastmod` in
  `hugo.toml` when publishing a new edition of the PDF collection.
- Use Markdown footnotes for new work. Older articles carry explicit
  fragment IDs so existing links to individual notes still resolve.

## Publish

A push to `master` builds the site, checks it against the current
`gh-pages` sitemap and publishes to the same branch used by GitHub Pages.
`CNAME` and the empty `static/.nojekyll` file must be present in the output.
