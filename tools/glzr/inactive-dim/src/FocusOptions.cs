using System;
using System.IO;
using System.Text;
using System.Web.Script.Serialization;

namespace GlazeInactiveDim
{
    internal sealed class FocusOptions
    {
        public static readonly string LocalPath = Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), ".config", "focus.local.json");

        public string Marker = "pill";
        public string Position = "top";
        public string Color = "auto";
        public int Width = 40;
        public int Thickness = 4;
        public int Duration = 180;
        public int Dim = 6;
        public bool Pulse;
        public bool Yasb;

        public FocusOptions Copy() { return (FocusOptions)MemberwiseClone(); }

        public static FocusOptions Preset(string key)
        {
            var result = new FocusOptions { Marker = "none", Dim = 0 };
            switch (key)
            {
                case "minimal": result.Marker = "pill"; break;
                case "ambient": result.Dim = 8; break;
                case "dynamic": result.Pulse = true; break;
                case "clean": result.Yasb = true; break;
                case "classic": result.Marker = "borders"; result.Dim = 10; break;
                case "off": break;
                default: return new FocusOptions();
            }
            return result;
        }

        [ScriptIgnore]
        public string PresetKey
        {
            get
            {
                foreach (string key in new[] { "balanced", "minimal", "ambient", "dynamic", "clean", "classic", "off" })
                {
                    var p = Preset(key);
                    if (Marker == p.Marker && Dim == p.Dim && Pulse == p.Pulse &&
                        Yasb == p.Yasb && Width == p.Width && Thickness == p.Thickness &&
                        Duration == p.Duration && Position == p.Position && Color == p.Color)
                        return key;
                }
                return "custom";
            }
        }

        internal void Normalize()
        {
            if (Marker != "dot" && Marker != "borders" && Marker != "none") Marker = "pill";
            if (Position != "bottom") Position = "top";
            if (Color != "rose" && Color != "pine" && Color != "iris") Color = "auto";
            Width = Math.Max(16, Math.Min(80, Width));
            Thickness = Math.Max(2, Math.Min(8, Thickness));
            Duration = Math.Max(0, Math.Min(400, Duration));
            Dim = Math.Max(0, Math.Min(25, Dim));
        }

        public static FocusOptions Load() { return Load(LocalPath); }

        public static FocusOptions Load(string path)
        {
            try
            {
                var file = new FileInfo(path);
                if (!file.Exists || file.Length > 4096) return new FocusOptions();
                var options = new JavaScriptSerializer().Deserialize<FocusOptions>(File.ReadAllText(path));
                if (options == null) return new FocusOptions();
                options.Normalize();
                return options;
            }
            catch (IOException) { }
            catch (UnauthorizedAccessException) { }
            catch (ArgumentException) { }
            catch (InvalidOperationException) { }
            catch (FormatException) { }
            catch (OverflowException) { }
            return new FocusOptions();
        }

        [System.Runtime.InteropServices.DllImport("kernel32.dll", CharSet = System.Runtime.InteropServices.CharSet.Unicode, SetLastError = true)]
        private static extern bool MoveFileEx(string source, string destination, int flags);

        public void Save() { Save(LocalPath); }

        public void Save(string path)
        {
            Normalize();
            Directory.CreateDirectory(Path.GetDirectoryName(path));
            string temporary = path + "." + Guid.NewGuid().ToString("N") + ".tmp";
            try
            {
                File.WriteAllText(temporary, new JavaScriptSerializer().Serialize(this), new UTF8Encoding(false));
                if (!MoveFileEx(temporary, path, 1))
                    throw new IOException("Could not save focus settings.", new System.ComponentModel.Win32Exception());
            }
            finally { File.Delete(temporary); }
        }
    }
}
