#!/usr/bin/env bash
set -euo pipefail

# Requires a LuaLaTeX installation with Beamer, PGF/TikZ, fontspec,
# unicode-math and the TeX Gyre fonts. No network access is performed.
source_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
build_dir="$(mktemp -d "${TMPDIR:-/tmp}/zombie-presentation.XXXXXX")"
mkdir -p "$build_dir/cache" "$source_dir/../qa"
export TEXMFCACHE="$build_dir/cache"
cd "$source_dir"

for document in slides notes; do
  for pass in 1 2; do
    if ! lualatex -interaction=nonstopmode -halt-on-error \
        -output-directory="$build_dir" "$document.tex" \
        > "$build_dir/$document-compile-$pass.log" 2>&1; then
      cat "$build_dir/$document-compile-$pass.log" >&2
      echo "Build failed; diagnostics retained in $build_dir" >&2
      exit 1
    fi
  done
  if grep -Eq 'Overfull|Missing character' "$build_dir/$document.log"; then
    echo "Layout/font errors in $build_dir/$document.log" >&2
    exit 1
  fi
  cp "$build_dir/$document.log" "$source_dir/../qa/$document-build.log"
done

cp "$build_dir/slides.pdf" "$source_dir/../zombie_framework_ai_development.pdf"
cp "$build_dir/notes.pdf" "$source_dir/../zombie_framework_presenter_notes.pdf"
echo "Built slides and presenter notes in $source_dir/.."
echo "Build files and font cache retained in $build_dir"
