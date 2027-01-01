using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;

namespace GlazePaletteSwitcher
{
    internal sealed class TerminalPadding
    {
        public static readonly Dictionary<string, string> Choices = new Dictionary<string, string> {
            { "compact", "Compacto" }, { "default", "Padrão" },
            { "comfortable", "Confortável" }, { "spacious", "Espaçoso" }, { "custom", "Personalizado" }
        };
        private static readonly Dictionary<string, TerminalPadding> presets = new Dictionary<string, TerminalPadding> {
            { "compact", new TerminalPadding(4, 4, 4, 4) },
            { "default", new TerminalPadding(10, 10, 8, 8) },
            { "comfortable", new TerminalPadding(20, 20, 16, 16) },
            { "spacious", new TerminalPadding(32, 32, 28, 28) }
        };
        public static readonly string StatePath = Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), ".config", "wezterm-padding.local");
        private readonly int[] sides;
        public int this[int index] { get { return sides[index]; } }

        private TerminalPadding(params int[] values) { sides = values; }

        public static TerminalPadding Preset(string key) { return presets[key]; }

        public string Key
        {
            get
            {
                foreach (var entry in presets)
                    if (Array.TrueForAll(new[] { 0, 1, 2, 3 }, i => sides[i] == entry.Value[i]))
                        return entry.Key;
                return "custom";
            }
        }

        public TerminalPadding Adjust(int index, int delta)
        {
            int[] next = (int[])sides.Clone();
            next[index] = Math.Min(96, Math.Max(0, next[index] + delta));
            return new TerminalPadding(next);
        }

        public override string ToString() { return string.Join(" ", sides); }

        public static TerminalPadding Load(string path)
        {
            try
            {
                if (File.Exists(path) && new FileInfo(path).Length <= 64)
                {
                    string[] fields = File.ReadAllText(path).Split((char[])null, StringSplitOptions.RemoveEmptyEntries);
                    var values = new int[4];
                    if (fields.Length == 4)
                    {
                        for (int i = 0; i < 4; i++)
                            if (!int.TryParse(fields[i], NumberStyles.None, CultureInfo.InvariantCulture, out values[i])
                                || values[i] > 96) return Preset("default");
                        return new TerminalPadding(values);
                    }
                }
            }
            catch (IOException) { }
            catch (UnauthorizedAccessException) { }
            return Preset("default");
        }

        public void Save(string path)
        {
            Directory.CreateDirectory(Path.GetDirectoryName(path));
            string temp = path + "." + Guid.NewGuid().ToString("N");
            try
            {
                File.WriteAllText(temp, ToString(), Encoding.ASCII);
                if (File.Exists(path)) File.Replace(temp, path, null);
                else File.Move(temp, path);
            }
            finally { if (File.Exists(temp)) File.Delete(temp); }
        }
    }
}
