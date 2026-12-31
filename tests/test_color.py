"""The font every browser loads has, for every colour glyph, a paint graph and
the same plain layers, and the copy for WebKit has a version 0 colour table.

Without the graphs Firefox takes gigabytes to draw a glyph; with them iOS fills
it solid. Run `uv run -m fontc.build` first.
"""
import pytest
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables.otTables import PaintFormat

from fontc.build import FONT, FONT_LR
from fontc.flow_build import FONTS as FLOW_FONTS
from fontc.seq_build import FONT as SEQ_FONT


def graph_layers(table, paint):
    """[(layer glyph, palette index)] that a paint graph draws."""
    if paint.Format == PaintFormat.PaintColrLayers:
        parts = table.LayerList.Paint[paint.FirstLayerIndex:paint.FirstLayerIndex + paint.NumLayers]
        return [layer for part in parts for layer in graph_layers(table, part)]
    assert (paint.Format, paint.Paint.Format) == (PaintFormat.PaintGlyph, PaintFormat.PaintSolid)
    return [(paint.Glyph, paint.Paint.PaletteIndex)]


def plain_layers(table):
    """{colour glyph: [(layer glyph, palette index)]} of the version 0 records."""
    records = table.LayerRecordArray.LayerRecord
    return {base.BaseGlyph: [(r.LayerGlyph, r.PaletteIndex)
                             for r in records[base.FirstLayerIndex:base.FirstLayerIndex + base.NumLayers]]
            for base in table.BaseGlyphRecordArray.BaseGlyphRecord}


@pytest.mark.parametrize("path", (FONT, FONT_LR, *FLOW_FONTS.values(), SEQ_FONT), ids=lambda path: path.stem)
def test_colour_tables(path):
    webkit = TTFont(path.with_name(f"{path.stem}-webkit.woff2"))["COLR"]
    assert webkit.version == 0
    layers = {name: [(layer.name, layer.colorID) for layer in parts] for name, parts in webkit.ColorLayers.items()}
    for file in (path, path.with_suffix(".woff2")):
        table = TTFont(file)["COLR"].table
        graphs = {base.BaseGlyph: graph_layers(table, base.Paint)
                  for base in table.BaseGlyphList.BaseGlyphPaintRecord}
        assert layers and graphs == plain_layers(table) == layers, file.name
