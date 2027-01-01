using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Threading.Tasks;
using GlazeInactiveDim;

namespace GlazePaletteSwitcher
{
    internal static class FocusEditor
    {
        public static readonly Dictionary<string, string> Presets = new Dictionary<string, string> {
            { "balanced", "Balanced · Padrão" }, { "minimal", "Minimal" }, { "ambient", "Ambient" },
            { "dynamic", "Dynamic" }, { "clean", "Clean" }, { "classic", "Classic" },
            { "off", "Off" }, { "custom", "Personalizado" }
        };
        public static readonly Dictionary<string, string> Fields = new Dictionary<string, string> {
            { "marker", "Indicador" }, { "position", "Posição" }, { "color", "Cor" },
            { "width", "Largura da Pill" }, { "thickness", "Espessura" },
            { "duration", "Animação" }, { "dim", "Atenuar inativas" }, { "pulse", "Pulso" },
            { "yasb", "Mostrar na YASB" }
        };
        private static readonly string[] Markers = { "pill", "dot", "borders", "none" };
        private static readonly string[] Colors = { "auto", "rose", "iris", "pine" };

        public static Dictionary<string, string> Choices()
        {
            return new Dictionary<string, string>(Presets) { { "exceptions", "Exceções de opacidade" } };
        }

        private static string Cycle(string[] choices, string current, int step)
        {
            return choices[(Array.IndexOf(choices, current) + Math.Sign(step) + choices.Length) % choices.Length];
        }

        public static void Adjust(FocusOptions value, string key, int step)
        {
            switch (key)
            {
                case "marker": value.Marker = Cycle(Markers, value.Marker, step); break;
                case "position": value.Position = value.Position == "top" ? "bottom" : "top"; break;
                case "color": value.Color = Cycle(Colors, value.Color, step); break;
                case "width": value.Width += step; break;
                case "thickness": value.Thickness += step; break;
                case "duration": value.Duration += 10 * step; break;
                case "dim": value.Dim += step; break;
                case "pulse": value.Pulse = !value.Pulse; break;
                case "yasb": value.Yasb = !value.Yasb; break;
                default: throw new ArgumentException("Unknown focus setting.");
            }
            value.Normalize();
        }

        public static string Label(FocusOptions value, string key)
        {
            switch (key)
            {
                case "marker": return value.Marker == "pill" ? "Pill" : value.Marker == "dot" ? "Dot" :
                    value.Marker == "borders" ? "Bordas" : "Nenhum";
                case "position": return value.Position == "top" ? "Superior" : "Inferior";
                case "color": return value.Color == "auto" ? "Automática" : value.Color;
                case "width": return value.Width + " px";
                case "thickness": return value.Thickness + " px";
                case "duration": return value.Duration == 0 ? "Desativada" : value.Duration + " ms";
                case "dim": return value.Dim + "%";
                case "pulse": return value.Pulse ? "Sim" : "Não";
                case "yasb": return value.Yasb ? "Sim" : "Não";
                default: throw new ArgumentException("Unknown focus setting.");
            }
        }

        public static string Summary(FocusOptions value)
        {
            var labels = new List<string>();
            if (value.Marker != "none") labels.Add(Label(value, "marker"));
            if (value.Dim > 0) labels.Add("Inativas −" + Label(value, "dim"));
            if (value.Pulse) labels.Add("Pulso");
            labels.Add("Rastro");
            if (value.Yasb) labels.Add("YASB");
            return string.Join("  ·  ", labels);
        }
    }

    internal sealed partial class SwitcherForm
    {
        private FocusOptions _focus = FocusOptions.Load();
        private FocusOptions _focusDraft;

        private void DrawFocusSample(Graphics g, PalettePreset theme, Rectangle bar, Rectangle active,
            Rectangle inactive, bool? square, FocusOptions value)
        {
            Color accent = value.Color == "iris" ? theme.Iris : value.Color == "pine" ? theme.Pine : theme.Rose;
            if (value.Yasb)
                LabelText(g, "WezTerm", Rectangle.Inflate(bar, -S(6), 0), _fontBadge, theme.Text, true);
            if (value.Dim > 0)
                using (var shape = CreateRoundedRect(inactive, S(8), square))
                using (var tint = new SolidBrush(Color.FromArgb(value.Dim * 255 / 100, theme.Background)))
                    g.FillPath(tint, shape);
            if (value.Pulse)
                using (var shape = CreateRoundedRect(active, S(8), square))
                using (var tint = new SolidBrush(Color.FromArgb(44, accent))) g.FillPath(tint, shape);
            using (var trail = new Pen(theme.Iris, S(3)))
                g.DrawBezier(trail, inactive.Left + S(32), inactive.Bottom - S(16),
                    inactive.Left, inactive.Top, active.Right, active.Bottom, active.Right - S(36), active.Top + S(30));
            if (value.Marker != "pill" && value.Marker != "dot") return;
            int h = S(value.Thickness + (value.Marker == "dot" ? 2 : 0));
            int w = value.Marker == "dot" ? h : Math.Min(S(value.Width), active.Width);
            int y = value.Position == "top" ? active.Top - S(4) : active.Bottom + S(5);
            var mark = new Rectangle(active.Left + (active.Width - w) / 2, y - h / 2, w, h);
            using (var brush = new SolidBrush(accent))
            using (var shape = CreateRoundedRect(mark, h / 2f, false))
                g.FillPath(brush, shape);
        }

        private void OpenFocusExceptions()
        {
            if (_options.DryRun) return;
            try
            {
                string path = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile),
                    ".glzr", "inactive-dim", "config.json");
                if (!File.Exists(path)) throw new FileNotFoundException();
                using (Process.Start(new ProcessStartInfo(Path.Combine(Environment.SystemDirectory, "notepad.exe"),
                    "\"" + path + "\"") { UseShellExecute = false })) { }
            }
            catch (Exception ex)
            {
                _log("Focus exceptions: " + ex.GetType().Name);
                _cornerStatusText = "Não foi possível abrir as exceções.";
                _cornerStatusIsError = true;
                _cornerNoticeTicks = 6;
            }
        }

        private async void ApplyFocus(FocusOptions value)
        {
            _savingStyle = true;
            _cornerStatusText = "Aplicando indicador de foco…";
            _cornerStatusIsError = false;
            _cornerNoticeTicks = 0;
            Invalidate();
            try
            {
                if (!_options.DryRun)
                {
                    await Task.Run(() => SaveFocus(value));
                    _focus = value;
                }
                if (IsDisposed || _closing) return;
                OpenPage(SettingsPage.Focus);
                _cornerStatusText = _options.DryRun ? "Simulação" : "Indicador de foco salvo";
            }
            catch (Exception ex)
            {
                _log("Focus: " + ex.GetType().Name);
                _cornerStatusText = "Falha ao aplicar o foco. Enter para repetir.";
                _cornerStatusIsError = true;
            }
            finally
            {
                _savingStyle = false;
                _cornerNoticeTicks = 6;
                if (!IsDisposed && !_closing) Invalidate();
            }
        }

        private void SaveFocus(FocusOptions value)
        {
            bool updateBar = value.Yasb != _focus.Yasb;
            if (updateBar) SettingsStyles.ApplyFocusBar(FindPythonExe(), _repoRoot, value.Yasb);
            try { value.Save(); }
            catch
            {
                if (updateBar) SettingsStyles.ApplyFocusBar(FindPythonExe(), _repoRoot, _focus.Yasb);
                throw;
            }
        }
    }
}
