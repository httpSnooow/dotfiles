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
        AssertEq(0.52f, OsdTheme.StepVolume(0.50f, 0.02f), "step up");
        AssertEq(0.00f, OsdTheme.StepVolume(0.01f, -0.02f), "step down floor");

        if (_failed > 0)
        {
            Console.Error.WriteLine("{0} test(s) failed.", _failed);
            return 1;
        }
        Console.WriteLine("OK: all GlazeOsd tests passed.");
        return 0;
    }
}
