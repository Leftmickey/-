from app.settings import MAX_FONT, MIN_FONT, clamp_font_size


def test_clamp_font_size():
    assert clamp_font_size(11) == 11
    assert clamp_font_size(3) == MIN_FONT
    assert clamp_font_size(99) == MAX_FONT
    assert clamp_font_size("12") == 12
    assert clamp_font_size("nope") == 11
