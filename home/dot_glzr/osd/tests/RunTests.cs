using System;
using System.IO;
using GlazeOsd;

internal static class RunTests
{
    private static int _failed;

    private static void AssertEq<T>(T expected, T actual, string label)
    {
        if (!Equals(expected, actual))
        {
            Console.Error.WriteLine("FAIL [{0}]: expected={1}, actual={2}", label, expected, actual);
            _failed++;
        }
    }

    public static int Main()
    {
        OsdTheme def = OsdTheme.Default();
        AssertEq("#fe8019", def.RoseHex, "default rose");
        AssertEq(false, def.IsSolid, "default glass");

        string sample = "{\"base\":\"#ffffff\",\"surface\":\"#f5f5f5\",\"overlay\":\"#e5e5e5\",\"muted\":\"#737373\",\"subtle\":\"#525252\",\"text\":\"#171717\",\"rose\":\"#262626\",\"love\":\"#dc2626\",\"gold\":\"#d97706\",\"surfaceStyle\":\"solid\"}";
        OsdTheme light = OsdTheme.LoadFromJson(sample);
        AssertEq("#ffffff", light.BaseHex, "light base");
        AssertEq("#262626", light.RoseHex, "light rose");
        AssertEq(true, light.IsSolid, "light solid");

        string tmpCorners = Path.GetTempFileName();
        try
        {
            File.WriteAllText(tmpCorners, "{\"style\": \"square\"}");
            AssertEq(true, OsdTheme.LoadIsSquareCorners(tmpCorners), "square corners");
            File.WriteAllText(tmpCorners, "{\"style\": \"rounded\"}");
            AssertEq(false, OsdTheme.LoadIsSquareCorners(tmpCorners), "rounded corners");
        }
        finally
        {
            File.Delete(tmpCorners);
        }

        AssertEq(0f, OsdTheme.ClampVolume(-0.2f), "clamp low");
        AssertEq(1f, OsdTheme.ClampVolume(1.5f), "clamp high");
        AssertEq(0, OsdTheme.ClampPercent(-10), "clamp pct low");
        AssertEq(100, OsdTheme.ClampPercent(120), "clamp pct high");
        AssertEq(0.52f, OsdTheme.StepVolume(0.50f, 0.02f), "step up");
        AssertEq(0.00f, OsdTheme.StepVolume(0.01f, -0.02f), "step down floor");

        string sampleRich = "{\"pine\":\"#a6e3a1\",\"iris\":\"#cba6f7\"}";
        OsdTheme rich = OsdTheme.LoadFromJson(sampleRich);
        AssertEq("#a6e3a1", rich.PineHex, "pine parsed");
        AssertEq("#cba6f7", rich.IrisHex, "iris parsed");

        string modeLabel;
        string resizeEvt = "{\"messageType\":\"event_subscription\",\"data\":{\"eventType\":\"binding_modes_changed\",\"newBindingModes\":[{\"name\":\"resize\",\"displayName\":\"RESIZE\"}]}}";
        AssertEq(true, GlazeModeWatcher.TryParseBindingModesEvent(resizeEvt, out modeLabel), "parse resize mode");
        AssertEq("RESIZE", modeLabel, "resize label");

        string emptyEvt = "{\"messageType\":\"event_subscription\",\"data\":{\"eventType\":\"binding_modes_changed\",\"newBindingModes\":[]}}";
        AssertEq(true, GlazeModeWatcher.TryParseBindingModesEvent(emptyEvt, out modeLabel), "parse empty mode");
        AssertEq("", modeLabel, "empty mode label");

        AssertEq(false, GlazeModeWatcher.TryParseBindingModesEvent("{\"data\":{\"eventType\":\"focus_changed\"}}", out modeLabel), "ignore non-mode event");

        AssertEq(false, DndController.IsDndProfile(DndController.ProfileUnrestricted), "unrestricted not dnd");
        AssertEq(true, DndController.IsDndProfile(DndController.ProfilePriorityOnly), "priority is dnd");
        AssertEq(true, DndController.IsDndProfile(DndController.ProfileAlarmsOnly), "alarms is dnd");
        AssertEq(DndController.ProfilePriorityOnly, DndController.ComputeNextToggleProfile(DndController.ProfileUnrestricted), "toggle off -> priority");
        AssertEq(DndController.ProfileUnrestricted, DndController.ComputeNextToggleProfile(DndController.ProfilePriorityOnly), "toggle priority -> off");
        AssertEq(DndController.ProfileUnrestricted, DndController.ComputeNextToggleProfile(DndController.ProfileAlarmsOnly), "toggle alarms -> off");

        AssertEq(2700, NightLightController.ClampKelvin(1200), "clamp min kelvin");
        AssertEq(6500, NightLightController.ClampKelvin(9000), "clamp max kelvin");
        AssertEq(0, NightLightController.KelvinToWarmthPercent(6500), "6500K -> 0% warmth");
        AssertEq(100, NightLightController.KelvinToWarmthPercent(2700), "2700K -> 100% warmth");
        ushort[] idRamp = NightLightController.BuildGammaRamp(6500);
        AssertEq((ushort)65535, idRamp[255], "identity R255");
        AssertEq((ushort)65535, idRamp[511], "identity G255");
        AssertEq((ushort)65535, idRamp[767], "identity B255");
        ushort[] warmRamp = NightLightController.BuildGammaRamp(3800);
        AssertEq(true, warmRamp[767] < warmRamp[511] && warmRamp[511] < warmRamp[255], "warm ramp reduces B < G < R");

        if (_failed > 0)
        {
            Console.Error.WriteLine("{0} test(s) failed.", _failed);
            return 1;
        }
        Console.WriteLine("OK: all GlazeOsd tests passed.");
        return 0;
    }
}
