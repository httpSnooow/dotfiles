using System;
using System.Drawing;

namespace GlazeControlCenter
{
    public enum ToggleId
    {
        Dnd = 0,
        DeepWork = 1,
        Caffeine = 2,
        NightLight = 3,
        Appearance = 4,
        Corners = 5
    }

    public enum SliderId
    {
        Volume = 0,
        Brightness = 1,
        NightLight = 2
    }

    public enum FocusZoneKind
    {
        Toggle = 0,
        Slider = 1,
        MediaControl = 2,
        HeaderAction = 3
    }

    public struct FocusTarget
    {
        public FocusZoneKind Kind;
        public int Index;

        public FocusTarget(FocusZoneKind kind, int index)
        {
            Kind = kind;
            Index = index;
        }

        public bool EqualsTarget(FocusTarget other)
        {
            return Kind == other.Kind && Index == other.Index;
        }
    }

    public sealed class ControlCenterLayout
    {
        public const int LogicalWidth = 400;
        public const int LogicalHeight = 544;
        public const int OuterPad = 16;
        public const int Gap = 8;

        public Rectangle HeaderRect;
        public Rectangle[] HeaderButtons = new Rectangle[3];
        public Rectangle[] ToggleRects = new Rectangle[6];
        public Rectangle SlidersCardRect;
        public Rectangle[] SliderRowRects = new Rectangle[3];
        public Rectangle[] SliderTrackRects = new Rectangle[3];
        public Rectangle[] SliderIconRects = new Rectangle[3];
        public Rectangle MediaCardRect;
        public Rectangle AlbumArtRect;
        public Rectangle MediaProgressRect;
        public Rectangle[] MediaButtons = new Rectangle[3];
        public Rectangle FooterRect;

        public static ControlCenterLayout Compute(int width, int height, float scale)
        {
            ControlCenterLayout l = new ControlCenterLayout();
            Func<int, int> s = v => (int)Math.Round(v * scale);

            int pad = s(OuterPad);
            int gap = s(Gap);
            int innerW = width - pad * 2;
            int y = pad;

            // Header (40px)
            int headerH = s(40);
            l.HeaderRect = new Rectangle(pad, y, innerW, headerH);
            int btnSize = s(32);
            int btnGap = s(6);
            int btnY = y + (headerH - btnSize) / 2;
            for (int i = 0; i < 3; i++)
            {
                int bx = pad + innerW - btnSize - (2 - i) * (btnSize + btnGap);
                l.HeaderButtons[i] = new Rectangle(bx, btnY, btnSize, btnSize);
            }
            y += headerH + s(12);

            // Bento Quick Toggles Grid (2 rows x 3 cols, 64px tall each)
            int tileW = (innerW - gap * 2) / 3;
            int tileH = s(64);
            for (int i = 0; i < 6; i++)
            {
                int row = i / 3;
                int col = i % 3;
                int tx = pad + col * (tileW + gap);
                int ty = y + row * (tileH + gap);
                int tw = (col == 2) ? (pad + innerW - tx) : tileW;
                l.ToggleRects[i] = new Rectangle(tx, ty, tw, tileH);
            }
            y += tileH * 2 + gap + s(12);

            // Sliders Bento Card (3 rows x 40px + padding)
            int cardPad = s(12);
            int sliderRowH = s(36);
            int sliderGap = s(10);
            int slidersH = cardPad * 2 + sliderRowH * 3 + sliderGap * 2;
            l.SlidersCardRect = new Rectangle(pad, y, innerW, slidersH);
            for (int i = 0; i < 3; i++)
            {
                int ry = y + cardPad + i * (sliderRowH + sliderGap);
                int rx = pad + cardPad;
                int rw = innerW - cardPad * 2;
                l.SliderRowRects[i] = new Rectangle(rx, ry, rw, sliderRowH);
                int iconW = s(32);
                l.SliderIconRects[i] = new Rectangle(rx, ry + s(2), iconW, sliderRowH - s(4));
                int valW = s(50);
                int trackX = rx + iconW + s(8);
                int trackW = Math.Max(s(80), rw - iconW - valW - s(16));
                l.SliderTrackRects[i] = new Rectangle(trackX, ry + s(4), trackW, sliderRowH - s(8));
            }
            y += slidersH + s(12);

            // Now Playing Hero Card (120px)
            int mediaH = s(120);
            l.MediaCardRect = new Rectangle(pad, y, innerW, mediaH);
            int artPad = s(14);
            int artSize = mediaH - artPad * 2;
            l.AlbumArtRect = new Rectangle(pad + artPad, y + artPad, artSize, artSize);

            int infoX = l.AlbumArtRect.Right + s(14);
            int infoW = l.MediaCardRect.Right - infoX - artPad;
            l.MediaProgressRect = new Rectangle(infoX, y + s(66), infoW, s(4));

            int mBtnSize = s(30);
            int mBtnGap = s(8);
            int mBtnY = y + mediaH - artPad - mBtnSize;
            for (int i = 0; i < 3; i++)
            {
                l.MediaButtons[i] = new Rectangle(infoX + i * (mBtnSize + mBtnGap), mBtnY, mBtnSize, mBtnSize);
            }
            y += mediaH + s(10);

            // Footer
            l.FooterRect = new Rectangle(pad, y, innerW, Math.Max(s(20), height - y - s(8)));
            return l;
        }
    }

    public sealed class ControlCenterModel
    {
        public const int MinKelvin = 2700;
        public const int MaxKelvin = 6500;

        public int VolumePercent { get; set; }
        public bool VolumeMuted { get; set; }
        public int BrightnessPercent { get; set; }
        public bool BrightnessLoading { get; set; }
        public bool BrightnessAvailable { get; set; }
        public bool NightLightEnabled { get; set; }
        public int NightLightKelvin { get; set; }
        public bool DndEnabled { get; set; }
        public bool DeepWorkActive { get; set; }
        public string DeepWorkBadge { get; set; }
        public bool CaffeineActive { get; set; }
        public bool IsLight { get; set; }
        public bool IsSquare { get; set; }
        public bool AppearanceBusy { get; set; }
        public bool CornersBusy { get; set; }

        public bool MediaLoading { get; set; }
        public bool HasMedia { get; set; }
        public bool MediaPlaying { get; set; }
        public string MediaTitle { get; set; }
        public string MediaArtist { get; set; }
        public string MediaSource { get; set; }
        public double MediaPositionSec { get; set; }
        public double MediaDurationSec { get; set; }

        public FocusTarget Focus { get; set; }
        public bool KeyboardFocusVisible { get; set; }

        public ControlCenterModel()
        {
            VolumePercent = 50;
            BrightnessPercent = 70;
            BrightnessLoading = true;
            BrightnessAvailable = false;
            NightLightKelvin = 4200;
            DeepWorkBadge = string.Empty;
            MediaLoading = true;
            MediaTitle = string.Empty;
            MediaArtist = string.Empty;
            MediaSource = string.Empty;
            Focus = new FocusTarget(FocusZoneKind.Toggle, 0);
        }

        internal int? SliderStep(SliderId id, int direction)
        {
            if (id == SliderId.Volume)
                return ClampPercent(VolumePercent + direction * 4);
            if (id == SliderId.Brightness && BrightnessAvailable)
                return ClampPercent(BrightnessPercent + direction * 5);
            if (id == SliderId.NightLight)
            {
                int current = NightLightEnabled ? NightLightKelvin : MaxKelvin;
                return ClampKelvin(current - direction * 300);
            }
            return null;
        }

        internal int? SliderValueAt(SliderId id, Rectangle track, int mouseX)
        {
            double ratio = (double)(mouseX - track.Left) / Math.Max(1, track.Width);
            ratio = Math.Max(0.0, Math.Min(1.0, ratio));
            if (id == SliderId.Volume || (id == SliderId.Brightness && BrightnessAvailable))
                return (int)Math.Round(ratio * 100.0);
            if (id == SliderId.NightLight)
                return RatioToKelvin(ratio);
            return null;
        }

        public static int ClampPercent(int value)
        {
            if (value < 0) return 0;
            if (value > 100) return 100;
            return value;
        }

        public static int ClampKelvin(int kelvin)
        {
            if (kelvin < MinKelvin) return MinKelvin;
            if (kelvin > MaxKelvin) return MaxKelvin;
            return kelvin;
        }

        public static double NightLightSliderRatio(bool enabled, int kelvin)
        {
            int effective = enabled ? ClampKelvin(kelvin) : MaxKelvin;
            double ratio = (double)(MaxKelvin - effective) / (double)(MaxKelvin - MinKelvin);
            if (ratio < 0.0) return 0.0;
            if (ratio > 1.0) return 1.0;
            return ratio;
        }

        public static int RatioToKelvin(double ratio)
        {
            double r = ratio < 0.0 ? 0.0 : (ratio > 1.0 ? 1.0 : ratio);
            int raw = (int)Math.Round(MaxKelvin - r * (MaxKelvin - MinKelvin));
            // Snap to clean 100K steps
            int snapped = (int)(Math.Round(raw / 100.0) * 100);
            return ClampKelvin(snapped);
        }

        public static string FormatTimeSpan(double totalSeconds)
        {
            if (double.IsNaN(totalSeconds) || double.IsInfinity(totalSeconds) || totalSeconds < 0)
                return "0:00";
            int secs = (int)Math.Floor(totalSeconds);
            int m = secs / 60;
            int s = secs % 60;
            return m.ToString() + ":" + s.ToString("00");
        }

        public string GetToggleTitle(ToggleId id)
        {
            switch (id)
            {
                case ToggleId.Dnd: return "DND";
                case ToggleId.DeepWork: return "Deep Work";
                case ToggleId.Caffeine: return "Caffeine";
                case ToggleId.NightLight: return "Night Light";
                case ToggleId.Appearance: return "Aparência";
                case ToggleId.Corners: return "Cantos";
                default: return string.Empty;
            }
        }

        public string GetToggleSubtitle(ToggleId id)
        {
            switch (id)
            {
                case ToggleId.Dnd: return DndEnabled ? "Ativo" : "Livre";
                case ToggleId.DeepWork:
                    if (!DeepWorkActive) return "Inativo";
                    return string.IsNullOrEmpty(DeepWorkBadge) ? "Foco ON" : DeepWorkBadge;
                case ToggleId.Caffeine: return CaffeineActive ? "Awake" : "Normal";
                case ToggleId.NightLight: return NightLightEnabled ? (ClampKelvin(NightLightKelvin) + "K") : "6500K";
                case ToggleId.Appearance: return AppearanceBusy ? "Aplicando…" : (IsLight ? "Light" : "Dark");
                case ToggleId.Corners: return CornersBusy ? "Aplicando…" : (IsSquare ? "Square" : "Rounded");
                default: return string.Empty;
            }
        }

        public bool IsToggleActive(ToggleId id)
        {
            switch (id)
            {
                case ToggleId.Dnd: return DndEnabled;
                case ToggleId.DeepWork: return DeepWorkActive;
                case ToggleId.Caffeine: return CaffeineActive;
                case ToggleId.NightLight: return NightLightEnabled;
                case ToggleId.Appearance: return IsLight;
                case ToggleId.Corners: return IsSquare;
                default: return false;
            }
        }

        private static readonly FocusTarget[] TabOrder = new[]
        {
            new FocusTarget(FocusZoneKind.Toggle, 0),
            new FocusTarget(FocusZoneKind.Toggle, 1),
            new FocusTarget(FocusZoneKind.Toggle, 2),
            new FocusTarget(FocusZoneKind.Toggle, 3),
            new FocusTarget(FocusZoneKind.Toggle, 4),
            new FocusTarget(FocusZoneKind.Toggle, 5),
            new FocusTarget(FocusZoneKind.Slider, 0),
            new FocusTarget(FocusZoneKind.Slider, 1),
            new FocusTarget(FocusZoneKind.Slider, 2),
            new FocusTarget(FocusZoneKind.MediaControl, 0),
            new FocusTarget(FocusZoneKind.MediaControl, 1),
            new FocusTarget(FocusZoneKind.MediaControl, 2),
            new FocusTarget(FocusZoneKind.HeaderAction, 0),
            new FocusTarget(FocusZoneKind.HeaderAction, 1),
            new FocusTarget(FocusZoneKind.HeaderAction, 2)
        };

        public void MoveFocusStep(int delta)
        {
            KeyboardFocusVisible = true;
            int idx = 0;
            for (int i = 0; i < TabOrder.Length; i++)
            {
                if (TabOrder[i].EqualsTarget(Focus))
                {
                    idx = i;
                    break;
                }
            }
            int next = (idx + delta) % TabOrder.Length;
            if (next < 0) next += TabOrder.Length;
            Focus = TabOrder[next];
        }

        public void MoveFocusVertical(int dir)
        {
            KeyboardFocusVisible = true;
            if (Focus.Kind == FocusZoneKind.Toggle)
            {
                int row = Focus.Index / 3;
                int col = Focus.Index % 3;
                if (dir > 0)
                {
                    if (row == 0) Focus = new FocusTarget(FocusZoneKind.Toggle, 3 + col);
                    else Focus = new FocusTarget(FocusZoneKind.Slider, 0);
                }
                else
                {
                    if (row == 1) Focus = new FocusTarget(FocusZoneKind.Toggle, col);
                    else Focus = new FocusTarget(FocusZoneKind.HeaderAction, col);
                }
                return;
            }
            if (Focus.Kind == FocusZoneKind.Slider)
            {
                int next = Focus.Index + dir;
                if (next < 0) Focus = new FocusTarget(FocusZoneKind.Toggle, 3);
                else if (next > 2) Focus = new FocusTarget(FocusZoneKind.MediaControl, 1);
                else Focus = new FocusTarget(FocusZoneKind.Slider, next);
                return;
            }
            if (Focus.Kind == FocusZoneKind.MediaControl)
            {
                if (dir < 0) Focus = new FocusTarget(FocusZoneKind.Slider, 2);
                else Focus = new FocusTarget(FocusZoneKind.HeaderAction, Math.Min(2, Focus.Index));
                return;
            }
            if (Focus.Kind == FocusZoneKind.HeaderAction)
            {
                if (dir > 0) Focus = new FocusTarget(FocusZoneKind.Toggle, Math.Min(2, Focus.Index));
                else Focus = new FocusTarget(FocusZoneKind.MediaControl, Math.Min(2, Focus.Index));
            }
        }
    }
}
