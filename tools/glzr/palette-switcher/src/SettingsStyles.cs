using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading.Tasks;

namespace GlazePaletteSwitcher
{
    internal sealed class SettingsStyles
    {
        public readonly Dictionary<string, string> Prompts = new Dictionary<string, string>();
        public readonly Dictionary<string, string> Bars = new Dictionary<string, string>();
        public string ActivePrompt { get; private set; }
        public string ActiveBar { get; private set; }

        public static SettingsStyles Load(string python, string repoRoot)
        {
            string output = Run(python, repoRoot, "settings_styles.py");
            SettingsStyles styles = new SettingsStyles();
            using (StringReader reader = new StringReader(output))
            {
                string line;
                while ((line = reader.ReadLine()) != null)
                    styles.AddRow(line.Split('\t'));
            }
            if (styles.ActivePrompt == null || styles.ActiveBar == null)
                throw new InvalidDataException("Incomplete style catalog.");
            return styles;
        }

        private void AddRow(string[] row)
        {
            if (row.Length != 4 || (row[0] != "prompt" && row[0] != "bar") ||
                !Regex.IsMatch(row[1], @"\A[a-z][a-z0-9_-]*\z") || string.IsNullOrWhiteSpace(row[2]) ||
                (row[3] != "1" && row[3] != "0"))
                throw new InvalidDataException("Invalid style catalog entry.");

            bool prompt = row[0] == "prompt";
            (prompt ? Prompts : Bars).Add(row[1], row[2]);
            if (row[3] != "1") return;
            if ((prompt ? ActivePrompt : ActiveBar) != null)
                throw new InvalidDataException("Multiple active styles.");
            if (prompt) ActivePrompt = row[1];
            else ActiveBar = row[1];
        }

        public void Apply(string python, string repoRoot, bool prompt, string key)
        {
            if (!(prompt ? Prompts : Bars).ContainsKey(key))
                throw new ArgumentException("Unknown style.", "key");
            Run(python, repoRoot, (prompt ? "starprompt.py " : "yasb_bar.py ") + key);
            if (prompt) ActivePrompt = key;
            else ActiveBar = key;
        }

        public static void ApplyFocusBar(string python, string repoRoot, bool enabled)
        {
            Run(python, repoRoot, enabled ? "focus_yasb.py on" : "focus_yasb.py off");
        }

        private static string Run(string python, string repoRoot, string arguments)
        {
            ProcessStartInfo info = new ProcessStartInfo(python, "-X utf8 " + arguments)
            {
                WorkingDirectory = Path.Combine(repoRoot, "scripts", "desktop"),
                CreateNoWindow = true,
                UseShellExecute = false,
                RedirectStandardOutput = true,
                RedirectStandardError = true,
                StandardOutputEncoding = Encoding.UTF8
            };
            using (Process process = Process.Start(info))
            {
                Task<string> output = process.StandardOutput.ReadToEndAsync();
                Task<string> error = process.StandardError.ReadToEndAsync();
                if (!process.WaitForExit(10000))
                {
                    process.Kill();
                    throw new TimeoutException("Style command timed out.");
                }
                if (process.ExitCode != 0 || !Task.WaitAll(new Task[] { output, error }, 1000))
                    throw new InvalidOperationException("Style command failed.");
                return output.Result;
            }
        }
    }
}
