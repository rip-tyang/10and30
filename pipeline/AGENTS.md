# Pipeline

The command-line entry points are [compile.py](compile.py) for end-to-end
compilation, [extract.py](extract.py) for checking note selection,
[generate.py](generate.py) for curation, [pack.py](pack.py) for local packing
and audit, and [auto_update.py](auto_update.py) for scheduled publishing.
The public interface to the browser is the [manifest](../dist/manifest.json)
and its generated assets.

- The extractor requires the notes source outside the worktree. The extraction
  dry run reports counts and hashes. Keep selected note text out of logs.
- Brief reuse checks the source hash and brief schema version. Candidate reuse
  also checks the brief hash, style-file hash, model, and candidate files.
  Keep cached briefs readable across schema changes or bump the brief schema
  version so the distiller generates a current brief.
- Candidate picks are one-based in the CLI and zero-based in the cache. Fresh
  entries select the first candidate. Packing reads the cache across months
  and styles, so compilation filters do not scope the pack.
- The compile CLI's `--mock` flag applies to image generation. Distillation
  still calls Gemini on a brief cache miss.
- Packing with an incomplete cache can replace the public manifest and sprites
  with partial output. The packer can also remove deactivated styles' assets.
  Use an isolated fixture for offline packing.
- The updater's regular entry point can commit and push. Its Git commit includes
  the staged index, so keep unrelated files unstaged during owner publishing.
