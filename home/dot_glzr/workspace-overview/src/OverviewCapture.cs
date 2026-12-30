using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading.Tasks;
using Microsoft.Win32;

namespace GlazeWorkspaceOverview
{
    internal sealed class WallpaperAssets : IDisposable
    {
        public string SourcePath { get; private set; }
        public DateTime SourceWriteUtc { get; private set; }
        public int BaseArgb { get; private set; }
        public bool IsSolid { get; private set; }
        public Bitmap Backdrop { get; private set; }
        public Bitmap Mini { get; private set; }

        public WallpaperAssets(string srcPath, DateTime writeUtc, int baseArgb, bool isSolid, Bitmap backdrop, Bitmap mini)
        {
            SourcePath = srcPath ?? string.Empty;
            SourceWriteUtc = writeUtc;
            BaseArgb = baseArgb;
            IsSolid = isSolid;
            Backdrop = backdrop;
            Mini = mini;
        }

        public void Dispose()
        {
            if (Backdrop != null) { Backdrop.Dispose(); Backdrop = null; }
            if (Mini != null) { Mini.Dispose(); Mini = null; }
        }
    }

    internal static class OverviewCapture
    {
        private const uint SPI_GETDESKWALLPAPER = 0x0073;
        private const uint PW_RENDERFULLCONTENT = 0x00000002;
        private const uint WM_GETICON = 0x007F;
        private const int ICON_SMALL = 0;
        private const int ICON_BIG = 1;
        private const int ICON_SMALL2 = 2;
        private const int GCLP_HICON = -14;
        private const int GCLP_HICONSM = -34;
        private const uint SMTO_ABORTIFHUNG = 0x0002;
        private const int DWMWA_EXTENDED_FRAME_BOUNDS = 9;

        [StructLayout(LayoutKind.Sequential)]
        private struct RECT { public int Left, Top, Right, Bottom; }

        [DllImport("user32.dll", CharSet = CharSet.Unicode)]
        private static extern bool SystemParametersInfo(uint uiAction, uint uiParam, StringBuilder pvParam, uint fWinIni);

        [DllImport("user32.dll")]
        private static extern bool IsWindow(IntPtr hWnd);

        [DllImport("user32.dll")]
        private static extern bool GetWindowRect(IntPtr hWnd, out RECT lpRect);

        [DllImport("dwmapi.dll")]
        private static extern int DwmGetWindowAttribute(IntPtr hwnd, int attr, out RECT pvAttribute, int cbAttribute);

        [DllImport("user32.dll")]
        private static extern bool PrintWindow(IntPtr hwnd, IntPtr hdcBlt, uint nFlags);

        [DllImport("user32.dll", SetLastError = true)]
        private static extern IntPtr SendMessageTimeout(IntPtr hWnd, uint msg, IntPtr wParam, IntPtr lParam, uint fuFlags, uint uTimeout, out IntPtr lpdwResult);

        [DllImport("user32.dll", EntryPoint = "GetClassLongPtrW")]
        private static extern IntPtr GetClassLongPtr64(IntPtr hWnd, int nIndex);

        [DllImport("user32.dll", EntryPoint = "GetClassLongW")]
        private static extern IntPtr GetClassLong32(IntPtr hWnd, int nIndex);

        [DllImport("user32.dll")]
        private static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint lpdwProcessId);

        [DllImport("kernel32.dll", SetLastError = true)]
        private static extern IntPtr OpenProcess(uint dwDesiredAccess, bool bInheritHandle, uint dwProcessId);

        [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        private static extern bool QueryFullProcessImageName(IntPtr hProcess, int dwFlags, StringBuilder lpExeName, ref int lpdwSize);

        [DllImport("kernel32.dll", SetLastError = true)]
        private static extern bool CloseHandle(IntPtr hObject);

        private const uint PROCESS_QUERY_LIMITED_INFORMATION = 0x1000;

        public static string GetThumbCacheDir()
        {
            return Path.Combine(
                Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                "chezmoi-theme-sync",
                "ws-thumbs");
        }

        public static string GetActiveWallpaperPath()
        {
            try
            {
                StringBuilder sb = new StringBuilder(512);
                if (SystemParametersInfo(SPI_GETDESKWALLPAPER, (uint)sb.Capacity, sb, 0))
                {
                    string p = sb.ToString().Trim();
                    if (!string.IsNullOrEmpty(p) && File.Exists(p)) return p;
                }
            }
            catch { }

            try
            {
                using (RegistryKey k = Registry.CurrentUser.OpenSubKey(@"Control Panel\Desktop"))
                {
                    if (k != null)
                    {
                        string p = Convert.ToString(k.GetValue("WallPaper") ?? string.Empty).Trim();
                        if (!string.IsNullOrEmpty(p) && File.Exists(p)) return p;
                    }
                }
            }
            catch { }

            return string.Empty;
        }

        public static WallpaperAssets LoadOrRefreshWallpaper(WallpaperAssets current, OverviewTheme theme)
        {
            string wpPath = GetActiveWallpaperPath();
            DateTime writeUtc = DateTime.MinValue;
            if (!string.IsNullOrEmpty(wpPath))
            {
                try { writeUtc = File.GetLastWriteTimeUtc(wpPath); } catch { }
            }

            int baseArgb = theme != null ? theme.Base.ToArgb() : Color.FromArgb(18, 18, 28).ToArgb();
            bool isSolid = theme != null && theme.IsSolid;

            if (current != null &&
                string.Equals(current.SourcePath, wpPath, StringComparison.OrdinalIgnoreCase) &&
                current.SourceWriteUtc == writeUtc &&
                current.BaseArgb == baseArgb &&
                current.IsSolid == isSolid)
            {
                return current;
            }

            Bitmap mini = null;
            Bitmap backdrop = null;
            if (!string.IsNullOrEmpty(wpPath) && File.Exists(wpPath))
            {
                try
                {
                    byte[] bytes = File.ReadAllBytes(wpPath);
                    using (MemoryStream ms = new MemoryStream(bytes))
                    using (Image img = Image.FromStream(ms))
                    {
                        int mw = 640;
                        int mh = Math.Max(200, (int)Math.Round(mw * ((double)img.Height / Math.Max(1, img.Width))));
                        mini = new Bitmap(mw, mh, PixelFormat.Format24bppRgb);
                        using (Graphics g = Graphics.FromImage(mini))
                        {
                            g.InterpolationMode = InterpolationMode.HighQualityBilinear;
                            g.DrawImage(img, 0, 0, mw, mh);
                        }

                        if (!isSolid)
                        {
                            // Smooth downscale -> blur -> tint scrim for lush hyprexpo backdrop with zero ghosting
                            int bw = 480;
                            int bh = Math.Max(180, (int)Math.Round(bw * ((double)img.Height / Math.Max(1, img.Width))));
                            Bitmap blurred = new Bitmap(bw, bh, PixelFormat.Format24bppRgb);
                            using (Graphics g = Graphics.FromImage(blurred))
                            {
                                g.InterpolationMode = InterpolationMode.HighQualityBilinear;
                                g.DrawImage(img, 0, 0, bw, bh);
                            }
                            FastBoxBlur24(blurred, 8);
                            FastBoxBlur24(blurred, 6);

                            Color tint = theme != null ? theme.Base : Color.FromArgb(18, 18, 28);
                            int scrimAlpha = (theme != null && theme.IsLight) ? 185 : 196;
                            using (Graphics g = Graphics.FromImage(blurred))
                            using (SolidBrush scrim = new SolidBrush(Color.FromArgb(scrimAlpha, tint)))
                                g.FillRectangle(scrim, 0, 0, bw, bh);

                            backdrop = blurred;
                        }
                    }
                }
                catch
                {
                    if (mini != null) { mini.Dispose(); mini = null; }
                    if (backdrop != null) { backdrop.Dispose(); backdrop = null; }
                }
            }

            if (current != null) current.Dispose();
            return new WallpaperAssets(wpPath, writeUtc, baseArgb, isSolid, backdrop, mini);
        }

        public static Dictionary<string, Bitmap> LoadCachedDiskThumbnails(OverviewSnapshot snap)
        {
            Dictionary<string, Bitmap> result = new Dictionary<string, Bitmap>(StringComparer.OrdinalIgnoreCase);
            if (snap == null) return result;

            try
            {
                string dir = GetThumbCacheDir();
                if (!Directory.Exists(dir)) return result;

                for (int i = 0; i < snap.Workspaces.Count; i++)
                {
                    OverviewWorkspace ws = snap.Workspaces[i];
                    string fp = Path.Combine(dir, "ws-" + ws.Name + ".jpg");
                    if (ws.IsEmpty)
                    {
                        // Invalidate stale thumbnail for now-empty workspace
                        try { if (File.Exists(fp)) File.Delete(fp); } catch { }
                        continue;
                    }
                    if (!File.Exists(fp)) continue;
                    try
                    {
                        byte[] bytes = File.ReadAllBytes(fp);
                        using (MemoryStream ms = new MemoryStream(bytes))
                        using (Image img = Image.FromStream(ms))
                        {
                            result[ws.Name] = new Bitmap(img);
                        }
                    }
                    catch { }
                }
            }
            catch { }

            return result;
        }

        public static Dictionary<string, Bitmap> CaptureLiveWorkspaces(
            OverviewSnapshot snap,
            Bitmap miniWallpaper,
            Color fallbackBg,
            int targetWidth = 960)
        {
            Dictionary<string, Bitmap> map = new Dictionary<string, Bitmap>(StringComparer.OrdinalIgnoreCase);
            if (snap == null || snap.Workspaces.Count == 0) return map;

            // Capture all populated workspaces in parallel using PrintWindow(PW_RENDERFULLCONTENT)
            // Works for displayed windows BEHIND the overview, cloaked inactive workspaces, AND Scratchpad (S)!
            List<OverviewWorkspace> populated = new List<OverviewWorkspace>();
            for (int i = 0; i < snap.Workspaces.Count; i++)
            {
                if (!snap.Workspaces[i].IsEmpty && snap.Workspaces[i].MonitorWidth >= 100 && snap.Workspaces[i].MonitorHeight >= 100)
                    populated.Add(snap.Workspaces[i]);
            }

            if (populated.Count == 0) return map;

            // Clone wallpaper safely per-worker if needed via lock
            object wpLock = new object();
            object mapLock = new object();

            Parallel.ForEach(populated, new ParallelOptions { MaxDegreeOfParallelism = Math.Min(4, populated.Count) }, ws =>
            {
                try
                {
                    Bitmap composed = ComposeWorkspaceThumbnail(ws, miniWallpaper, wpLock, fallbackBg, targetWidth);
                    if (composed != null)
                    {
                        lock (mapLock)
                        {
                            map[ws.Name] = composed;
                        }
                        SaveThumbnailToDisk(ws.Name, composed);
                    }
                }
                catch { }
            });

            return map;
        }

        private static Bitmap ComposeWorkspaceThumbnail(
            OverviewWorkspace ws,
            Bitmap miniWallpaper,
            object wpLock,
            Color fallbackBg,
            int targetWidth)
        {
            int tw = Math.Max(480, targetWidth);
            int th = Math.Max(220, (int)Math.Round(tw * ((double)ws.MonitorHeight / Math.Max(1, ws.MonitorWidth))));
            double sx = (double)tw / ws.MonitorWidth;
            double sy = (double)th / ws.MonitorHeight;

            Bitmap canvas = new Bitmap(tw, th, PixelFormat.Format24bppRgb);
            int capturedCount = 0;

            using (Graphics g = Graphics.FromImage(canvas))
            {
                g.InterpolationMode = InterpolationMode.HighQualityBilinear;
                g.SmoothingMode = SmoothingMode.AntiAlias;

                bool drewWp = false;
                if (miniWallpaper != null)
                {
                    lock (wpLock)
                    {
                        try
                        {
                            DrawImageCover(g, miniWallpaper, new RectangleF(0, 0, tw, th));
                            drewWp = true;
                        }
                        catch { }
                    }
                }
                if (!drewWp)
                    g.Clear(fallbackBg);

                // Draw tiling windows first, then floating/fullscreen on top
                List<OverviewWindow> ordered = new List<OverviewWindow>(ws.Windows);
                ordered.Sort(delegate(OverviewWindow a, OverviewWindow b)
                {
                    int ra = a.IsFloating ? 2 : (a.IsFullscreen ? 3 : 1);
                    int rb = b.IsFloating ? 2 : (b.IsFullscreen ? 3 : 1);
                    if (ra != rb) return ra.CompareTo(rb);
                    if (a.HasFocus != b.HasFocus) return a.HasFocus ? 1 : -1;
                    return 0;
                });

                for (int i = 0; i < ordered.Count; i++)
                {
                    OverviewWindow w = ordered[i];
                    if (w.Handle == IntPtr.Zero || w.Width < 20 || w.Height < 20) continue;

                    using (Bitmap winBmp = CaptureWindowPrintWindow(w.Handle))
                    {
                        if (winBmp == null) continue;
                        capturedCount++;

                        float dx = (float)((w.X - ws.MonitorX) * sx);
                        float dy = (float)((w.Y - ws.MonitorY) * sy);
                        float dw = Math.Max(8f, (float)(w.Width * sx));
                        float dh = Math.Max(8f, (float)(w.Height * sy));

                        g.DrawImage(winBmp, dx, dy, dw, dh);
                    }
                }
            }

            if (capturedCount == 0)
            {
                canvas.Dispose();
                return null;
            }
            return canvas;
        }

        private static Bitmap CaptureWindowPrintWindow(IntPtr hwnd)
        {
            if (hwnd == IntPtr.Zero || !IsWindow(hwnd)) return null;

            RECT r;
            if (!GetWindowRect(hwnd, out r)) return null;
            int w = r.Right - r.Left;
            int h = r.Bottom - r.Top;
            if (w < 20 || h < 20 || w > 8192 || h > 8192) return null;

            Bitmap bmp = null;
            try
            {
                bmp = new Bitmap(w, h, PixelFormat.Format32bppPArgb);
                bool ok;
                using (Graphics g = Graphics.FromImage(bmp))
                {
                    IntPtr hdc = g.GetHdc();
                    try
                    {
                        ok = PrintWindow(hwnd, hdc, PW_RENDERFULLCONTENT);
                        if (!ok)
                            ok = PrintWindow(hwnd, hdc, 0);
                    }
                    finally
                    {
                        g.ReleaseHdc(hdc);
                    }
                }

                if (!ok || IsMostlyUniformBlackOrTransparent(bmp))
                {
                    bmp.Dispose();
                    return null;
                }

                // Crop invisible DWM shadow border if extended frame bounds are tighter than window rect
                RECT ext;
                if (DwmGetWindowAttribute(hwnd, DWMWA_EXTENDED_FRAME_BOUNDS, out ext, Marshal.SizeOf(typeof(RECT))) == 0)
                {
                    int cl = Math.Max(0, ext.Left - r.Left);
                    int ct = Math.Max(0, ext.Top - r.Top);
                    int cw = Math.Min(w - cl, ext.Right - ext.Left);
                    int ch = Math.Min(h - ct, ext.Bottom - ext.Top);
                    if (cw >= 20 && ch >= 20 && (cl > 0 || ct > 0 || cw < w || ch < h))
                    {
                        Bitmap cropped = new Bitmap(cw, ch, PixelFormat.Format32bppPArgb);
                        using (Graphics cg = Graphics.FromImage(cropped))
                            cg.DrawImage(bmp, new Rectangle(0, 0, cw, ch), new Rectangle(cl, ct, cw, ch), GraphicsUnit.Pixel);
                        bmp.Dispose();
                        bmp = cropped;
                    }
                }

                return bmp;
            }
            catch
            {
                if (bmp != null) bmp.Dispose();
                return null;
            }
        }

        private static bool IsMostlyUniformBlackOrTransparent(Bitmap bmp)
        {
            // Fast 12x12 probe to reject completely empty/black PrintWindow captures
            BitmapData bd = null;
            try
            {
                int w = bmp.Width;
                int h = bmp.Height;
                bd = bmp.LockBits(new Rectangle(0, 0, w, h), ImageLockMode.ReadOnly, PixelFormat.Format32bppPArgb);
                int stride = bd.Stride;
                int nonBlack = 0;
                int stepX = Math.Max(1, w / 12);
                int stepY = Math.Max(1, h / 12);
                byte[] rowBuf = new byte[stride];

                for (int y = stepY / 2; y < h; y += stepY)
                {
                    Marshal.Copy(IntPtr.Add(bd.Scan0, y * stride), rowBuf, 0, stride);
                    for (int x = stepX / 2; x < w; x += stepX)
                    {
                        int off = x * 4;
                        if (off + 3 >= rowBuf.Length) break;
                        int b = rowBuf[off];
                        int g = rowBuf[off + 1];
                        int r = rowBuf[off + 2];
                        int a = rowBuf[off + 3];
                        if (a > 12 && (r > 8 || g > 8 || b > 8))
                        {
                            nonBlack++;
                            if (nonBlack >= 4) return false;
                        }
                    }
                }
                return true;
            }
            catch
            {
                return false;
            }
            finally
            {
                if (bd != null)
                {
                    try { bmp.UnlockBits(bd); } catch { }
                }
            }
        }

        public static Bitmap ExtractWindowIcon(IntPtr hwnd, string processName)
        {
            try
            {
                IntPtr hIcon = IntPtr.Zero;
                if (hwnd != IntPtr.Zero && IsWindow(hwnd))
                {
                    IntPtr res;
                    if (SendMessageTimeout(hwnd, WM_GETICON, new IntPtr(ICON_BIG), IntPtr.Zero, SMTO_ABORTIFHUNG, 40, out res) != IntPtr.Zero && res != IntPtr.Zero)
                        hIcon = res;
                    if (hIcon == IntPtr.Zero && SendMessageTimeout(hwnd, WM_GETICON, new IntPtr(ICON_SMALL2), IntPtr.Zero, SMTO_ABORTIFHUNG, 40, out res) != IntPtr.Zero && res != IntPtr.Zero)
                        hIcon = res;
                    if (hIcon == IntPtr.Zero && SendMessageTimeout(hwnd, WM_GETICON, new IntPtr(ICON_SMALL), IntPtr.Zero, SMTO_ABORTIFHUNG, 40, out res) != IntPtr.Zero && res != IntPtr.Zero)
                        hIcon = res;
                    if (hIcon == IntPtr.Zero)
                        hIcon = GetClassLongPtr(hwnd, GCLP_HICON);
                    if (hIcon == IntPtr.Zero)
                        hIcon = GetClassLongPtr(hwnd, GCLP_HICONSM);

                    if (hIcon != IntPtr.Zero)
                    {
                        using (Icon ic = Icon.FromHandle(hIcon))
                        {
                            return RenderIconToBitmap(ic, 28);
                        }
                    }

                    // Fallback: extract from executable path
                    uint pid;
                    GetWindowThreadProcessId(hwnd, out pid);
                    if (pid != 0)
                    {
                        string exePath = QueryProcessExePath(pid);
                        if (!string.IsNullOrEmpty(exePath) && File.Exists(exePath))
                        {
                            using (Icon ic = Icon.ExtractAssociatedIcon(exePath))
                            {
                                if (ic != null) return RenderIconToBitmap(ic, 28);
                            }
                        }
                    }
                }
            }
            catch { }

            return null;
        }

        private static Bitmap RenderIconToBitmap(Icon icon, int size)
        {
            Bitmap bmp = new Bitmap(size, size, PixelFormat.Format32bppArgb);
            using (Graphics g = Graphics.FromImage(bmp))
            {
                g.InterpolationMode = InterpolationMode.HighQualityBicubic;
                g.SmoothingMode = SmoothingMode.AntiAlias;
                g.Clear(Color.Transparent);
                g.DrawIcon(icon, new Rectangle(0, 0, size, size));
            }
            return bmp;
        }

        private static IntPtr GetClassLongPtr(IntPtr hWnd, int nIndex)
        {
            if (IntPtr.Size == 8) return GetClassLongPtr64(hWnd, nIndex);
            return GetClassLong32(hWnd, nIndex);
        }

        private static string QueryProcessExePath(uint pid)
        {
            IntPtr hProc = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, false, pid);
            if (hProc == IntPtr.Zero) return null;
            try
            {
                int cap = 512;
                StringBuilder sb = new StringBuilder(cap);
                if (QueryFullProcessImageName(hProc, 0, sb, ref cap))
                    return sb.ToString();
            }
            catch { }
            finally { CloseHandle(hProc); }
            return null;
        }

        private static void SaveThumbnailToDisk(string wsName, Bitmap bmp)
        {
            if (string.IsNullOrWhiteSpace(wsName) || bmp == null) return;
            try
            {
                string dir = GetThumbCacheDir();
                Directory.CreateDirectory(dir);
                string dst = Path.Combine(dir, "ws-" + wsName.Trim() + ".jpg");
                string tmp = dst + "." + Guid.NewGuid().ToString("N").Substring(0, 6) + ".tmp";

                ImageCodecInfo jpegCodec = GetJpegCodec();
                if (jpegCodec != null)
                {
                    using (EncoderParameters ep = new EncoderParameters(1))
                    {
                        ep.Param[0] = new EncoderParameter(System.Drawing.Imaging.Encoder.Quality, 88L);
                        bmp.Save(tmp, jpegCodec, ep);
                    }
                }
                else
                {
                    bmp.Save(tmp, ImageFormat.Jpeg);
                }

                if (File.Exists(dst)) File.Delete(dst);
                File.Move(tmp, dst);
            }
            catch { }
        }

        private static ImageCodecInfo GetJpegCodec()
        {
            ImageCodecInfo[] codecs = ImageCodecInfo.GetImageEncoders();
            for (int i = 0; i < codecs.Length; i++)
            {
                if (codecs[i].FormatID == ImageFormat.Jpeg.Guid)
                    return codecs[i];
            }
            return null;
        }

        public static void DrawImageCover(Graphics g, Image img, RectangleF dest)
        {
            if (img == null || dest.Width <= 0 || dest.Height <= 0) return;
            float imgAspect = (float)img.Width / Math.Max(1, img.Height);
            float dstAspect = dest.Width / dest.Height;
            RectangleF src;
            if (imgAspect > dstAspect)
            {
                float sw = img.Height * dstAspect;
                src = new RectangleF((img.Width - sw) * 0.5f, 0, sw, img.Height);
            }
            else
            {
                float sh = img.Width / dstAspect;
                src = new RectangleF(0, (img.Height - sh) * 0.5f, img.Width, sh);
            }
            g.DrawImage(img, dest, src, GraphicsUnit.Pixel);
        }

        private static void FastBoxBlur24(Bitmap bmp, int radius)
        {
            if (bmp == null || radius < 1) return;
            int w = bmp.Width;
            int h = bmp.Height;
            if (w < 4 || h < 4) return;

            BitmapData bd = bmp.LockBits(new Rectangle(0, 0, w, h), ImageLockMode.ReadWrite, PixelFormat.Format24bppRgb);
            try
            {
                int stride = bd.Stride;
                int total = stride * h;
                byte[] src = new byte[total];
                byte[] tmp = new byte[total];
                Marshal.Copy(bd.Scan0, src, 0, total);

                int div = radius * 2 + 1;

                // Horizontal pass
                for (int y = 0; y < h; y++)
                {
                    int row = y * stride;
                    int rSum = 0, gSum = 0, bSum = 0;
                    for (int k = -radius; k <= radius; k++)
                    {
                        int cx = Math.Max(0, Math.Min(w - 1, k));
                        int p = row + cx * 3;
                        bSum += src[p]; gSum += src[p + 1]; rSum += src[p + 2];
                    }
                    for (int x = 0; x < w; x++)
                    {
                        int dstP = row + x * 3;
                        tmp[dstP] = (byte)(bSum / div);
                        tmp[dstP + 1] = (byte)(gSum / div);
                        tmp[dstP + 2] = (byte)(rSum / div);

                        int remX = Math.Max(0, x - radius);
                        int addX = Math.Min(w - 1, x + radius + 1);
                        int rp = row + remX * 3;
                        int ap = row + addX * 3;
                        bSum += src[ap] - src[rp];
                        gSum += src[ap + 1] - src[rp + 1];
                        rSum += src[ap + 2] - src[rp + 2];
                    }
                }

                // Vertical pass
                for (int x = 0; x < w; x++)
                {
                    int xOff = x * 3;
                    int rSum = 0, gSum = 0, bSum = 0;
                    for (int k = -radius; k <= radius; k++)
                    {
                        int cy = Math.Max(0, Math.Min(h - 1, k));
                        int p = cy * stride + xOff;
                        bSum += tmp[p]; gSum += tmp[p + 1]; rSum += tmp[p + 2];
                    }
                    for (int y = 0; y < h; y++)
                    {
                        int dstP = y * stride + xOff;
                        src[dstP] = (byte)(bSum / div);
                        src[dstP + 1] = (byte)(gSum / div);
                        src[dstP + 2] = (byte)(rSum / div);

                        int remY = Math.Max(0, y - radius);
                        int addY = Math.Min(h - 1, y + radius + 1);
                        int rp = remY * stride + xOff;
                        int ap = addY * stride + xOff;
                        bSum += tmp[ap] - tmp[rp];
                        gSum += tmp[ap + 1] - tmp[rp + 1];
                        rSum += tmp[ap + 2] - tmp[rp + 2];
                    }
                }

                Marshal.Copy(src, 0, bd.Scan0, total);
            }
            finally
            {
                bmp.UnlockBits(bd);
            }
        }
    }
}
