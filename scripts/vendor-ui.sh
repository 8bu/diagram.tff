#!/usr/bin/env bash
# Write web/vendor/basecoat/: Basecoat UI (shadcn design without React), cut down to what
# playground.html uses. A new component or class on the page goes in the lists below.
# Needs Node and npm; serving the page needs neither.
set -euo pipefail

cd "$(dirname "$0")/.."
out=$PWD/web/vendor/basecoat
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

npm install --silent --no-audit --no-fund --prefix "$work" \
    basecoat-css@1.5.2 tailwindcss@4.3.5 @tailwindcss/cli@4.3.5 purgecss@9.1.0 \
    lucide-static@1.97.0
dist=$work/node_modules/basecoat-css/dist

{
    echo '@import "tailwindcss" source(none);'
    echo '@import "basecoat-css/base/base.css";'
    for name in button button-group input dialog card tabs tooltip badge; do
        echo "@import \"basecoat-css/components/$name.css\";"
    done
    echo '@import "basecoat-css/styles/nova.css";'
} > "$work/input.css"

mkdir -p "$out"
"$work/node_modules/.bin/tailwindcss" -i "$work/input.css" -o "$work/full.css" --minify
# The elements, classes, attributes and attribute values on the page or set by the
# component scripts. Rules that need any other are dropped.
cat > "$work/purge.config.cjs" <<'CONFIG'
module.exports = { content: [{ extension: "html", raw: `
    btn badge button-group dialog card tabs input
    html body section main div nav header p h1 h2 span small strong button input output textarea pre canvas svg path hr
    dialog open role type text tablist tab tabpanel dir rtl hidden disabled
    aria-selected aria-disabled aria-expanded aria-haspopup aria-orientation aria-current true false vertical
    data-side data-align bottom right start end center data-tooltip data-tabs-initialized
    data-variant outline ghost link data-size sm icon data-orientation
` }] };
CONFIG
rm -f "$out"/*
"$work/node_modules/.bin/purgecss" --config "$work/purge.config.cjs" --css "$work/full.css" --output "$out/basecoat.css"
cp "$dist/js/basecoat.min.js" "$dist/js/tabs.min.js" "$out/"
{
    echo "Basecoat UI 1.5.2 (basecoat.css, *.min.js), https://basecoatui.com"
    echo
    cat "$work/node_modules/basecoat-css/LICENSE.md"
    echo
    echo "Tailwind CSS 4.3.5 (base styles in basecoat.css), https://tailwindcss.com"
    echo
    cat "$work/node_modules/tailwindcss/LICENSE"
    echo
    echo "Lucide 1.97.0 (check and chevron-down icons in basecoat.css), https://lucide.dev"
    echo
    cat "$work/node_modules/lucide-static/LICENSE"
} > "$out/LICENSE.md"
wc -c "$out"/*
