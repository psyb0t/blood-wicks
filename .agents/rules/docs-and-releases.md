# Docs and releases

- **DOC1** `docs/` is flat. Every page has `title` and `description` front matter and is listed in `website/sidebars.mjs` and `scripts/build-docs.py`.
- **DOC2** Pages link to each other as `./name.md`, which the build rewrites for the Markdown copies.
- **DOC3** A behaviour, setting, route or indicator change updates the matching page and the skill in the same change.
- **DOC4** After a docs change run `make docs-build`; it fails on a broken link or anchor.
- **DOC5** CHANGELOG entries use the `## vX.Y.Z (YYYY-MM-DD)` heading. Before 1.0 a minor release may break the request or response shape, and says so.
- **DOC6** A release is a `vX.Y.Z` tag, equal to the version in `wicks/package.blood`, on a commit whose `main` pipeline run passed.
