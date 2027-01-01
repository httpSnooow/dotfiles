using System;
using System.Drawing;
using System.Windows.Forms;

namespace GlazePaletteSwitcher
{
    internal sealed partial class SwitcherForm
    {
        private int MenuRowHeight { get { return Math.Min(S(52), (_listRect.Height - S(12)) / Math.Max(7, _menu.Items.Count)); } }

        private void MenuMouse(MouseEventArgs e, bool click)
        {
            if (click && e.Button == MouseButtons.Right) { GoBack(); return; }
            int y = e.Y - _listRect.Top - S(6);
            int index = y / Math.Max(1, MenuRowHeight);
            bool hit = _listRect.Contains(e.Location) && y >= 0 && index < _menu.Items.Count;
            Cursor = hit ? Cursors.Hand : Cursors.Default;
            if (!hit || !click) return;
            _menu.Move(index - _menu.Index);
            if (e.Button == MouseButtons.Left)
            {
                if (_menu.Page == SettingsPage.EditFocus && e.X >= _listRect.Width * 0.56)
                    FocusEditor.Adjust(_focusDraft, _menu.Selected.Key, e.X < _listRect.Width * 0.76 ? -1 : 1);
                else ChooseSetting();
            }
            Invalidate();
        }

        private string PageName(SettingsPage page)
        {
            switch (page)
            {
                case SettingsPage.Focus: return "Indicador de foco";
                case SettingsPage.EditFocus: return "Personalizar foco";
                case SettingsPage.Padding: return "Espaçamento";
                case SettingsPage.EditPadding: return "Personalizado";
                case SettingsPage.Prompt: return "Starprompt";
                case SettingsPage.Bar: return "Status Bar";
                case SettingsPage.Corners: return "Cantos";
                case SettingsPage.Variant: return "Modo de aparência";
                default: return "Settings Center";
            }
        }

        private string CurrentValue(SettingsPage page, PalettePreset t)
        {
            switch (page)
            {
                case SettingsPage.Focus: return FocusEditor.Presets[_focus.PresetKey];
                case SettingsPage.Padding: return TerminalPadding.Choices[_padding.Key];
                case SettingsPage.Palettes: return t.Name;
                case SettingsPage.Corners: return _squareCorners ? "Quadrados" : "Arredondados";
                case SettingsPage.Variant: return _activeLight ? "Claro" : "Escuro";
                case SettingsPage.Wallpapers: return "Biblioteca";
                case SettingsPage.Extract: return "OKLCH";
                default:
                    if (_styles == null) return _loadingStyles ? "Carregando…" : "Indisponível";
                    return page == SettingsPage.Bar ? _styles.Bars[_styles.ActiveBar] : _styles.Prompts[_styles.ActivePrompt];
            }
        }

        private void LabelText(Graphics g, string text, Rectangle box, Font font, Color color, bool right = false)
        {
            using (var brush = new SolidBrush(color))
            using (var format = new StringFormat {
                Alignment = right ? StringAlignment.Far : StringAlignment.Near,
                LineAlignment = StringAlignment.Center, FormatFlags = StringFormatFlags.NoWrap,
                Trimming = StringTrimming.EllipsisCharacter })
                g.DrawString(text, font, brush, box, format);
        }

        private void DrawSettings(Graphics g, PalettePreset t)
        {
            int pad = S(20);
            string title = PageName(_menu.Page);
            if (_menu.Page != SettingsPage.Home) title = "Settings   /   " + title;
            LabelText(g, title, new Rectangle(pad, 0, _listRect.Width - pad, _searchRect.Height), _fontTitle, t.Text);
            string search = _menu.Query.Length > 0 || _searching ? "/  " + _menu.Query + (_caretVisible ? "│" : "") : "/   Pesquisar";
            if (_menu.Page == SettingsPage.EditFocus) search = "←   Ajustar   →";
            if (_menu.Page == SettingsPage.EditPadding) search = "0 – 96 px";
            LabelText(g, search, new Rectangle(_previewRect.Left, 0, _previewRect.Width - pad, _searchRect.Height), _fontRowRegular, t.Subtle, true);
            using (var line = new Pen(t.Overlay))
                g.DrawLine(line, pad, _searchRect.Bottom, Width - pad, _searchRect.Bottom);
            using (var path = CreateRoundedRect(Rectangle.Inflate(_previewRect, -S(12), -S(12)), S(12)))
            using (var brush = new SolidBrush(t.Surface)) g.FillPath(brush, path);
            if (_menu.Selected == null)
            {
                string message = IsStylePage && _styles == null ?
                    (_loadingStyles ? "Carregando…" : "Falha ao carregar. Enter para repetir.") : "Nenhum resultado";
                LabelText(g, message, Rectangle.Inflate(_listRect, -pad, 0), _fontEmpty, t.Text);
                return;
            }
            int height = MenuRowHeight;
            for (int i = 0; i < _menu.Items.Count; i++)
            {
                var row = new Rectangle(S(12), _listRect.Top + S(6) + i * height, _listRect.Width - S(16), height);
                DrawSettingRow(g, row, _menu.Items[i], i == _menu.Index, t);
            }
            DrawSettingDetail(g, t, Rectangle.Inflate(_previewRect, -S(32), -S(28)), _menu.Selected);
        }

        private void DrawSettingRow(Graphics g, Rectangle row, SettingsItem item, bool selected, PalettePreset t)
        {
            if (selected)
            {
                using (var path = CreateRoundedRect(Rectangle.Inflate(row, 0, -S(2)), S(8)))
                using (var brush = new SolidBrush(Color.FromArgb(40, t.Iris))) g.FillPath(brush, path);
                using (var accent = new SolidBrush(t.Iris))
                    g.FillRectangle(accent, row.Left, row.Top + S(10), S(3), row.Height - S(20));
            }
            bool home = _menu.Page == SettingsPage.Home;
            string value = home ? CurrentValue(item.Page, t) : item.Key == ActiveKey(item.Page) ? "Ativo" : "";
            if (_menu.Page == SettingsPage.EditFocus)
                value = "‹  " + FocusEditor.Label(_focusDraft, item.Key) + "  ›";
            if (_menu.Page == SettingsPage.EditPadding)
                value = _draft[_menu.Items.IndexOf(item)] + " px";
            var box = Rectangle.Inflate(row, -S(12), 0);
            int split = home || _menu.Page == SettingsPage.EditFocus ? box.Width * 56 / 100 : box.Width - S(52);
            LabelText(g, item.Label, new Rectangle(box.X, box.Y, split, box.Height),
                selected ? _fontRowBold : _fontRowRegular, selected ? t.Iris : t.Text);
            LabelText(g, value, new Rectangle(box.Left + split, box.Y, box.Width - split, box.Height),
                _fontMeta, home ? t.Subtle : t.Foam, true);
        }

        private void DrawSettingDetail(Graphics g, PalettePreset t, Rectangle area, SettingsItem item)
        {
            bool home = _menu.Page == SettingsPage.Home;
            string group = home ? item.Group : PageName(item.Page);
            LabelText(g, group.ToUpperInvariant(), new Rectangle(area.Left, area.Top, area.Width, S(22)), _fontBadge, t.Iris);
            LabelText(g, item.Label, new Rectangle(area.Left, area.Top + S(24), area.Width, S(32)), _fontTitle, t.Text);
            var frame = new Rectangle(area.Left, area.Top + S(72), area.Width, area.Height - S(128));
            string key = home ? ActiveKey(item.Page) : item.Key;
            string note = t.Name;
            if (item.Page == SettingsPage.Focus || item.Page == SettingsPage.EditFocus)
            {
                var sample = item.Page == SettingsPage.EditFocus ? _focusDraft :
                    home || key == "custom" || key == "exceptions" ? _focus : GlazeInactiveDim.FocusOptions.Preset(key);
                if (frame.Height > S(100)) DrawMiniDesktopMockup(g, frame, t, _squareCorners, sample);
                note = key == "exceptions" ? "Editar config.json do inactive-dim (chezmoi)" : FocusEditor.Summary(sample);
            }
            else if (item.Page == SettingsPage.Padding || item.Page == SettingsPage.EditPadding)
            {
                var padding = item.Page == SettingsPage.EditPadding ? _draft :
                    home || key == "custom" ? _padding : TerminalPadding.Preset(key);
                if (_styles != null) DrawStylePreview(g, frame, t, true, _styles.ActivePrompt, padding);
                note = "← " + padding[0] + "    → " + padding[1] + "    ↑ " + padding[2] + "    ↓ " + padding[3] + " px";
            }
            else if (item.Page == SettingsPage.Bar || item.Page == SettingsPage.Prompt)
            {
                if (_styles != null) DrawStylePreview(g, frame, t, item.Page == SettingsPage.Prompt, key);
                note = "Em uso   ·   " + CurrentValue(item.Page, t);
            }
            else
            {
                PalettePreset sample = t;
                if (item.Page == SettingsPage.Variant && !home)
                {
                    var preset = _controller.SelectedPreset;
                    if (preset != null) sample = key == "light" ? preset.Dawn ?? preset : preset;
                }
                bool square = item.Page == SettingsPage.Corners ? key == "square" : _squareCorners;
                Bitmap wallpaper;
                if ((item.Page == SettingsPage.Wallpapers || item.Page == SettingsPage.Extract)
                    && t.Id != null && _thumbnailCache.TryGetValue(t.Id, out wallpaper) && wallpaper != null)
                {
                    var saved = g.Save();
                    using (var shape = CreateRoundedRect(frame, S(10))) g.SetClip(shape);
                    g.DrawImage(wallpaper, frame);
                    g.Restore(saved);
                }
                else if (frame.Height > S(100)) DrawMiniDesktopMockup(g, frame, sample, square);
                if (item.Page == SettingsPage.Extract) note = "Gerar uma paleta a partir de uma imagem";
                if (item.Page == SettingsPage.Wallpapers) note = "Escolher um papel de parede para a paleta";
                if (item.Page == SettingsPage.Corners || item.Page == SettingsPage.Variant)
                    note = "Em uso   ·   " + CurrentValue(item.Page, t);
                if (item.Page == SettingsPage.Palettes)
                {
                    Color[] colors = { t.Love, t.Gold, t.Rose, t.Pine, t.Foam, t.Iris };
                    for (int i = 0; i < colors.Length; i++)
                        using (var brush = new SolidBrush(colors[i]))
                            g.FillEllipse(brush, area.Right - (colors.Length - i) * S(20), area.Bottom - S(19), S(13), S(13));
                }
            }
            LabelText(g, note, new Rectangle(area.Left, area.Bottom - S(26), area.Width, S(26)), _fontRowRegular, t.Subtle);
        }
    }
}
