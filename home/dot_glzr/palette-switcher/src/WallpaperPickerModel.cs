using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;
using System.Web.Script.Serialization;

namespace GlazePaletteSwitcher
{
    public sealed class WallpaperEntry
    {
        public string DisplayName { get; private set; }
        public string FileName { get; private set; }
        public string FullPath { get; private set; }
        public string Extension { get; private set; }
        public long SizeKb { get; private set; }
        public bool IsActive { get; set; }

        public WallpaperEntry(string displayName, string fileName, string fullPath, string extension, long sizeKb, bool isActive)
        {
            DisplayName = displayName ?? string.Empty;
            FileName = fileName ?? string.Empty;
            FullPath = fullPath ?? string.Empty;
            Extension = extension ?? string.Empty;
            SizeKb = sizeKb;
            IsActive = isActive;
        }
    }

    public sealed class WallpaperPickerController
    {
        private static readonly HashSet<string> AllowedExtensions = new HashSet<string>(StringComparer.OrdinalIgnoreCase)
        {
            ".jpg", ".jpeg", ".png", ".webp", ".bmp"
        };

        private readonly List<WallpaperEntry> _all;
        private readonly List<WallpaperEntry> _filtered;
        private string _query = string.Empty;
        private int _selectedIndex;

        public IList<WallpaperEntry> AllEntries { get { return _all; } }
        public IList<WallpaperEntry> FilteredEntries { get { return _filtered; } }
        public string Query { get { return _query; } }
        public int SelectedIndex { get { return _selectedIndex; } }

        public WallpaperEntry SelectedEntry
        {
            get
            {
                if (_filtered.Count == 0 || _selectedIndex < 0 || _selectedIndex >= _filtered.Count)
                    return null;
                return _filtered[_selectedIndex];
            }
        }

        public WallpaperPickerController(IList<WallpaperEntry> entries)
        {
            _all = new List<WallpaperEntry>();
            if (entries != null)
                _all.AddRange(entries);
            _filtered = new List<WallpaperEntry>(_all);
            _selectedIndex = 0;

            for (int i = 0; i < _all.Count; i++)
            {
                if (_all[i].IsActive)
                {
                    _selectedIndex = i;
                    break;
                }
            }
        }

        public static List<WallpaperEntry> Discover(string wallpapersDir, string activeFilePath)
        {
            List<WallpaperEntry> list = new List<WallpaperEntry>();
            if (string.IsNullOrWhiteSpace(wallpapersDir) || !Directory.Exists(wallpapersDir))
                return list;

            string normActive = NormalizePath(activeFilePath);
            try
            {
                string[] files = Directory.GetFiles(wallpapersDir, "*.*", SearchOption.AllDirectories);
                Array.Sort(files, StringComparer.OrdinalIgnoreCase);
                for (int i = 0; i < files.Length; i++)
                {
                    string f = files[i];
                    string ext = Path.GetExtension(f);
                    if (string.IsNullOrEmpty(ext) || !AllowedExtensions.Contains(ext))
                        continue;

                    string fileName = Path.GetFileName(f);
                    string stem = Path.GetFileNameWithoutExtension(f);
                    string display = FormatDisplayName(stem);
                    long sizeKb = 0;
                    try { sizeKb = Math.Max(1, new FileInfo(f).Length / 1024); } catch { }
                    bool isAct = !string.IsNullOrEmpty(normActive) &&
                                 string.Equals(NormalizePath(f), normActive, StringComparison.OrdinalIgnoreCase);
                    list.Add(new WallpaperEntry(display, fileName, f, ext.TrimStart('.').ToUpperInvariant(), sizeKb, isAct));
                }
            }
            catch
            {
            }

            return list;
        }

        public static string ReadActiveOverridePath(string localWallpapersJson, string activePresetId)
        {
            if (string.IsNullOrWhiteSpace(localWallpapersJson) || string.IsNullOrWhiteSpace(activePresetId) || !File.Exists(localWallpapersJson))
                return null;
            try
            {
                JavaScriptSerializer ser = new JavaScriptSerializer();
                Dictionary<string, object> root = ser.DeserializeObject(File.ReadAllText(localWallpapersJson)) as Dictionary<string, object>;
                if (root == null) return null;
                object entryObj;
                if (!root.TryGetValue(activePresetId, out entryObj)) return null;
                Dictionary<string, object> entry = entryObj as Dictionary<string, object>;
                if (entry == null) return null;
                object fileObj;
                if (entry.TryGetValue("file", out fileObj) && fileObj is string && !string.IsNullOrWhiteSpace((string)fileObj))
                    return (string)fileObj;
            }
            catch
            {
            }
            return null;
        }

        public void MarkActive(string fullPath)
        {
            string norm = NormalizePath(fullPath);
            for (int i = 0; i < _all.Count; i++)
            {
                _all[i].IsActive = !string.IsNullOrEmpty(norm) &&
                                   string.Equals(NormalizePath(_all[i].FullPath), norm, StringComparison.OrdinalIgnoreCase);
            }
        }

        public SwitcherOutcomeKind HandleKey(string keyName)
        {
            if (string.IsNullOrEmpty(keyName))
                return SwitcherOutcomeKind.None;

            if (keyName == "Escape")
            {
                if (_query.Length > 0)
                {
                    _query = string.Empty;
                    Refilter();
                    return SwitcherOutcomeKind.SelectionChanged;
                }
                return SwitcherOutcomeKind.Close;
            }

            if (keyName == "Backspace")
            {
                if (_query.Length > 0)
                {
                    _query = _query.Substring(0, _query.Length - 1);
                    Refilter();
                    return SwitcherOutcomeKind.SelectionChanged;
                }
                return SwitcherOutcomeKind.None;
            }

            if (keyName == "CtrlBackspace")
            {
                if (_query.Length > 0)
                {
                    _query = string.Empty;
                    Refilter();
                    return SwitcherOutcomeKind.SelectionChanged;
                }
                return SwitcherOutcomeKind.None;
            }

            if (keyName == "Down" || keyName == "CtrlJ" || keyName == "Tab")
                return Move(+1);

            if (keyName == "Up" || keyName == "CtrlK" || keyName == "ShiftTab")
                return Move(-1);

            if (keyName == "Enter")
                return SelectedEntry != null ? SwitcherOutcomeKind.ApplyRequested : SwitcherOutcomeKind.None;

            return SwitcherOutcomeKind.None;
        }

        public SwitcherOutcomeKind HandleChar(char ch)
        {
            if (char.IsControl(ch) || _query.Length >= 64)
                return SwitcherOutcomeKind.None;
            _query += ch;
            Refilter();
            return SwitcherOutcomeKind.SelectionChanged;
        }

        public SwitcherOutcomeKind SelectIndex(int index)
        {
            if (index < 0 || index >= _filtered.Count || index == _selectedIndex)
                return SwitcherOutcomeKind.None;
            _selectedIndex = index;
            return SwitcherOutcomeKind.SelectionChanged;
        }

        private SwitcherOutcomeKind Move(int delta)
        {
            if (_filtered.Count == 0)
                return SwitcherOutcomeKind.None;
            int next = (_selectedIndex + delta) % _filtered.Count;
            if (next < 0) next += _filtered.Count;
            _selectedIndex = next;
            return SwitcherOutcomeKind.SelectionChanged;
        }

        private void Refilter()
        {
            _filtered.Clear();
            string q = _query.Trim().ToLowerInvariant();
            if (q.Length == 0)
            {
                _filtered.AddRange(_all);
            }
            else
            {
                for (int i = 0; i < _all.Count; i++)
                {
                    WallpaperEntry e = _all[i];
                    if (e.DisplayName.ToLowerInvariant().IndexOf(q, StringComparison.Ordinal) >= 0 ||
                        e.FileName.ToLowerInvariant().IndexOf(q, StringComparison.Ordinal) >= 0)
                    {
                        _filtered.Add(e);
                    }
                }
            }
            _selectedIndex = _filtered.Count > 0 ? 0 : -1;
        }

        private static string FormatDisplayName(string stem)
        {
            if (string.IsNullOrWhiteSpace(stem))
                return "Wallpaper";
            string[] parts = stem.Replace('_', '-').Split(new[] { '-' }, StringSplitOptions.RemoveEmptyEntries);
            StringBuilder sb = new StringBuilder();
            for (int i = 0; i < parts.Length; i++)
            {
                if (i > 0) sb.Append(' ');
                string w = parts[i];
                sb.Append(char.ToUpperInvariant(w[0]));
                if (w.Length > 1) sb.Append(w.Substring(1));
            }
            return sb.ToString();
        }

        private static string NormalizePath(string path)
        {
            if (string.IsNullOrWhiteSpace(path))
                return string.Empty;
            try { return Path.GetFullPath(path.Trim()); }
            catch { return path.Trim(); }
        }
    }
}
