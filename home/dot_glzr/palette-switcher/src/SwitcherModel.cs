using System;
using System.Collections.Generic;
using System.Globalization;
using System.Text;

namespace GlazePaletteSwitcher
{
    public enum SwitcherOutcomeKind
    {
        None,
        SelectionChanged,
        ApplyRequested,
        Close
    }

    public enum SwitcherMode
    {
        Browsing,
        Applying,
        Error
    }

    public sealed class SwitcherOutcome
    {
        public SwitcherOutcomeKind Kind { get; private set; }
        public PalettePreset Preset { get; private set; }

        public SwitcherOutcome(SwitcherOutcomeKind kind, PalettePreset preset)
        {
            Kind = kind;
            Preset = preset;
        }

        public static SwitcherOutcome None() { return new SwitcherOutcome(SwitcherOutcomeKind.None, null); }
        public static SwitcherOutcome SelectionChanged(PalettePreset p) { return new SwitcherOutcome(SwitcherOutcomeKind.SelectionChanged, p); }
        public static SwitcherOutcome ApplyRequested(PalettePreset p) { return new SwitcherOutcome(SwitcherOutcomeKind.ApplyRequested, p); }
        public static SwitcherOutcome Close() { return new SwitcherOutcome(SwitcherOutcomeKind.Close, null); }
    }

    public sealed class SwitcherController
    {
        private readonly List<PalettePreset> _allPresets;
        private readonly List<PalettePreset> _filtered;
        private readonly PalettePreset _activeFallback;
        private string _query = string.Empty;
        private int _selectedIndex;
        private SwitcherMode _mode = SwitcherMode.Browsing;
        private string _statusMessage = string.Empty;
        private string _errorMessage = string.Empty;
        private PalettePreset _applyingPreset;

        public IList<PalettePreset> AllPresets { get { return _allPresets; } }
        public IList<PalettePreset> FilteredPresets { get { return _filtered; } }
        public string Query { get { return _query; } }
        public int SelectedIndex { get { return _selectedIndex; } }
        public SwitcherMode Mode { get { return _mode; } }
        public string StatusMessage { get { return _statusMessage; } }
        public string ErrorMessage { get { return _errorMessage; } }

        public PalettePreset SelectedPreset
        {
            get
            {
                if (_filtered.Count == 0 || _selectedIndex < 0 || _selectedIndex >= _filtered.Count)
                    return null;
                return _filtered[_selectedIndex];
            }
        }

        public PalettePreset VisualThemePreset
        {
            get { return SelectedPreset ?? _activeFallback; }
        }

        public SwitcherController(IList<PalettePreset> presets)
        {
            _allPresets = new List<PalettePreset>();
            if (presets != null)
                _allPresets.AddRange(presets);

            _filtered = new List<PalettePreset>(_allPresets);
            _selectedIndex = 0;

            for (int i = 0; i < _allPresets.Count; i++)
            {
                if (_allPresets[i].IsActive)
                {
                    _activeFallback = _allPresets[i];
                    _selectedIndex = i;
                    break;
                }
            }
            if (_activeFallback == null && _allPresets.Count > 0)
                _activeFallback = _allPresets[0];
        }

        public SwitcherOutcome HandleKey(string keyName)
        {
            if (string.IsNullOrEmpty(keyName))
                return SwitcherOutcome.None();

            if (_mode == SwitcherMode.Applying)
                return SwitcherOutcome.None();

            if (_mode == SwitcherMode.Error)
            {
                if (keyName == "Escape")
                    return SwitcherOutcome.Close();
                if (keyName == "Enter")
                {
                    PalettePreset target = _applyingPreset ?? SelectedPreset;
                    if (target != null)
                        return SwitcherOutcome.ApplyRequested(target);
                }
                // Any navigation key returns to browsing
                if (keyName == "Up" || keyName == "Down" || keyName == "CtrlK" || keyName == "CtrlJ" || keyName == "Tab" || keyName == "ShiftTab")
                {
                    _mode = SwitcherMode.Browsing;
                    _errorMessage = string.Empty;
                }
                else
                {
                    return SwitcherOutcome.None();
                }
            }

            if (keyName == "Escape")
            {
                if (_query.Length > 0)
                {
                    _query = string.Empty;
                    Refilter(null);
                    return SwitcherOutcome.SelectionChanged(SelectedPreset);
                }
                return SwitcherOutcome.Close();
            }

            if (keyName == "Backspace")
            {
                if (_query.Length > 0)
                {
                    _query = _query.Substring(0, _query.Length - 1);
                    Refilter(null);
                    return SwitcherOutcome.SelectionChanged(SelectedPreset);
                }
                return SwitcherOutcome.None();
            }

            if (keyName == "CtrlBackspace")
            {
                if (_query.Length > 0)
                {
                    _query = string.Empty;
                    Refilter(null);
                    return SwitcherOutcome.SelectionChanged(SelectedPreset);
                }
                return SwitcherOutcome.None();
            }

            if (keyName == "Down" || keyName == "CtrlJ" || keyName == "Tab")
            {
                return MoveSelection(+1);
            }

            if (keyName == "Up" || keyName == "CtrlK" || keyName == "ShiftTab")
            {
                return MoveSelection(-1);
            }

            if (keyName == "Enter")
            {
                PalettePreset chosen = SelectedPreset;
                if (chosen == null)
                    return SwitcherOutcome.None();
                return SwitcherOutcome.ApplyRequested(chosen);
            }

            return SwitcherOutcome.None();
        }

        public SwitcherOutcome HandleChar(char ch)
        {
            if (_mode == SwitcherMode.Applying)
                return SwitcherOutcome.None();

            if (char.IsControl(ch))
                return SwitcherOutcome.None();

            if (_mode == SwitcherMode.Error)
            {
                _mode = SwitcherMode.Browsing;
                _errorMessage = string.Empty;
            }

            if (_query.Length >= 64)
                return SwitcherOutcome.None();

            _query += ch;
            Refilter(null);
            return SwitcherOutcome.SelectionChanged(SelectedPreset);
        }

        public SwitcherOutcome SelectIndex(int filteredIndex)
        {
            if (_mode == SwitcherMode.Applying)
                return SwitcherOutcome.None();
            if (filteredIndex < 0 || filteredIndex >= _filtered.Count)
                return SwitcherOutcome.None();
            if (filteredIndex == _selectedIndex && _mode == SwitcherMode.Browsing)
                return SwitcherOutcome.None();

            _mode = SwitcherMode.Browsing;
            _errorMessage = string.Empty;
            _selectedIndex = filteredIndex;
            return SwitcherOutcome.SelectionChanged(SelectedPreset);
        }

        public SwitcherOutcome HandleClick(int filteredIndex)
        {
            if (_mode == SwitcherMode.Applying)
                return SwitcherOutcome.None();
            if (filteredIndex < 0 || filteredIndex >= _filtered.Count)
                return SwitcherOutcome.None();

            _mode = SwitcherMode.Browsing;
            _errorMessage = string.Empty;
            _selectedIndex = filteredIndex;
            return SwitcherOutcome.ApplyRequested(SelectedPreset);
        }

        public void BeginApply(PalettePreset preset)
        {
            if (preset == null)
                return;
            _applyingPreset = preset;
            _mode = SwitcherMode.Applying;
            _errorMessage = string.Empty;
            _statusMessage = "Aplicando " + preset.Name + "...";
        }

        public void CompleteApplySuccess()
        {
            _mode = SwitcherMode.Browsing;
            _statusMessage = string.Empty;
            _errorMessage = string.Empty;
        }

        public void CompleteApplyFailure(string error)
        {
            _mode = SwitcherMode.Error;
            _statusMessage = string.Empty;
            _errorMessage = FormatInlineError(error);
        }

        public static string FormatInlineError(string rawOutput)
        {
            if (string.IsNullOrWhiteSpace(rawOutput))
                return "Falha ao aplicar paleta.";

            string[] lines = rawOutput.Replace("\r\n", "\n").Split('\n');
            string first = null;
            string second = null;
            for (int i = 0; i < lines.Length; i++)
            {
                string t = lines[i].Trim();
                if (string.IsNullOrEmpty(t))
                    continue;
                if (first == null)
                {
                    first = t;
                }
                else
                {
                    second = t;
                    break;
                }
            }

            if (first == null)
                return "Falha ao aplicar paleta.";
            if (second == null)
                return first;

            string header = first.EndsWith(":", StringComparison.Ordinal)
                ? first.Substring(0, first.Length - 1).TrimEnd()
                : first;
            return header + " \u2014 " + second;
        }

        private SwitcherOutcome MoveSelection(int delta)
        {
            if (_filtered.Count == 0)
                return SwitcherOutcome.None();
            int next = (_selectedIndex + delta) % _filtered.Count;
            if (next < 0)
                next += _filtered.Count;
            _selectedIndex = next;
            return SwitcherOutcome.SelectionChanged(SelectedPreset);
        }

        private sealed class ScoredPreset
        {
            public PalettePreset Preset;
            public int Score;
            public int Order;
        }

        private void Refilter(string preferId)
        {
            string prevId = preferId ?? (SelectedPreset != null ? SelectedPreset.Id : null);
            _filtered.Clear();

            string q = NormalizeText(_query.Trim());
            if (q.Length == 0)
            {
                _filtered.AddRange(_allPresets);
            }
            else
            {
                List<ScoredPreset> scored = new List<ScoredPreset>();
                for (int i = 0; i < _allPresets.Count; i++)
                {
                    PalettePreset p = _allPresets[i];
                    int s = ScorePreset(p, q);
                    if (s > 0)
                        scored.Add(new ScoredPreset { Preset = p, Score = s, Order = i });
                }

                scored.Sort(delegate(ScoredPreset a, ScoredPreset b)
                {
                    int cmp = b.Score.CompareTo(a.Score);
                    return cmp != 0 ? cmp : a.Order.CompareTo(b.Order);
                });

                for (int i = 0; i < scored.Count; i++)
                    _filtered.Add(scored[i].Preset);
            }

            if (_filtered.Count == 0)
            {
                _selectedIndex = -1;
                return;
            }

            if (q.Length == 0 && prevId != null)
            {
                for (int i = 0; i < _filtered.Count; i++)
                {
                    if (string.Equals(_filtered[i].Id, prevId, StringComparison.OrdinalIgnoreCase))
                    {
                        _selectedIndex = i;
                        return;
                    }
                }
            }
            _selectedIndex = 0;
        }

        private static int ScorePreset(PalettePreset p, string normalizedQuery)
        {
            int best = 0;
            best = Math.Max(best, ScoreField(NormalizeText(p.Id), normalizedQuery, 30, 20, 10));
            best = Math.Max(best, ScoreField(NormalizeText(p.Name), normalizedQuery, 30, 20, 10));
            best = Math.Max(best, ScoreField(NormalizeText(p.Description), normalizedQuery, 15, 12, 0));
            return best;
        }

        private static int ScoreField(string field, string query, int prefixScore, int substrScore, int subseqScore)
        {
            if (string.IsNullOrEmpty(field))
                return 0;
            if (field.StartsWith(query, StringComparison.Ordinal))
                return prefixScore;
            if (field.IndexOf(query, StringComparison.Ordinal) >= 0)
                return substrScore;
            if (subseqScore > 0 && IsSubsequence(field, query))
                return subseqScore;
            return 0;
        }

        private static bool IsSubsequence(string haystack, string needle)
        {
            int ni = 0;
            for (int hi = 0; hi < haystack.Length && ni < needle.Length; hi++)
            {
                if (haystack[hi] == needle[ni])
                    ni++;
            }
            return ni == needle.Length;
        }

        private static string NormalizeText(string s)
        {
            if (string.IsNullOrEmpty(s))
                return string.Empty;
            string formD = s.ToLowerInvariant().Normalize(NormalizationForm.FormD);
            StringBuilder sb = new StringBuilder(formD.Length);
            for (int i = 0; i < formD.Length; i++)
            {
                UnicodeCategory uc = CharUnicodeInfo.GetUnicodeCategory(formD[i]);
                if (uc != UnicodeCategory.NonSpacingMark)
                    sb.Append(formD[i]);
            }
            return sb.ToString();
        }
    }
}
