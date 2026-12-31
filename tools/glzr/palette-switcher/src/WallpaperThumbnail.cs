using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.IO;

namespace GlazePaletteSwitcher
{
    internal static class WallpaperThumbnail
    {
        internal static Bitmap Load(string path, int width, int height)
        {
            if (!File.Exists(path)) return null;
            using (MemoryStream stream = new MemoryStream(File.ReadAllBytes(path)))
            using (Image image = Image.FromStream(stream))
                return CreateAspectFillThumbnail(image, width, height);
        }

        private static Bitmap CreateAspectFillThumbnail(Image src, int targetW, int targetH)
        {
            Bitmap bmp = new Bitmap(targetW, targetH);
            using (Graphics g = Graphics.FromImage(bmp))
            {
                g.SmoothingMode = SmoothingMode.HighQuality;
                g.InterpolationMode = InterpolationMode.HighQualityBicubic;
                g.PixelOffsetMode = PixelOffsetMode.HighQuality;

                float scaleX = (float)targetW / src.Width;
                float scaleY = (float)targetH / src.Height;
                float scale = Math.Max(scaleX, scaleY);
                float drawW = src.Width * scale;
                float drawH = src.Height * scale;
                float drawX = (targetW - drawW) * 0.5f;
                float drawY = (targetH - drawH) * 0.5f;

                g.DrawImage(src, drawX, drawY, drawW, drawH);
            }
            return bmp;
        }
    }
}
