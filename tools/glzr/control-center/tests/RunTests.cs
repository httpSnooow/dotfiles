using System;
using System.Drawing;
using GlazeControlCenter;

internal static class RunTests
{
    private static int _failed;

    private static void Assert(bool cond, string msg)
    {
        if (!cond)
        {
            Console.Error.WriteLine("FAIL: " + msg);
            _failed++;
        }
    }

    public static int Main()
    {
        // 1. Layout 8px Bento geometry invariants
        ControlCenterLayout l = ControlCenterLayout.Compute(400, 544, 1.0f);
        Assert(l.ToggleRects.Length == 6, "6 toggle tiles");
        Assert(l.ToggleRects[0].Height >= 44, "Toggle height meets 44px touch target");
        Assert(l.ToggleRects[0].Right < l.ToggleRects[1].Left, "Row 0 tiles do not overlap");
        Assert(l.ToggleRects[2].Right == 400 - ControlCenterLayout.OuterPad, "Rightmost tile aligns with outer pad");
        Assert(l.SlidersCardRect.Top > l.ToggleRects[5].Bottom, "Sliders below toggles");
        Assert(l.MediaCardRect.Top > l.SlidersCardRect.Bottom, "Media card below sliders");
        Assert(l.FooterRect.Top >= l.MediaCardRect.Bottom, "Footer below media card");

        // 2. Night Light ratio <-> Kelvin roundtrip
        Assert(Math.Abs(ControlCenterModel.NightLightSliderRatio(false, 4200) - 0.0) < 0.001, "Disabled night light is 0 ratio");
        Assert(Math.Abs(ControlCenterModel.NightLightSliderRatio(true, 2700) - 1.0) < 0.001, "2700K is 1.0 warmth ratio");
        Assert(ControlCenterModel.RatioToKelvin(0.0) == 6500, "Ratio 0 -> 6500K");
        Assert(ControlCenterModel.RatioToKelvin(1.0) == 2700, "Ratio 1 -> 2700K");
        int midK = ControlCenterModel.RatioToKelvin(0.5);
        Assert(midK >= 4500 && midK <= 4700, "Mid ratio snaps near 4600K");

        // 3. Keyboard navigation wraps cleanly
        ControlCenterModel m = new ControlCenterModel();
        Assert(m.Focus.Kind == FocusZoneKind.Toggle && m.Focus.Index == 0, "Initial focus Toggle 0");
        m.MoveFocusVertical(1);
        Assert(m.Focus.Kind == FocusZoneKind.Toggle && m.Focus.Index == 3, "Down moves to row 1 col 0");
        m.MoveFocusVertical(1);
        Assert(m.Focus.Kind == FocusZoneKind.Slider && m.Focus.Index == 0, "Down moves to Slider 0");
        m.MoveFocusVertical(1);
        m.MoveFocusVertical(1);
        m.MoveFocusVertical(1);
        Assert(m.Focus.Kind == FocusZoneKind.MediaControl, "Down from last slider moves to MediaControl");
        m.MoveFocusStep(-1);
        Assert(m.KeyboardFocusVisible, "Keyboard focus marked visible");

        Assert(m.SliderStep(SliderId.Volume, 1) == 54, "Volume steps by 4");
        Assert(!m.SliderStep(SliderId.Brightness, 1).HasValue, "Unavailable brightness ignores keyboard");
        m.BrightnessAvailable = true;
        Assert(m.SliderStep(SliderId.Brightness, -1) == 65, "Brightness steps by 5");
        Assert(m.SliderStep(SliderId.NightLight, 1) == 6200, "Disabled night light starts at maximum Kelvin");
        m.NightLightEnabled = true;
        Assert(m.SliderStep(SliderId.NightLight, -1) == 4500, "Left cools enabled night light");
        Rectangle track = new Rectangle(10, 20, 200, 10);
        Assert(m.SliderValueAt(SliderId.Volume, track, 60) == 25, "Mouse position relative to track");
        Assert(m.SliderValueAt(SliderId.Brightness, track, 240) == 100, "Drag beyond right edge clamps");
        Assert(m.SliderValueAt(SliderId.NightLight, track, 0) == 6500, "Drag before left edge cools");
        m.BrightnessAvailable = false;
        Assert(!m.SliderValueAt(SliderId.Brightness, track, 80).HasValue, "Unavailable brightness ignores drag");

        // 4. Time formatting & source app cleanup
        Assert(ControlCenterModel.FormatTimeSpan(142) == "2:22", "FormatTimeSpan 142s -> 2:22");
        Assert(ControlCenterModel.FormatTimeSpan(-5) == "0:00", "Negative time clamped to 0:00");
        Assert(SystemBridge.CleanAppSourceName("SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify") == "SPOTIFY", "Spotify AUMID cleaned");
        Assert(SystemBridge.CleanAppSourceName("zen.exe") == "ZEN", "Zen exe cleaned");

        // 5. Contrast luminance helper
        ControlCenterTheme t = ControlCenterTheme.Default();
        Assert(t.ContrastOn(Color.White) == t.Base, "Light accent chooses dark text");
        Assert(t.ContrastOn(Color.Black) == t.Text, "Dark accent chooses light text");
        Assert(ControlCenterTheme.FormatPresetSlug("catppuccin-mocha") == "Catppuccin Mocha", "Slug formatted");

        if (_failed > 0)
        {
            Console.Error.WriteLine("FAILED: " + _failed);
            return 1;
        }
        Console.WriteLine("GlazeControlCenter tests passed (5 groups).");
        return 0;
    }
}
