"""Every colour glyph has both a paint graph and the same plain layers.

Without the graph Firefox takes gigabytes to draw the glyph; without the layers
WebKit draws it without colour. Run `uv run -m fontc.build` first.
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


@pytest.mark.parametrize("path", (FONT, FONT_LR, *FLOW_FONTS.values(), SEQ_FONT), ids=lambda path: path.stem)
def test_colour_glyphs_have_graphs_and_layers(path):
    table = TTFont(path)["COLR"].table
    records = table.LayerRecordArray.LayerRecord
    plain = {base.BaseGlyph: [(r.LayerGlyph, r.PaletteIndex)
                              for r in records[base.FirstLayerIndex:base.FirstLayerIndex + base.NumLayers]]
             for base in table.BaseGlyphRecordArray.BaseGlyphRecord}
    graphs = {base.BaseGlyph: graph_layers(table, base.Paint)
              for base in table.BaseGlyphList.BaseGlyphPaintRecord}
    assert plain and graphs == plain
