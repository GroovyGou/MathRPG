# Render a scene spec

From the repository root in the Manim VM:

```sh
python3 -I video/render.py world/fixtures/scenes-render/encounter.json --out video/output
python3 -I video/render.py world/fixtures/scenes-render/card.json --out video/output --quality gallery
python3 -I video/test_render.py
```

The CLI uses the installed `/opt/manim` venv and writes `<id>.mp4` and `<id>.manifest.json` to the output directory. The manifest records the input file's SHA-256, its declared sources, Manim and FFmpeg versions, quality, frame count and duration in seconds. When a scene uses TeX, `tex_live_version` holds the first line of `pdflatex --version`. Output files with the same id are replaced after a successful encode and probe.

The renderer accepts `mathrpg-scene/1`. It draws steps at the closest frame to their timestamps, applies steps at the same frame in input order and holds the final drawing for two seconds. The seed determines the order of nodes within each cone rank. Lean statements and names use Pango. The required “picture, not proof” banner stays in the bottom-right corner from the first frame to the last.

Caption and verdict steps can carry an optional `tex` string. Captions use Manim `Tex` and support `**bold**`, inline code and `$…$` math. The generator escapes the surrounding prose. Verdicts use `MathTex` and show exact integers or fractions with denominators up to 9999, and six significant digits with `\approx` for larger denominators. The `text` field remains available to the web page and to the Pango fallback for steps without `tex`.

The renderer validates every `tex` field before starting Manim. Fields are limited to 400 characters. The allowlist in `world/scenes.py` is shared with the renderer.

```text
\textbf \texttt \text \textbackslash \textasciicircum \textasciitilde
\textless \textgreater \textbar \textbullet \tfrac \frac \sqrt
\approx \ge \le \ne \varepsilon \epsilon \delta \mapsto \to
\times \cdot \forall \exists \in \mid \mathbb \left \right \lvert \rvert
\{ \} \$ \& \# \% \_ \, \quad
```

Other control sequences are refused, including `\input`, `\include`, `\write`, `\openout`, `\immediate`, `\catcode` and `\csname`. Validation also rejects TeX's `^^` character notation, unbalanced groups, control characters and raw `%`, `#`, `&` and `~`. The render subprocess sets `shell_escape=f` and `openout_any=p`.

Run one render at a time. Concurrent renders in the same checkout are refused. Low quality uses Manim's `-ql` preset (854×480 at 15 fps) and is used in tests. Gallery uses `-qm` (1280×720 at 30 fps). The CLI runs Manim under a ten-minute timeout, checks process-tree RSS during the render and terminates the render if sampled RSS exceeds 3 GB. GNU `time -v` reports the elapsed render time and peak RSS on standard error.
