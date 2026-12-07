from reelgen import config, render


def test_shots_cover_audio_exactly_and_change_every_3_to_4s():
    durations = [3.06, 5.36, 6.28, 6.48, 4.97, 4.17, 2.07]
    shots = render.plan_shots(durations)
    assert render.frames_total(shots) == render.expected_frames(sum(durations))
    for s in shots:
        assert s["frames"] / config.FPS <= 4.05


def test_odd_scenes_zoom_in_even_zoom_out():
    shots = [s for s in render.plan_shots([3.0, 3.0, 3.0]) if s["index"] == 0]
    assert [s["zoom_in"] for s in shots] == [True, False, True]


def test_zoompan_filter_hits_spec_sizes():
    f = render._zoompan_filter(90, True, 0.35)
    assert "scale=2160:3840" in f and "s=1080x1920" in f and "fps=30" in f
    assert "1+0.1000*on/89" in f
    assert "1.1000-0.1000*on/89" in render._zoompan_filter(90, False, 0.35)


def test_ost_style_inserted_before_events(tmp_path):
    p = tmp_path / "c.ass"
    p.write_text("[V4+ Styles]\nStyle: Reel,x\n\n[Events]\nFormat: x\n")
    render.add_on_screen_text(p, [{"on_screen_text": "TIME IS AN ACCORDION"}], [2.0])
    text = p.read_text()
    assert text.index("Style: OST") < text.index("[Events]")
    assert "TIME IS AN ACCORDION" in text.splitlines()[-1]
