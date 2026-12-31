# Style templates

Each YAML file supplies a style to the [generator](../pipeline/generate.py)
and display and crop settings to the [packer](../pipeline/pack.py).
The browser sees the packed manifest metadata.

- Style IDs key cache entries, sprite and tile paths, and browser selections.
  Keep IDs unique and stable. `active: false` hides a style from normal
  generation and packing, and a subsequent pack deletes its public assets.
- The loader uses `DEFAULT_STYLE_ORDER` in the generator and appends other
  active IDs alphabetically. The [browser](../site/app.js) groups by track.
- The style hash covers raw YAML bytes. A comment or formatting edit can
  invalidate cached candidates for that style.
- `crop_margin` is applied in the packer before export. Keep the configured
  default style in [config.yaml](../config.yaml) active when editing styles.
