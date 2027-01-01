using System;
using System.Collections.Generic;
using System.Globalization;

namespace GlazePaletteSwitcher
{
    internal enum SettingsPage { Home, Palettes, Wallpapers, Extract, Variant, Corners, Bar, Prompt, Padding, EditPadding, Focus, EditFocus }

    internal sealed class SettingsItem
    {
        public readonly SettingsPage Page;
        public readonly string Label, Group, Key;

        public SettingsItem(SettingsPage page, string label, string group, string key)
        {
            Page = page;
            Label = label;
            Group = group;
            Key = key;
        }
    }

    internal sealed class SettingsMenu
    {
        private readonly List<SettingsItem> home = new List<SettingsItem> {
            new SettingsItem(SettingsPage.Palettes, "Paletas", "Aparência", "colors temas"),
            new SettingsItem(SettingsPage.Wallpapers, "Wallpapers", "Aparência", "papel de parede"),
            new SettingsItem(SettingsPage.Extract, "Paleta dinâmica", "Aparência", "extrair wallpaper OKLCH"),
            new SettingsItem(SettingsPage.Variant, "Modo de aparência", "Aparência", "dark light dawn claro escuro"),
            new SettingsItem(SettingsPage.Corners, "Cantos", "Aparência", "corners bordas"),
            new SettingsItem(SettingsPage.Focus, "Indicador de foco", "Aparência", "focus pill dot pulse dim"),
            new SettingsItem(SettingsPage.Bar, "Status Bar", "Desktop", "YASB barra"),
            new SettingsItem(SettingsPage.Prompt, "Starprompt", "Terminal", "Starship prompt"),
            new SettingsItem(SettingsPage.Padding, "Espaçamento", "Terminal", "WezTerm padding margem margens")
        };
        private List<SettingsItem> source;
        public List<SettingsItem> Items { get; private set; }
        public int Index { get; private set; }
        public string Query { get; private set; }
        public SettingsPage Page { get; private set; }
        public SettingsItem Selected { get { return Items.Count == 0 ? null : Items[Index]; } }

        public SettingsMenu() { Home(); }

        public void Home()
        {
            SettingsPage previous = Page;
            Page = SettingsPage.Home;
            source = home;
            Filter("");
            Index = Math.Max(0, Items.FindIndex(i => i.Page == previous));
        }

        public void Open(SettingsPage page, IDictionary<string, string> choices, string active)
        {
            Page = page;
            source = new List<SettingsItem>();
            if (choices != null)
                foreach (var choice in choices)
                    source.Add(new SettingsItem(page, choice.Value, "", choice.Key));
            Filter("");
            Index = Math.Max(0, Items.FindIndex(i => i.Key == active));
        }

        public void Filter(string query)
        {
            Query = query;
            Items = source.FindAll(i => CultureInfo.InvariantCulture.CompareInfo.IndexOf(
                i.Label + " " + i.Group + " " + i.Key, query,
                CompareOptions.IgnoreCase | CompareOptions.IgnoreNonSpace) >= 0);
            Index = 0;
        }

        public void Move(int delta)
        {
            if (Items.Count > 0)
                Index = ((Index + delta) % Items.Count + Items.Count) % Items.Count;
        }
    }
}
