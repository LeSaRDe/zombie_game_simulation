# Zombie Game Simulation Framework

This edition follows the eight-stage framework-and-models SIDE TASK in the project plan. It contains 32 slides with a rehearsal allocation of 29 minutes 30 seconds. The presenter notes give timings, interpretation and sources for each slide. Repository paths in the notes are relative to the zombie_game_simulation project root.

The Beamer theme follows a fictional station from the street outside to the concourse and security control room. The photographs are conceptual artwork. Four full-width section titles open the main topics. Three brief questions connect adjacent sections. Section headers use panoramic crops, and dark reading areas keep text and charts legible. The original MU logo retains its blue and gold. Slides and presenter notes use upright Lato, including chart values and mathematical comparisons. Matched portraits on slide 12 show one individual before and after conversion. A blue circle marked H and a gold diamond marked Z identify species at diagram scale. The timelines, training diagrams and charts are editable TikZ. Slides 31 and 32 pair each discussion prompt with the reasoning behind the project decision.

Edit `slides.tex` for the deck and `notes.tex` for the speaking notes. With TeX Live, Beamer, PGF/TikZ, fontspec and the Lato typeface installed, run the following commands from this folder.

```sh
lualatex -halt-on-error slides.tex
lualatex -halt-on-error slides.tex
lualatex -halt-on-error notes.tex
lualatex -halt-on-error notes.tex
```

The logo in `assets/mu-logo.png` comes from `presentation/images/med-vert-logo-Blue-with-Gold-Icon.png`. The installation screen comes from `artifacts/task3/gpu-study-v1/candidate-04/final-checks-02/gui/installed-models.png`. Its crop is set in `slides.tex`. Slide 25 plots the sealed test results in `artifacts/task3/gpu-study-v1/candidate-04/summary.json`.

## Portrait artwork

The built-in `image_gen` tool created `assets/conversion-plate.png`, a 1536 × 1024 transparent conceptual illustration. Slide 12 crops each portrait independently and places the conversion arrow between them. The final generation prompt follows.

> A premium natural-history field guide illustration plate, wide landscape 3:2, on a genuinely TRANSPARENT background. Two complete, separate waist-up character studies of the SAME adult man, side by side, identical scale. Left half: the living human, short dark hair, upright and observant, wearing a tailored weathered navy-blue field jacket over a warm ochre shirt. Right half: his unmistakable fictional reanimated zombie state, same man and distinctive jacket seams, faded moss-green jacket, sunken features, ash-sage pallor, cloudy eyes, jaw slack and shoulders slumped. Natural anatomy, restrained uncanniness, no gore. Both in three-quarter profile facing right. Mature art direction: hand-engraved copperplate linework, fine crosshatching and flat washes of muted pigment, a museum-quality contemporary scientific illustration. Distinct silhouette for each study, calm and sophisticated. Leave a wide transparent gap at the central vertical seam, two clean isolated figures centered at 25% and 75% of canvas width. Frame from head to waist, all heads and shoulders fully inside frame, level lower edge. No panels, background, scenery, floor, floating graphical elements, letters, numbers, text, or watermark. The plate is the reading-size centerpiece of a university presentation.

## Environment artwork

The built-in `image_gen` tool generated three original stills. Each one used the common direction below followed by its scene description. The source package contains the JPEGs used in the deck.

> Use case: stylized-concept. Create an original high-end cinematic environmental still for a university talk about a fictional zombie survival game. Wide 16:9 landscape, immersive late-1990s survival-horror atmosphere, photoreal game environment, restrained film grain, worn surfaces, petrol-blue shadows, small amber and emergency-red practical lights. Architecture and light tell the story. Layered depth, rich midtones, no words, lettering, logos, watermarks, game interface, gore, weapons, or recognizable franchise designs. The left 40% should be relatively calm, very dark and uncluttered for a title overlay. Important subjects and crisp, beautiful light in the right half, with highlights concentrated around the middle and upper right.

- `assets/streets.jpg` — Rainy deserted city street outside a small municipal transit station at midnight. Camera low beneath an awning. Across the street, two clearly readable distant humanlike zombie silhouettes in staggered, slack postures under the amber backlight from the station doorway. An abandoned car and a red warning beacon create reflections in puddles. Make their silhouettes discernible even at slide-viewing scale. Highly cinematic, original, tense, elegant composition.
- `assets/station.jpg` — Interior of the same abandoned municipal transit station. From a shadowed concourse, see a bank of turnstiles and two possible paths separated by a steel barrier. At far right an amber-lit open gate leads into blue mist, with chipped tile and rain tracks. A crimson emergency light catches the edge of a column. Empty environment; the geometry of the paths should be immediately readable as a location.
- `assets/control.jpg` — The same station's abandoned security control room. Three-quarter view from the dark entrance at left, with a cluster of old CRT monitoring screens and analog equipment at right. A monitor shows a barely recognizable unlabelled view of an empty hallway. Reflected amber lamp and a glowing red pilot light, chalky dust and desaturated aqua screen light. Still, atmospheric and credible. No text or legible numbers on screens.
