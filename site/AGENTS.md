# Static frontend

[index.html](index.html) loads [styles.css](styles.css) and [app.js](app.js).
The browser contract is the public [manifest](../dist/manifest.json), sprites,
and tiles produced by the [packer](../pipeline/pack.py).
[year.html](year.html) loads [year.js](year.js) for the annual collection and
PNG export. Its optional `year` and `style` query parameters identify a
collection. Keep the gallery and export on the same year and style filter.

- Edit the source files here and sync changed runtime assets to `dist/` when
  publishing. The packer copies non-hidden files recursively, so it also
  copies these agent docs. [The deploy workflow](../.github/workflows/deploy-pages.yml)
  uploads `dist/` as-is. Keep these docs public-safe and omit their copies
  when staging a packed bundle.
- Serve the bundle over HTTP because initialization fetches the manifest.
- Month `index` is a calendar offset from `grid.startMonth`. `spritePos` is
  a compact coordinate among compiled months, shared across style sprites.
- The manifest can list a style globally while a particular month lacks it.
  Keep the grid color fallback and the lightbox's per-month style filtering.
- Track groups are enumerated in JavaScript. Coordinate new tracks with the
  pipeline and [style templates](../styles/).
