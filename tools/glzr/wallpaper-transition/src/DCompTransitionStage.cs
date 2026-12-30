using System;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Forms;

namespace GlazeWallpaperTransition
{
    /// <summary>
    /// On-demand hardware-accelerated DirectComposition (d3d11 + dcomp) wallpaper & palette transition stage.
    /// Delivers swww-style GPU circular grow reveals (IDCompositionRectangleClip with corner radius = r)
    /// and silky opacity crossfades (IDCompositionEffectGroup.SetOpacity) at 60fps with 0 MB idle RAM.
    /// </summary>
    internal sealed class DCompTransitionStage : IDisposable
    {
        private const int WS_POPUP = unchecked((int)0x80000000);
        private const int WS_EX_TOOLWINDOW = 0x00000080;
        private const int WS_EX_NOACTIVATE = 0x08000000;
        private const int WS_EX_TRANSPARENT = 0x00000020;
        private const int WS_EX_TOPMOST = 0x00000008;
        private const int WS_EX_NOREDIRECTIONBITMAP = 0x00200000;

        private const uint SWP_NOACTIVATE = 0x0010;
        private const uint SWP_SHOWWINDOW = 0x0040;
        private static readonly IntPtr HWND_TOPMOST = new IntPtr(-1);
        private static readonly IntPtr HWND_BOTTOM = new IntPtr(1);

        private const int D3D_DRIVER_TYPE_HARDWARE = 1;
        private const uint D3D11_CREATE_DEVICE_BGRA_SUPPORT = 0x20;
        private const uint D3D11_SDK_VERSION = 7;
        private const int DXGI_FORMAT_B8G8R8A8_UNORM = 87;
        private const int DXGI_ALPHA_MODE_PREMULTIPLIED = 1;
        private const int DWMWA_TRANSITIONS_FORCEDISABLED = 3;
        private const int DWMWA_WINDOW_CORNER_PREFERENCE = 33;
        private const int DWMWCP_DONOTROUND = 1;

        private static readonly Guid IID_IDXGIDevice = new Guid("54ec77fa-1377-44e6-8c32-88fd5f44c84c");
        private static readonly Guid IID_IDCompositionDevice = new Guid("C37EA93A-E7AA-450D-B16F-9746CB0407F3");
        private static readonly Guid IID_ID3D11Texture2D = new Guid("6f15aaf2-d208-4e89-9ab4-489535d34f9c");

        [StructLayout(LayoutKind.Sequential)]
        private struct POINT { public int X; public int Y; }

        [StructLayout(LayoutKind.Sequential)]
        private struct D3D11_BOX
        {
            public uint Left, Top, Front, Right, Bottom, Back;
        }

        [DllImport("d3d11.dll")]
        private static extern int D3D11CreateDevice(
            IntPtr pAdapter, int driverType, IntPtr software, uint flags,
            IntPtr featureLevels, uint numFeatureLevels, uint sdkVersion,
            out IntPtr ppDevice, out int pFeatureLevel, out IntPtr ppImmediateContext);

        [DllImport("dcomp.dll")]
        private static extern int DCompositionCreateDevice(IntPtr dxgiDevice, ref Guid iid, out IntPtr dcompDevice);

        [DllImport("user32.dll", SetLastError = true)]
        private static extern bool SetWindowPos(IntPtr hWnd, IntPtr hWndInsertAfter, int x, int y, int cx, int cy, uint uFlags);

        [DllImport("dwmapi.dll")]
        private static extern int DwmSetWindowAttribute(IntPtr hwnd, int dwAttribute, ref int pvAttribute, int cbAttribute);

        [DllImport("dwmapi.dll")]
        private static extern int DwmFlush();

        [UnmanagedFunctionPointer(CallingConvention.StdCall)]
        private delegate int DCompCommitFn(IntPtr self);
        [UnmanagedFunctionPointer(CallingConvention.StdCall)]
        private delegate int DCompWaitFn(IntPtr self);
        [UnmanagedFunctionPointer(CallingConvention.StdCall)]
        private delegate int DCompCreateTargetFn(IntPtr self, IntPtr hwnd, [MarshalAs(UnmanagedType.Bool)] bool topmost, out IntPtr target);
        [UnmanagedFunctionPointer(CallingConvention.StdCall)]
        private delegate int DCompCreateVisualFn(IntPtr self, out IntPtr visual);
        [UnmanagedFunctionPointer(CallingConvention.StdCall)]
        private delegate int DCompCreateSurfaceFn(IntPtr self, uint w, uint h, int fmt, int alpha, out IntPtr surface);
        [UnmanagedFunctionPointer(CallingConvention.StdCall)]
        private delegate int DCompCreateRectClipFn(IntPtr self, out IntPtr clip);
        [UnmanagedFunctionPointer(CallingConvention.StdCall)]
        private delegate int DCompCreateEffectGroupFn(IntPtr self, out IntPtr effect);
        [UnmanagedFunctionPointer(CallingConvention.StdCall)]
        private delegate int TargetSetRootFn(IntPtr self, IntPtr visual);
        [UnmanagedFunctionPointer(CallingConvention.StdCall)]
        private delegate int VisualSetPtrFn(IntPtr self, IntPtr ptr);
        [UnmanagedFunctionPointer(CallingConvention.StdCall)]
        private delegate int VisualAddVisualFn(IntPtr self, IntPtr visual, [MarshalAs(UnmanagedType.Bool)] bool above, IntPtr refVis);
        [UnmanagedFunctionPointer(CallingConvention.StdCall)]
        private delegate int EffectSetOpacityFn(IntPtr self, float val);
        [UnmanagedFunctionPointer(CallingConvention.StdCall)]
        private delegate int ClipSetFloatFn(IntPtr self, float val);
        [UnmanagedFunctionPointer(CallingConvention.StdCall)]
        private delegate int SurfaceBeginDrawFn(IntPtr self, IntPtr rectNull, ref Guid iid, out IntPtr obj, out POINT off);
        [UnmanagedFunctionPointer(CallingConvention.StdCall)]
        private delegate int SurfaceEndDrawFn(IntPtr self);
        [UnmanagedFunctionPointer(CallingConvention.StdCall)]
        private delegate void CtxUpdateSubresourceFn(IntPtr self, IntPtr dst, uint sub, ref D3D11_BOX box, IntPtr src, uint rowPitch, uint depthPitch);

        private sealed class HostWindow : NativeWindow, IDisposable
        {
            private bool _disposed;
            public HostWindow(Rectangle bounds, bool topmost)
            {
                CreateParams cp = new CreateParams();
                cp.Caption = "GlazeWM Wallpaper Transition Stage";
                cp.Style = WS_POPUP;
                cp.ExStyle = WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE | WS_EX_TRANSPARENT | WS_EX_NOREDIRECTIONBITMAP | (topmost ? WS_EX_TOPMOST : 0);
                cp.X = bounds.X;
                cp.Y = bounds.Y;
                cp.Width = bounds.Width;
                cp.Height = bounds.Height;
                CreateHandle(cp);

                int one = 1;
                DwmSetWindowAttribute(Handle, DWMWA_TRANSITIONS_FORCEDISABLED, ref one, sizeof(int));
                int noRound = DWMWCP_DONOTROUND;
                DwmSetWindowAttribute(Handle, DWMWA_WINDOW_CORNER_PREFERENCE, ref noRound, sizeof(int));
                SetWindowPos(Handle, topmost ? HWND_TOPMOST : HWND_BOTTOM, bounds.X, bounds.Y, bounds.Width, bounds.Height, SWP_NOACTIVATE | SWP_SHOWWINDOW);
            }

            protected override void WndProc(ref Message m)
            {
                if (m.Msg == 0x0021) { m.Result = new IntPtr(3); return; } // MA_NOACTIVATE
                if (m.Msg == 0x0084) { m.Result = new IntPtr(-1); return; } // HTTRANSPARENT
                base.WndProc(ref m);
            }

            public void Dispose()
            {
                if (_disposed) return;
                _disposed = true;
                if (Handle != IntPtr.Zero) DestroyHandle();
            }
        }

        private HostWindow _host;
        private IntPtr _d3dDev, _d3dCtx, _dxgiDev, _dcompDev, _target;
        private IntPtr _rootVis, _baseVis, _topVis, _topEffect, _topClip;
        private IntPtr _baseSurf, _topSurf;
        private DCompCommitFn _fnCommit;
        private DCompWaitFn _fnWait;
        private EffectSetOpacityFn _fnSetOpacity;
        private ClipSetFloatFn _fnClipLeft, _fnClipRight, _fnClipTop, _fnClipBottom;
        private ClipSetFloatFn _fnClipTLX, _fnClipTLY, _fnClipTRX, _fnClipTRY, _fnClipBLX, _fnClipBLY, _fnClipBRX, _fnClipBRY;
        private CtxUpdateSubresourceFn _fnUpdateSubresource;
        private DCompCreateSurfaceFn _fnCreateSurface;
        private VisualSetPtrFn _fnSetContent;
        private bool _hasClip;

        public bool Initialize(Rectangle bounds, bool topmost, bool needClip)
        {
            try
            {
                int fl;
                if (D3D11CreateDevice(IntPtr.Zero, D3D_DRIVER_TYPE_HARDWARE, IntPtr.Zero, D3D11_CREATE_DEVICE_BGRA_SUPPORT,
                    IntPtr.Zero, 0, D3D11_SDK_VERSION, out _d3dDev, out fl, out _d3dCtx) != 0 || _d3dDev == IntPtr.Zero)
                    return false;

                Guid gDxgi = IID_IDXGIDevice;
                if (Marshal.QueryInterface(_d3dDev, ref gDxgi, out _dxgiDev) != 0 || _dxgiDev == IntPtr.Zero)
                    return false;

                Guid gDcomp = IID_IDCompositionDevice;
                if (DCompositionCreateDevice(_dxgiDev, ref gDcomp, out _dcompDev) != 0 || _dcompDev == IntPtr.Zero)
                    return false;

                _host = new HostWindow(bounds, topmost);

                _fnCommit = Vtbl<DCompCommitFn>(_dcompDev, 3);
                _fnWait = Vtbl<DCompWaitFn>(_dcompDev, 4);
                DCompCreateTargetFn fnTarget = Vtbl<DCompCreateTargetFn>(_dcompDev, 6);
                DCompCreateVisualFn fnVis = Vtbl<DCompCreateVisualFn>(_dcompDev, 7);
                _fnCreateSurface = Vtbl<DCompCreateSurfaceFn>(_dcompDev, 8);
                DCompCreateEffectGroupFn fnEffect = Vtbl<DCompCreateEffectGroupFn>(_dcompDev, 23);
                DCompCreateRectClipFn fnRectClip = Vtbl<DCompCreateRectClipFn>(_dcompDev, 24);
                _fnUpdateSubresource = Vtbl<CtxUpdateSubresourceFn>(_d3dCtx, 48);

                if (fnTarget(_dcompDev, _host.Handle, topmost, out _target) != 0 || _target == IntPtr.Zero)
                    return false;
                if (fnVis(_dcompDev, out _rootVis) != 0) return false;
                if (fnVis(_dcompDev, out _baseVis) != 0) return false;
                if (fnVis(_dcompDev, out _topVis) != 0) return false;
                if (fnEffect(_dcompDev, out _topEffect) != 0) return false;

                VisualSetPtrFn fnSetEffect = Vtbl<VisualSetPtrFn>(_rootVis, 10);
                VisualSetPtrFn fnSetClipObj = Vtbl<VisualSetPtrFn>(_rootVis, 13);
                _fnSetContent = Vtbl<VisualSetPtrFn>(_rootVis, 15);
                VisualAddVisualFn fnAdd = Vtbl<VisualAddVisualFn>(_rootVis, 16);
                _fnSetOpacity = Vtbl<EffectSetOpacityFn>(_topEffect, 4);

                fnSetEffect(_topVis, _topEffect);

                if (needClip && fnRectClip(_dcompDev, out _topClip) == 0 && _topClip != IntPtr.Zero)
                {
                    // IDCompositionRectangleClip vtable (after IUnknown 0..2; MSVC emits float overloads at even slots):
                    // 4=SetLeft(float), 6=SetTop(float), 8=SetRight(float), 10=SetBottom(float),
                    // 12=SetTopLeftRadiusX(float), 14=SetTopLeftRadiusY(float),
                    // 16=SetTopRightRadiusX(float), 18=SetTopRightRadiusY(float),
                    // 20=SetBottomLeftRadiusX(float), 22=SetBottomLeftRadiusY(float),
                    // 24=SetBottomRightRadiusX(float), 26=SetBottomRightRadiusY(float)
                    _fnClipLeft = Vtbl<ClipSetFloatFn>(_topClip, 4);
                    _fnClipTop = Vtbl<ClipSetFloatFn>(_topClip, 6);
                    _fnClipRight = Vtbl<ClipSetFloatFn>(_topClip, 8);
                    _fnClipBottom = Vtbl<ClipSetFloatFn>(_topClip, 10);
                    _fnClipTLX = Vtbl<ClipSetFloatFn>(_topClip, 12);
                    _fnClipTLY = Vtbl<ClipSetFloatFn>(_topClip, 14);
                    _fnClipTRX = Vtbl<ClipSetFloatFn>(_topClip, 16);
                    _fnClipTRY = Vtbl<ClipSetFloatFn>(_topClip, 18);
                    _fnClipBLX = Vtbl<ClipSetFloatFn>(_topClip, 20);
                    _fnClipBLY = Vtbl<ClipSetFloatFn>(_topClip, 22);
                    _fnClipBRX = Vtbl<ClipSetFloatFn>(_topClip, 24);
                    _fnClipBRY = Vtbl<ClipSetFloatFn>(_topClip, 26);
                    fnSetClipObj(_topVis, _topClip);
                    _hasClip = true;
                }

                fnAdd(_rootVis, _baseVis, false, IntPtr.Zero);
                fnAdd(_rootVis, _topVis, true, _baseVis);
                Vtbl<TargetSetRootFn>(_target, 3)(_target, _rootVis);
                _fnCommit(_dcompDev);
                return true;
            }
            catch
            {
                return false;
            }
        }

        public bool UploadBase(int[] pixels, int w, int h)
        {
            _baseSurf = CreateSurface(pixels, w, h);
            if (_baseSurf == IntPtr.Zero) return false;
            _fnSetContent(_baseVis, _baseSurf);
            return true;
        }

        public bool UploadTop(int[] pixels, int w, int h)
        {
            _topSurf = CreateSurface(pixels, w, h);
            if (_topSurf == IntPtr.Zero) return false;
            _fnSetContent(_topVis, _topSurf);
            return true;
        }

        public void SetTopOpacity(float opacity)
        {
            float v = opacity < 0f ? 0f : (opacity > 1f ? 1f : opacity);
            _fnSetOpacity(_topEffect, v);
        }

        public void SetCircularClip(float cx, float cy, float radius)
        {
            if (!_hasClip) return;
            float r = Math.Max(1f, radius);
            _fnClipLeft(_topClip, cx - r);
            _fnClipTop(_topClip, cy - r);
            _fnClipRight(_topClip, cx + r);
            _fnClipBottom(_topClip, cy + r);
            _fnClipTLX(_topClip, r); _fnClipTLY(_topClip, r);
            _fnClipTRX(_topClip, r); _fnClipTRY(_topClip, r);
            _fnClipBLX(_topClip, r); _fnClipBLY(_topClip, r);
            _fnClipBRX(_topClip, r); _fnClipBRY(_topClip, r);
        }

        public bool HasCircularClip { get { return _hasClip; } }

        public void Commit(bool wait)
        {
            _fnCommit(_dcompDev);
            if (wait && _fnWait != null)
            {
                try { _fnWait(_dcompDev); } catch { }
            }
        }

        public static void WaitVSync()
        {
            try
            {
                if (DwmFlush() != 0) Thread.Sleep(16);
            }
            catch { Thread.Sleep(16); }
        }

        public static int[] LoadImageToPremulPixels(string path, int width, int height)
        {
            using (Image src = Image.FromFile(path))
            using (Bitmap dst = new Bitmap(width, height, PixelFormat.Format32bppPArgb))
            {
                using (Graphics g = Graphics.FromImage(dst))
                {
                    g.InterpolationMode = InterpolationMode.HighQualityBicubic;
                    g.PixelOffsetMode = PixelOffsetMode.HighQuality;
                    g.CompositingMode = CompositingMode.SourceCopy;
                    Rectangle crop = TransitionMath.ComputeCoverCrop(src.Width, src.Height, width, height);
                    g.DrawImage(src, crop);
                }
                return ExtractPixels(dst);
            }
        }

        public static int[] CaptureScreenToPremulPixels(Rectangle bounds)
        {
            using (Bitmap bmp = new Bitmap(bounds.Width, bounds.Height, PixelFormat.Format32bppPArgb))
            {
                using (Graphics g = Graphics.FromImage(bmp))
                {
                    g.CopyFromScreen(bounds.X, bounds.Y, 0, 0, bounds.Size, CopyPixelOperation.SourceCopy);
                }
                int[] px = ExtractPixels(bmp);
                // Ensure opaque alpha channel (BitBlt from screen can leave alpha=0)
                for (int i = 0; i < px.Length; i++)
                    px[i] = px[i] | unchecked((int)0xFF000000);
                return px;
            }
        }

        private static int[] ExtractPixels(Bitmap bmp)
        {
            int[] data = new int[bmp.Width * bmp.Height];
            BitmapData bd = bmp.LockBits(new Rectangle(0, 0, bmp.Width, bmp.Height), ImageLockMode.ReadOnly, PixelFormat.Format32bppPArgb);
            try { Marshal.Copy(bd.Scan0, data, 0, data.Length); }
            finally { bmp.UnlockBits(bd); }
            return data;
        }

        private IntPtr CreateSurface(int[] pixels, int w, int h)
        {
            IntPtr surf;
            if (_fnCreateSurface(_dcompDev, (uint)w, (uint)h, DXGI_FORMAT_B8G8R8A8_UNORM, DXGI_ALPHA_MODE_PREMULTIPLIED, out surf) != 0 || surf == IntPtr.Zero)
                return IntPtr.Zero;

            SurfaceBeginDrawFn begin = Vtbl<SurfaceBeginDrawFn>(surf, 3);
            SurfaceEndDrawFn end = Vtbl<SurfaceEndDrawFn>(surf, 4);
            IntPtr tex;
            POINT off;
            Guid gTex = IID_ID3D11Texture2D;
            if (begin(surf, IntPtr.Zero, ref gTex, out tex, out off) != 0 || tex == IntPtr.Zero)
            {
                Marshal.Release(surf);
                return IntPtr.Zero;
            }
            GCHandle pin = GCHandle.Alloc(pixels, GCHandleType.Pinned);
            try
            {
                D3D11_BOX box = new D3D11_BOX
                {
                    Left = (uint)off.X,
                    Top = (uint)off.Y,
                    Front = 0,
                    Right = (uint)(off.X + w),
                    Bottom = (uint)(off.Y + h),
                    Back = 1
                };
                _fnUpdateSubresource(_d3dCtx, tex, 0, ref box, pin.AddrOfPinnedObject(), (uint)(w * 4), 0);
            }
            finally
            {
                pin.Free();
                Marshal.Release(tex);
                end(surf);
            }
            return surf;
        }

        private static T Vtbl<T>(IntPtr ptr, int slot) where T : class
        {
            IntPtr vtbl = Marshal.ReadIntPtr(ptr);
            return Marshal.GetDelegateForFunctionPointer(Marshal.ReadIntPtr(vtbl, slot * IntPtr.Size), typeof(T)) as T;
        }

        private static void Release(ref IntPtr p)
        {
            if (p != IntPtr.Zero)
            {
                try { Marshal.Release(p); } catch { }
                p = IntPtr.Zero;
            }
        }

        public void Dispose()
        {
            Release(ref _topSurf);
            Release(ref _baseSurf);
            Release(ref _topClip);
            Release(ref _topEffect);
            Release(ref _topVis);
            Release(ref _baseVis);
            Release(ref _rootVis);
            Release(ref _target);
            Release(ref _dcompDev);
            Release(ref _dxgiDev);
            Release(ref _d3dCtx);
            Release(ref _d3dDev);
            if (_host != null) { _host.Dispose(); _host = null; }
        }
    }
}
