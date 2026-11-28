# mathrpg-scene/1 argument scenes

The existing timed scene format uses `{at, op, …}` steps. The Manim renderer also accepts an argument variant with `kind: "argument"`. It keeps the existing `spec`, `id`, `layer`, `title`, `seed`, `banner` and `sources` fields. The title is printable text up to 160 characters. An argument authored in the workbench may use `sources: []`.

An argument has 1–20 ordered steps. Each step supplies `tex` (the complete displayed expression in math mode), `caption` (plain printable text, up to 240 characters) and a `transform` object.

| Transform | Behavior |
| --- | --- |
| `{"kind":"write"}` | Writes the given expression. The first step uses this transform. |
| `{"kind":"replace","from":"1","to":"2"}` | Replaces a fragment of the preceding expression. The resulting expression must match the step's `tex`. |
| `{"kind":"highlight","term":"2"}` | Highlights a fragment of the preceding expression and keeps the same `tex`. |
| `{"kind":"pause"}` | Holds the preceding expression and displays the new caption. |

For replace and highlight, the terms occur once in their respective expressions. Each isolated term must be a complete TeX fragment, with balanced groups and whole control sequences on both sides. Use the MR-0039 safe TeX field from `world/scenes.py` for expressions and terms. Each field is limited to 400 characters, and the entire spec is validated before Manim starts. The player supplies scene data only. The renderer uses preset timing for transitions and holds, and keeps the picture banner visible throughout.

```json
{
  "spec": "mathrpg-scene/1",
  "kind": "argument",
  "id": "adding-one",
  "layer": "V0",
  "title": "Adding one",
  "seed": "0000000000000000",
  "banner": "picture, not proof",
  "sources": [],
  "steps": [
    {"tex": "x+1", "caption": "Start here.", "transform": {"kind": "write"}},
    {"tex": "x+2", "caption": "Change the constant.", "transform": {"kind": "replace", "from": "1", "to": "2"}},
    {"tex": "x+2", "caption": "Read the result.", "transform": {"kind": "highlight", "term": "2"}}
  ]
}
```
