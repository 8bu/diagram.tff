"""The font every browser loads has a version 0 colour table, and the one for
Firefox has, for every colour glyph, a paint graph and the same plain layers.

iOS fills each glyph of a version 1 table solid; without the graphs Firefox
takes gigabytes to draw a glyph. Run `uv run -m fontc.build` first.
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
    for file in (path, path.with_suffix(".woff2")):
        table = TTFont(file)["COLR"]
        assert table.version == 0, file.name
    plain = {name: [(layer.name, layer.colorID) for layer in layers] for name, layers in table.ColorLayers.items()}
    firefox = TTFont(path.with_name(f"{path.stem}-colr1.woff2"))["COLR"].table
    graphs = {base.BaseGlyph: graph_layers(firefox, base.Paint)
              for base in firefox.BaseGlyphList.BaseGlyphPaintRecord}
    assert plain and graphs == plain_layers(firefox) == plain
