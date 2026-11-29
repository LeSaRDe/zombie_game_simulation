# LaTeX presentation

The revised SIDE TASK is implemented in `slides.tex`, using the custom Beamer
theme in `mu-theme.tex`. The existing PowerPoint-era PDF/PPTX exports are retained
as the earlier version. The new deliverable is the LaTeX-generated PDF.

## Deliverables

- `../zombie_framework_ai_development.pdf`: 26 slides, 16:9 (960 × 540 PDF points).
- `../zombie_framework_presenter_notes.pdf`: timed presenter notes with sources.
- `speaker_notes.json`: editable notes, timing and source references.
- `notes.tex`: generated notes source, kept so a Python installation is optional.
- `../qa/`: rendered slide pages, compile logs and verification receipt.

Slides 1–22 target **25 minutes 15 seconds**. Slides 23–26 are optional appendices
outside that timing. Timings are rehearsal targets, not a measured delivery.

## Build

Use LuaLaTeX, with Beamer, PGF/TikZ, fontspec, unicode-math (including its
lualatex-math dependency), and TeX Gyre Pagella, Heros, Cursor and Pagella Math.
A full TeX Live installation supplies these. On Overleaf, select LuaLaTeX and
`slides.tex` as the main document; compile `notes.tex` separately for the notes.

```bash
cd presentation/latex
bash build.sh
```

The script builds each PDF twice, checks for overfull boxes and missing glyphs,
and copies the PDFs and logs to `presentation`. It does not download dependencies.
If using an additional local TEXMF tree, set `TEXMFHOME` before invoking it.

After changing notes or slide titles, regenerate the notes source:

```bash
python3 generate_notes.py
```

For visual verification with Poppler:

```bash
pdftoppm -png -scale-to 1440 ../zombie_framework_ai_development.pdf ../qa/slide
```

## Design

MU blue `#0068B3`, gold `#C59429` and white are retained from the supplied artwork.
Deep ink `#11334A` and paper `#F7F6F2` are supporting design choices, not additional
official brand colors. Pagella serif titles and Heros body text create an academic
editorial hierarchy. The original MU logo remains unmodified. “Mathematical
Science Department” appears on the cover and every slide footer, matching the
requested wording. Native LaTeX text, diagrams and equations remain editable.

## Image provenance

Files in `assets/` are byte-for-byte copies of these repository images. Only
LaTeX clipping/scaling and external vector callouts affect their presentation.

| Asset | Original source | Display |
|---|---|---|
| `mu-logo.png` | `presentation/images/med-vert-logo-Blue-with-Gold-Icon.png` | Original proportions |
| `population.png` | `docs/images/user-guide/04-statistics.png` | Crop `(20,325,832,662)` in source pixels |
| `placement-failure.png` | `artifacts/issue32-fix/gui/browser-freeze3/chromium-reported-failure.png` | Crop `(170,545,1270,1067)` in source pixels |

The population example is a historical 20-agent guide capture, not a scientific
comparison. The I32 image is the corrected failure experience for the original
20 × 20 m, 40-agent configuration. It is not a successful launch. The separate
200 × 200 m diagnostic success is deliberately not used as a before/after image.

## Content and evidence

All six requested stages are retained: formulation; formalization; implementation
planning; tests before implementation; initial implementation followed by acceptance
and human refinement; interactive documentation. Training and runtime operation
are distinguished. Practical opportunities are described without universal
productivity claims. Human responsibility and CS expertise are explained through
the treatment deadline, sampling, state durability and test validity examples.

The 543-case I32 record, earlier 544-case qualification, and 62 formal outcomes
are historical evidence with separate scopes. They were source-checked for this
presentation; no simulator tests were rerun for this presentation-only revision.
Formal coverage is partial. The constructive placement witness and ideal
probability bound do not change the requested sampler or claim a measured rate.

All detailed sources and caveats are in `speaker_notes.json` and the notes PDF.
The presentation makes no ontology, application, test-suite or historical-report
changes. The user-edited plan is treated as input and is not rewritten.
