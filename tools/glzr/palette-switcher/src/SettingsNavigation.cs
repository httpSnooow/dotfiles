using System;
using System.Collections.Generic;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace GlazePaletteSwitcher
{
    internal sealed partial class SwitcherForm
    {
        private readonly SettingsMenu _menu = new SettingsMenu();
        private SettingsStyles _styles;
        private TerminalPadding _padding = TerminalPadding.Load(TerminalPadding.StatePath);
        private TerminalPadding _draft;
        private readonly Dictionary<string, string> _sides = new Dictionary<string, string> {
            { "left", "Esquerda" }, { "right", "Direita" }, { "top", "Superior" }, { "bottom", "Inferior" }
        };
        private bool _activeLight;
        private bool _loadingStyles, _savingStyle, _searching;

        private bool InMenu
        {
            get
            {
                return _menu.Page != SettingsPage.Palettes && _menu.Page != SettingsPage.Wallpapers
                    && _menu.Page != SettingsPage.Extract;
            }
        }

        private bool Busy
        {
            get { return _savingStyle || _applyingCorners || _applyingWallpaper || _controller.Mode == SwitcherMode.Applying; }
        }

        private void OpenPage(SettingsPage page)
        {
            _hoveredIndex = -1;
            _scrollOffset = 0;
            _searching = false;
            _cornerStatusText = null;
            _cornerStatusIsError = false;
            _cornerNoticeTicks = 0;
            _wallpaperMode = false;
            Cursor = Cursors.Default;
            if (page == SettingsPage.Home)
            {
                _borderClient.CancelPending();
                _borderClient.RestoreIfDirty();
                _controller = new SwitcherController(_controller.AllPresets);
                _lightVariant = _activeLight;
                _menu.Home();
            }
            else if (page == SettingsPage.Focus)
                _menu.Open(page, FocusEditor.Choices(), _focus.PresetKey);
            else if (page == SettingsPage.EditFocus)
            {
                _focusDraft = _focus.Copy();
                _menu.Open(page, FocusEditor.Fields, "marker");
            }
            else if (page == SettingsPage.Padding)
                _menu.Open(page, TerminalPadding.Choices, _padding.Key);
            else if (page == SettingsPage.EditPadding)
            {
                _draft = _padding;
                _menu.Open(page, _sides, "left");
            }
            else if (page == SettingsPage.Bar || page == SettingsPage.Prompt)
            {
                bool prompt = page == SettingsPage.Prompt;
                if (_styles == null)
                    _menu.Open(page, null, null);
                else
                    _menu.Open(page, prompt ? _styles.Prompts : _styles.Bars,
                        prompt ? _styles.ActivePrompt : _styles.ActiveBar);
            }
            else if (page == SettingsPage.Corners || page == SettingsPage.Variant)
            {
                bool corners = page == SettingsPage.Corners;
                var choices = corners
                    ? new Dictionary<string, string> { { "rounded", "Arredondados" }, { "square", "Quadrados" } }
                    : new Dictionary<string, string> { { "dark", "Escuro" }, { "light", "Claro (Dawn)" } };
                if (!corners && (_controller.SelectedPreset == null || _controller.SelectedPreset.Dawn == null))
                    choices.Remove("light");
                _menu.Open(page, choices, ActiveKey(page));
            }
            else
            {
                _menu.Open(page, null, null);
                if (page == SettingsPage.Wallpapers || page == SettingsPage.Extract)
                    ToggleWallpaperMode();
                else
                    EnsureRowVisible(_controller.SelectedIndex);
            }
            if ((_menu.Page == SettingsPage.Home || IsStylePage) && _styles == null && !_loadingStyles) LoadStyles();
            Invalidate();
        }

        private string ActiveKey(SettingsPage page)
        {
            if (page == SettingsPage.Focus) return _focus.PresetKey;
            if (page == SettingsPage.Padding) return _padding.Key;
            if (page == SettingsPage.Corners) return _squareCorners ? "square" : "rounded";
            if (page == SettingsPage.Variant) return _activeLight ? "light" : "dark";
            if (_styles == null) return null;
            return page == SettingsPage.Prompt ? _styles.ActivePrompt : _styles.ActiveBar;
        }

        private async void LoadStyles()
        {
            _loadingStyles = true;
            try
            {
                _styles = await Task.Run(() => SettingsStyles.Load(FindPythonExe(), _repoRoot));
                if (!IsDisposed && !_closing && IsStylePage)
                {
                    string query = _menu.Query;
                    bool searching = _searching;
                    OpenPage(_menu.Page);
                    if (query.Length > 0) _menu.Filter(query);
                    _searching = searching;
                }
            }
            catch (Exception ex) { _log("Style catalog: " + ex.GetType().Name); }
            finally
            {
                _loadingStyles = false;
                if (!IsDisposed && !_closing) Invalidate();
            }
        }

        private bool IsStylePage { get { return _menu.Page == SettingsPage.Bar || _menu.Page == SettingsPage.Prompt; } }

        private async void ApplyStyle(SettingsItem item)
        {
            _savingStyle = true;
            _cornerStatusText = "Aplicando " + item.Label + "...";
            _cornerNoticeTicks = 0;
            _cornerStatusIsError = false;
            Invalidate();
            try
            {
                if (!_options.DryRun)
                    await Task.Run(() => _styles.Apply(FindPythonExe(), _repoRoot, item.Page == SettingsPage.Prompt, item.Key));
                _cornerStatusText = _options.DryRun ? "Simulação" : item.Label + " aplicado";
            }
            catch (Exception ex)
            {
                _log("Style apply: " + ex.GetType().Name);
                _cornerStatusText = "Falha ao aplicar. Enter para tentar novamente.";
                _cornerStatusIsError = true;
            }
            finally
            {
                _savingStyle = false;
                _cornerNoticeTicks = 6;
                if (!IsDisposed && !_closing) Invalidate();
            }
        }

        private void ApplyPadding(TerminalPadding value)
        {
            try
            {
                if (!_options.DryRun)
                {
                    value.Save(TerminalPadding.StatePath);
                    _padding = value;
                }
                OpenPage(SettingsPage.Padding);
                _cornerStatusText = _options.DryRun ? "Simulação" : "Espaçamento salvo";
            }
            catch (Exception ex)
            {
                _log("Padding: " + ex.GetType().Name);
                _cornerStatusText = "Falha ao salvar. Enter para repetir.";
                _cornerStatusIsError = true;
            }
            _cornerNoticeTicks = 6;
        }

        private void ChooseSetting()
        {
            SettingsItem item = _menu.Selected;
            if (item == null)
            {
                if (IsStylePage && _styles == null && !_loadingStyles) LoadStyles();
                return;
            }
            if (_menu.Page == SettingsPage.Home) OpenPage(item.Page);
            else if (item.Page == SettingsPage.Focus)
            {
                if (item.Key == "exceptions") OpenFocusExceptions();
                else if (item.Key == "custom") OpenPage(SettingsPage.EditFocus);
                else ApplyFocus(GlazeInactiveDim.FocusOptions.Preset(item.Key));
            }
            else if (item.Page == SettingsPage.EditFocus) ApplyFocus(_focusDraft);
            else if (item.Page == SettingsPage.EditPadding) ApplyPadding(_draft);
            else if (item.Page == SettingsPage.Padding)
            {
                if (item.Key == "custom") OpenPage(SettingsPage.EditPadding);
                else ApplyPadding(TerminalPadding.Preset(item.Key));
            }
            else if (item.Key == ActiveKey(item.Page)) OpenPage(SettingsPage.Home);
            else if (item.Page == SettingsPage.Corners) ToggleCornersAsync();
            else if (item.Page == SettingsPage.Variant)
            {
                if (_controller.SelectedPreset == null || !_controller.SelectedPreset.IsActive)
                {
                    _cornerStatusText = "Selecione uma paleta antes de alterar o modo.";
                    _cornerStatusIsError = true;
                    _cornerNoticeTicks = 6;
                    return;
                }
                _lightVariant = item.Key == "light";
                StartApplyAsync(_controller.SelectedPreset);
            }
            else ApplyStyle(item);
        }

        private void GoBack()
        {
            if (_menu.Page == SettingsPage.EditFocus)
                OpenPage(SettingsPage.Focus);
            else if (_menu.Page == SettingsPage.EditPadding)
                OpenPage(SettingsPage.Padding);
            else if (_wallpaperMode && _menu.Page == SettingsPage.Palettes)
                ToggleWallpaperMode();
            else if (_menu.Page == SettingsPage.Home || _menu.Page == _options.Page)
                CloseSafely();
            else OpenPage(SettingsPage.Home);
        }

        private string CurrentQuery
        {
            get { return InMenu ? _menu.Query : (_wallpaperMode ? _wallpaperController.Query : _controller.Query); }
        }

        private bool MenuKey(Keys key)
        {
            if (Busy) return true;
            if (_menu.Page == SettingsPage.EditFocus || _menu.Page == SettingsPage.EditPadding)
            {
                Keys direction = key & Keys.KeyCode;
                if (direction == Keys.Left || direction == Keys.Right)
                {
                    int step = (key & Keys.Shift) != 0 ? 4 : 1;
                    if (direction == Keys.Left) step = -step;
                    if (_menu.Page == SettingsPage.EditFocus)
                        FocusEditor.Adjust(_focusDraft, _menu.Selected.Key, step);
                    else _draft = _draft.Adjust(_menu.Index, step);
                    Invalidate();
                    return true;
                }
            }
            string query = CurrentQuery;
            if (key == Keys.Escape || (key == Keys.Back && query.Length == 0))
            {
                if (query.Length == 0 && !_searching) GoBack();
                else
                {
                    _searching = false;
                    if (query.Length == 0) { Invalidate(); return true; }
                    if (InMenu) _menu.Filter("");
                    else if (_wallpaperMode) HandleWallpaperOutcome(_wallpaperController.HandleKey("Escape"));
                    else HandleOutcome(_controller.HandleKey("Escape"));
                    Invalidate();
                }
                return true;
            }
            string command = MapKeyData(key);
            if (!InMenu)
            {
                if (key != Keys.Up && key != Keys.Down) return false;
                if (_wallpaperMode) HandleWallpaperOutcome(_wallpaperController.HandleKey(command));
                else HandleOutcome(_controller.HandleKey(command));
                return true;
            }
            switch (command)
            {
                case "Enter": ChooseSetting(); break;
                case "Down": case "CtrlJ": case "Tab": _menu.Move(1); break;
                case "Up": case "CtrlK": case "ShiftTab": _menu.Move(-1); break;
                case "Backspace": _menu.Filter(query.Substring(0, query.Length - 1)); break;
                case "CtrlBackspace": _menu.Filter(""); break;
                default: return false;
            }
            Invalidate();
            return true;
        }
    }
}
