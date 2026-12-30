using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Web.Script.Serialization;

namespace GlazeIdleDaemon
{
    public enum IdleStage
    {
        Active = 0,
        Dimmed = 1,
        Locked = 2,
        DpmsOff = 3
    }

    public enum IdleAction
    {
        None = 0,
        Dim = 1,
        RestoreBrightness = 2,
        Lock = 3,
        DpmsOff = 4
    }

    public sealed class IdleConfig
    {
        public bool Enabled { get; set; }
        public int PollIntervalMs { get; set; }
        public int DimTimeoutSec { get; set; }
        public int DimBrightnessPercent { get; set; }
        public int LockTimeoutSec { get; set; }
        public int DpmsOffTimeoutSec { get; set; }
        public bool InhibitOnFullscreen { get; set; }
        public bool InhibitOnAudio { get; set; }
        public HashSet<string> InhibitProcesses { get; set; }
        public List<string> InhibitTitleKeywords { get; set; }

        public static IdleConfig CreateDefault()
        {
            return new IdleConfig
            {
                Enabled = true,
                PollIntervalMs = 2000,
                DimTimeoutSec = 240,
                DimBrightnessPercent = 20,
                LockTimeoutSec = 0,
                DpmsOffTimeoutSec = 0,
                InhibitOnFullscreen = true,
                InhibitOnAudio = true,
                InhibitProcesses = new HashSet<string>(StringComparer.OrdinalIgnoreCase)
                {
                    "mpv", "vlc", "obs64", "obs", "Zoom", "Teams", "ms-teams"
                },
                InhibitTitleKeywords = new List<string>
                {
                    "YouTube", "Twitch", "Netflix", "Prime Video", "Disney+",
                    "Crunchyroll", "Google Meet", "Zoom", "Microsoft Teams"
                }
            };
        }

        public static IdleConfig LoadFromFile(string path)
        {
            if (string.IsNullOrWhiteSpace(path) || !File.Exists(path))
                return CreateDefault();
            try
            {
                return LoadFromJson(File.ReadAllText(path));
            }
            catch
            {
                return CreateDefault();
            }
        }

        public static IdleConfig LoadFromJson(string json)
        {
            IdleConfig cfg = CreateDefault();
            if (string.IsNullOrWhiteSpace(json))
                return cfg;

            try
            {
                JavaScriptSerializer ser = new JavaScriptSerializer();
                Dictionary<string, object> root = ser.DeserializeObject(json) as Dictionary<string, object>;
                if (root == null) return cfg;

                object val;
                int iv;
                if (TryGet(root, "enabled", out val) && val is bool)
                    cfg.Enabled = (bool)val;
                if (TryGetInt(root, "pollIntervalMs", out iv))
                    cfg.PollIntervalMs = Math.Max(500, Math.Min(30000, iv));
                if (TryGetInt(root, "dimTimeoutSec", out iv))
                    cfg.DimTimeoutSec = Math.Max(0, Math.Min(7200, iv));
                if (TryGetInt(root, "dimBrightnessPercent", out iv))
                    cfg.DimBrightnessPercent = Math.Max(5, Math.Min(80, iv));
                if (TryGetInt(root, "lockTimeoutSec", out iv))
                    cfg.LockTimeoutSec = Math.Max(0, Math.Min(14400, iv));
                if (TryGetInt(root, "dpmsOffTimeoutSec", out iv))
                    cfg.DpmsOffTimeoutSec = Math.Max(0, Math.Min(14400, iv));
                if (TryGet(root, "inhibitOnFullscreen", out val) && val is bool)
                    cfg.InhibitOnFullscreen = (bool)val;
                if (TryGet(root, "inhibitOnAudio", out val) && val is bool)
                    cfg.InhibitOnAudio = (bool)val;

                if (TryGet(root, "inhibitProcesses", out val) && val is IEnumerable && !(val is string))
                {
                    HashSet<string> set = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
                    foreach (object item in (IEnumerable)val)
                    {
                        string s = item as string;
                        if (!string.IsNullOrWhiteSpace(s)) set.Add(s.Trim());
                    }
                    cfg.InhibitProcesses = set;
                }

                if (TryGet(root, "inhibitTitleKeywords", out val) && val is IEnumerable && !(val is string))
                {
                    List<string> list = new List<string>();
                    foreach (object item in (IEnumerable)val)
                    {
                        string s = item as string;
                        if (!string.IsNullOrWhiteSpace(s)) list.Add(s.Trim());
                    }
                    cfg.InhibitTitleKeywords = list;
                }
            }
            catch
            {
                return CreateDefault();
            }

            return cfg;
        }

        private static bool TryGet(Dictionary<string, object> dict, string key, out object value)
        {
            if (dict.TryGetValue(key, out value)) return true;
            foreach (KeyValuePair<string, object> kv in dict)
            {
                if (string.Equals(kv.Key, key, StringComparison.OrdinalIgnoreCase))
                {
                    value = kv.Value;
                    return true;
                }
            }
            value = null;
            return false;
        }

        private static bool TryGetInt(Dictionary<string, object> dict, string key, out int result)
        {
            result = 0;
            object raw;
            if (!TryGet(dict, key, out raw) || raw == null) return false;
            try
            {
                result = Convert.ToInt32(raw, CultureInfo.InvariantCulture);
                return true;
            }
            catch { return false; }
        }
    }

    public static class IdleDimMath
    {
        public static double ComputeOverlayOpacity(int targetBrightnessPercent)
        {
            int clamped = Math.Max(5, Math.Min(80, targetBrightnessPercent));
            double opacity = 1.0 - (clamped / 100.0);
            if (opacity < 0.20) return 0.20;
            if (opacity > 0.85) return 0.85;
            return Math.Round(opacity, 3);
        }

        public static int ComputeProbeThresholdSec(IdleConfig cfg)
        {
            if (cfg == null)
                return 30;

            int minPositive = int.MaxValue;
            if (cfg.DimTimeoutSec > 0 && cfg.DimTimeoutSec < minPositive)
                minPositive = cfg.DimTimeoutSec;
            if (cfg.LockTimeoutSec > 0 && cfg.LockTimeoutSec < minPositive)
                minPositive = cfg.LockTimeoutSec;
            if (cfg.DpmsOffTimeoutSec > 0 && cfg.DpmsOffTimeoutSec < minPositive)
                minPositive = cfg.DpmsOffTimeoutSec;

            if (minPositive == int.MaxValue)
                return 30;

            return Math.Max(5, minPositive - 5);
        }
    }

    public static class InhibitPolicy
    {
        public static bool IsSystemBusyFromQuns(int quns, bool overlayActive)
        {
            // 2 = QUNS_BUSY, 3 = QUNS_RUNNING_D3D_FULL_SCREEN, 4 = QUNS_PRESENTATION_MODE
            // Ignore QUNS_BUSY while our own fullscreen dim overlay is active, since Windows
            // classifies any fullscreen topmost window (including DimOverlayForm) as QUNS_BUSY.
            if (quns == 3 || quns == 4)
                return true;
            if (quns == 2)
                return !overlayActive;
            return false;
        }

        public static string GetInhibitReason(
            bool systemBusyOrPresentation,
            bool foregroundFullscreen,
            bool audioPlaying,
            string foregroundProcess,
            string foregroundTitle,
            IdleConfig config)
        {
            if (config == null)
                return string.Empty;

            if (systemBusyOrPresentation)
                return "system-busy";

            if (config.InhibitOnFullscreen && foregroundFullscreen)
                return "fullscreen";

            if (config.InhibitOnAudio && audioPlaying)
                return "audio";

            if (!string.IsNullOrWhiteSpace(foregroundProcess) &&
                config.InhibitProcesses != null &&
                config.InhibitProcesses.Contains(foregroundProcess.Trim()))
                return "process:" + foregroundProcess.Trim();

            if (!string.IsNullOrWhiteSpace(foregroundTitle) && config.InhibitTitleKeywords != null)
            {
                for (int i = 0; i < config.InhibitTitleKeywords.Count; i++)
                {
                    string kw = config.InhibitTitleKeywords[i];
                    if (!string.IsNullOrEmpty(kw) &&
                        foregroundTitle.IndexOf(kw, StringComparison.OrdinalIgnoreCase) >= 0)
                        return "title:" + kw;
                }
            }

            return string.Empty;
        }

        public static bool ShouldInhibit(
            bool systemBusyOrPresentation,
            bool foregroundFullscreen,
            bool audioPlaying,
            string foregroundProcess,
            string foregroundTitle,
            IdleConfig config)
        {
            return !string.IsNullOrEmpty(GetInhibitReason(
                systemBusyOrPresentation,
                foregroundFullscreen,
                audioPlaying,
                foregroundProcess,
                foregroundTitle,
                config));
        }
    }

    public sealed class IdleStateMachine
    {
        public IdleStage Stage { get; private set; }
        public bool BrightnessDimmed { get; private set; }

        public void Reset()
        {
            Stage = IdleStage.Active;
            BrightnessDimmed = false;
        }

        public void NotifySessionLocked()
        {
            if (Stage < IdleStage.Locked)
                Stage = IdleStage.Locked;
            BrightnessDimmed = false;
        }

        public IdleAction Evaluate(int idleSeconds, bool isInhibited, IdleConfig cfg)
        {
            return Evaluate(idleSeconds, isInhibited, cfg, false);
        }

        public IdleAction Evaluate(int idleSeconds, bool isInhibited, IdleConfig cfg, bool sessionLocked)
        {
            if (cfg == null || !cfg.Enabled)
            {
                if (BrightnessDimmed)
                {
                    Stage = sessionLocked ? IdleStage.Locked : IdleStage.Active;
                    BrightnessDimmed = false;
                    return IdleAction.RestoreBrightness;
                }
                Stage = sessionLocked ? IdleStage.Locked : IdleStage.Active;
                return IdleAction.None;
            }

            if (sessionLocked)
            {
                if (Stage < IdleStage.Locked)
                    Stage = IdleStage.Locked;

                if (BrightnessDimmed)
                {
                    BrightnessDimmed = false;
                    return IdleAction.RestoreBrightness;
                }

                if (cfg.DpmsOffTimeoutSec > 0)
                {
                    if (idleSeconds < cfg.DpmsOffTimeoutSec)
                    {
                        Stage = IdleStage.Locked;
                        return IdleAction.None;
                    }
                    if (!isInhibited && Stage < IdleStage.DpmsOff)
                    {
                        Stage = IdleStage.DpmsOff;
                        return IdleAction.DpmsOff;
                    }
                }
                return IdleAction.None;
            }

            int activeResetThreshold = cfg.DimTimeoutSec > 0
                ? cfg.DimTimeoutSec
                : (cfg.LockTimeoutSec > 0 ? cfg.LockTimeoutSec : Math.Max(10, cfg.DpmsOffTimeoutSec));

            // User returned (activity detected)
            if (idleSeconds < activeResetThreshold)
            {
                bool shouldRestore = BrightnessDimmed;
                Stage = IdleStage.Active;
                BrightnessDimmed = false;
                return shouldRestore ? IdleAction.RestoreBrightness : IdleAction.None;
            }

            // Inhibited: restore brightness if pre-lock, never regress an already-locked session back to Active
            if (isInhibited)
            {
                if (Stage >= IdleStage.Locked)
                {
                    BrightnessDimmed = false;
                    return IdleAction.None;
                }

                bool shouldRestore = BrightnessDimmed;
                Stage = IdleStage.Active;
                BrightnessDimmed = false;
                return shouldRestore ? IdleAction.RestoreBrightness : IdleAction.None;
            }

            if (cfg.DpmsOffTimeoutSec > 0 && idleSeconds >= cfg.DpmsOffTimeoutSec && Stage < IdleStage.DpmsOff)
            {
                Stage = IdleStage.DpmsOff;
                BrightnessDimmed = false;
                return IdleAction.DpmsOff;
            }

            if (cfg.LockTimeoutSec > 0 && idleSeconds >= cfg.LockTimeoutSec && Stage < IdleStage.Locked)
            {
                Stage = IdleStage.Locked;
                BrightnessDimmed = false;
                return IdleAction.Lock;
            }

            if (cfg.DimTimeoutSec > 0 && idleSeconds >= cfg.DimTimeoutSec && Stage == IdleStage.Active)
            {
                Stage = IdleStage.Dimmed;
                BrightnessDimmed = true;
                return IdleAction.Dim;
            }

            return IdleAction.None;
        }
    }
}
