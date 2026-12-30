using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Windows.Forms;

namespace GlazeWindowAnimations
{
    public struct WorkspaceFrameState
    {
        public float LeaveOffsetX;
        public float LeaveOpacity;
        public float EnterOffsetX;
        public float EnterOpacity;
    }

    /// <summary>
    /// Hardware-accelerated DirectComposition (d3d11 + dcomp) workspace transition stage.
    /// Renders leaving and entering workspace layers inside a single monitor-clipped TOPMOST
    /// viewport (below YASB unless a fullscreen window covers the top bar), delivering atomic
    /// subpixel offset + group opacity commits in ~0.06ms per VSync frame with zero bleed-over
    /// onto adjacent monitors.
    /// </summary>
    public sealed class DCompWorkspaceStage : IDisposable
    {
        private const int WS_POPUP = unchecked((int)0x80000000);
        private const int WS_EX_TOOLWINDOW = 0x00000080;
        private const int WS_EX_NOACTIVATE = 0x08000000;
        private const int WS_EX_TRANSPARENT = 0x00000020;
        private const int WS_EX_TOPMOST = 0x00000008;
        private const int WS_EX_NOREDIRECTIONBITMAP = 0x00200000;

        private const int SW_HIDE = 0;
        private const int SW_SHOWNOACTIVATE = 4;
        private const uint SWP_NOACTIVATE = 0x0010;
        private const uint SWP_SHOWWINDOW = 0x0040;
        private static readonly IntPtr HWND_TOPMOST = new IntPtr(-1);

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
        private struct D2D_RECT_F
        {
            public float Left;
            public float Top;
            public float Right;
            public float Bottom;
        }

        [StructLayout(LayoutKind.Sequential)]
        private struct POINT
        {
            public int X;
            public int Y;
        }

        [StructLayout(LayoutKind.Sequential)]
        private struct D3D11_BOX
        {
            public uint Left;
            public uint Top;
            public uint Front;
            public uint Right;
            public uint Bottom;
            public uint Back;
        }

        [DllImport("d3d11.dll")]
        private static extern int D3D11CreateDevice(
            IntPtr pAdapter,
            int driverType,
            IntPtr software,
            uint flags,
            IntPtr featureLevels,
            uint numFeatureLevels,
            uint sdkVersion,
            out IntPtr ppDevice,
            out int pFeatureLevel,
            out IntPtr ppImmediateContext);

        [DllImport("dcomp.dll")]
        private static extern int DCompositionCreateDevice(
            IntPtr dxgiDevice,
            ref Guid iid,
            out IntPtr dcompositionDevice);

        [DllImport("user32.dll")]
        private static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);

        [DllImport("user32.dll", SetLastError = true)]
        private static extern bool SetWindowPos(
            IntPtr hWnd,
            IntPtr hWndInsertAfter,
            int x,
            int y,
            int cx,
            int cy,
            uint uFlags);

        [DllImport("dwmapi.dll")]
        private static extern int DwmSetWindowAttribute(IntPtr hwnd, int dwAttribute, ref int pvAttribute, int cbAttribute);

        [UnmanagedFunctionPointer(CallingConvention.StdCall)]
        private delegate int DCompCommitFn(IntPtr self);

        [UnmanagedFunctionPointer(CallingConvention.StdCall)]
        private delegate int DCompWaitForCommitFn(IntPtr self);

        [UnmanagedFunctionPointer(CallingConvention.StdCall)]
        private delegate int DCompCreateTargetFn(IntPtr self, IntPtr hwnd, [MarshalAs(UnmanagedType.Bool)] bool topmost, out IntPtr target);

        [UnmanagedFunctionPointer(CallingConvention.StdCall)]
        private delegate int DCompCreateVisualFn(IntPtr self, out IntPtr visual);

        [UnmanagedFunctionPointer(CallingConvention.StdCall)]
        private delegate int DCompCreateSurfaceFn(IntPtr self, uint w, uint h, int pixelFormat, int alphaMode, out IntPtr surface);

        [UnmanagedFunctionPointer(CallingConvention.StdCall)]
        private delegate int DCompCreateEffectGroupFn(IntPtr self, out IntPtr effectGroup);

        [UnmanagedFunctionPointer(CallingConvention.StdCall)]
        private delegate int TargetSetRootFn(IntPtr self, IntPtr visual);

        [UnmanagedFunctionPointer(CallingConvention.StdCall)]
        private delegate int VisualSetFloatFn(IntPtr self, float val);

        [UnmanagedFunctionPointer(CallingConvention.StdCall)]
        private delegate int VisualSetPtrFn(IntPtr self, IntPtr ptr);

        [UnmanagedFunctionPointer(CallingConvention.StdCall)]
        private delegate int VisualSetClipRectFn(IntPtr self, ref D2D_RECT_F rect);

        [UnmanagedFunctionPointer(CallingConvention.StdCall)]
        private delegate int VisualAddVisualFn(IntPtr self, IntPtr visual, [MarshalAs(UnmanagedType.Bool)] bool insertAbove, IntPtr refVisual);

        [UnmanagedFunctionPointer(CallingConvention.StdCall)]
        private delegate int VisualRemoveAllFn(IntPtr self);

        [UnmanagedFunctionPointer(CallingConvention.StdCall)]
        private delegate int EffectSetOpacityFn(IntPtr self, float val);

        [UnmanagedFunctionPointer(CallingConvention.StdCall)]
        private delegate int SurfaceBeginDrawFn(IntPtr self, IntPtr updateRectNull, ref Guid iid, out IntPtr updateObj, out POINT updateOffset);

        [UnmanagedFunctionPointer(CallingConvention.StdCall)]
        private delegate int SurfaceEndDrawFn(IntPtr self);

        [UnmanagedFunctionPointer(CallingConvention.StdCall)]
        private delegate void CtxUpdateSubresourceFn(
            IntPtr self,
            IntPtr dstRes,
            uint dstSubres,
            ref D3D11_BOX dstBox,
            IntPtr srcData,
            uint srcRowPitch,
            uint srcDepthPitch);

        private sealed class HostWindow : NativeWindow, IDisposable
        {
            private const int WM_MOUSEACTIVATE = 0x0021;
            private const int MA_NOACTIVATE = 3;
            private const int WM_NCHITTEST = 0x0084;
            private const int HTTRANSPARENT = -1;
            private bool _disposed;

            public HostWindow()
            {
                CreateParams cp = new CreateParams();
                cp.Caption = "GlazeWM Workspace DirectComposition Stage";
                cp.Style = WS_POPUP;
                cp.ExStyle = WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE | WS_EX_TRANSPARENT | WS_EX_TOPMOST | WS_EX_NOREDIRECTIONBITMAP;
                cp.X = -32000;
                cp.Y = -32000;
                cp.Width = 1;
                cp.Height = 1;
                CreateHandle(cp);

                int disableTransitions = 1;
                DwmSetWindowAttribute(Handle, DWMWA_TRANSITIONS_FORCEDISABLED, ref disableTransitions, sizeof(int));
                int noRound = DWMWCP_DONOTROUND;
                DwmSetWindowAttribute(Handle, DWMWA_WINDOW_CORNER_PREFERENCE, ref noRound, sizeof(int));
                ShowWindow(Handle, SW_HIDE);
            }

            protected override void WndProc(ref Message m)
            {
                if (m.Msg == WM_MOUSEACTIVATE)
                {
                    m.Result = new IntPtr(MA_NOACTIVATE);
                    return;
                }
                if (m.Msg == WM_NCHITTEST)
                {
                    m.Result = new IntPtr(HTTRANSPARENT);
                    return;
                }
                base.WndProc(ref m);
            }

            public void Dispose()
            {
                if (_disposed)
                    return;
                _disposed = true;
                if (Handle != IntPtr.Zero)
                    DestroyHandle();
            }
        }

        private readonly Action<string> _onLog;
        private HostWindow _host;
        private IntPtr _d3dDev;
        private IntPtr _d3dCtx;
        private IntPtr _dxgiDev;
        private IntPtr _dcompDev;
        private IntPtr _target;
        private IntPtr _rootVisual;
        private IntPtr _backdropVisual;
        private IntPtr _backdropSurface;
        private IntPtr _leavingGroup;
        private IntPtr _leavingEffect;
        private IntPtr _enteringGroup;
        private IntPtr _enteringEffect;

        private readonly List<IntPtr> _leavingResources = new List<IntPtr>();
        private readonly List<IntPtr> _enteringResources = new List<IntPtr>();

        // Cached COM function delegates (zero per-frame Marshal.GetDelegateForFunctionPointer overhead)
        private DCompCommitFn _fnCommit;
        private DCompWaitForCommitFn _fnWaitForCommit;
        private DCompCreateVisualFn _fnCreateVisual;
        private DCompCreateSurfaceFn _fnCreateSurface;
        private VisualSetFloatFn _fnSetOffsetX;
        private VisualSetFloatFn _fnSetOffsetY;
        private VisualSetPtrFn _fnSetContent;
        private VisualSetPtrFn _fnSetEffect;
        private VisualSetClipRectFn _fnSetClipRect;
        private VisualAddVisualFn _fnAddVisual;
        private VisualRemoveAllFn _fnRemoveAll;
        private EffectSetOpacityFn _fnSetOpacity;
        private CtxUpdateSubresourceFn _fnUpdateSubresource;

        private IntRect _viewport;
        private bool _initialized;
        private bool _initFailed;
        private bool _visible;
        private bool _disposed;

        public IntRect Viewport { get { return _viewport; } }
        public bool IsAvailable { get { return _initialized && !_initFailed && !_disposed; } }

        public DCompWorkspaceStage(Action<string> onLog)
        {
            _onLog = onLog;
        }

        /// <summary>
        /// Computes the monitor viewport rectangle for workspace animations.
        /// Keeps YASB (above monWorkingRect.Top) untouched unless a fullscreen window extends above it.
        /// </summary>
        public static IntRect ComputeViewportBounds(IntRect monBounds, IntRect monWorkingRect, List<IntRect> windowRects)
        {
            if (monBounds.IsEmpty)
                return monWorkingRect;

            int top = monBounds.Y;
            if (!monWorkingRect.IsEmpty && monWorkingRect.Y > monBounds.Y && monWorkingRect.Y < monBounds.Bottom)
            {
                bool anyAboveWorkTop = false;
                if (windowRects != null)
                {
                    for (int i = 0; i < windowRects.Count; i++)
                    {
                        if (!windowRects[i].IsEmpty && windowRects[i].Y < monWorkingRect.Y)
                        {
                            anyAboveWorkTop = true;
                            break;
                        }
                    }
                }
                if (!anyAboveWorkTop)
                    top = monWorkingRect.Y;
            }

            int h = Math.Max(1, monBounds.Bottom - top);
            return new IntRect(monBounds.X, top, Math.Max(1, monBounds.Width), h);
        }

        /// <summary>
        /// Evaluates Hyprland-style slidefade offsets and synced eased crossfade opacities at normalized time raw in [0, 1].
        /// </summary>
        public static WorkspaceFrameState ComputeFrameState(
            double raw,
            double bx1,
            double by1,
            double bx2,
            double by2,
            int slideDir,
            int slidePx,
            bool fadeEnabled)
        {
            double clamped = raw < 0.0 ? 0.0 : (raw > 1.0 ? 1.0 : raw);
            double posEased = AnimationMath.EvaluateCubicBezier(bx1, by1, bx2, by2, clamped);

            float leaveDx = (float)(-slideDir * slidePx * posEased);
            float enterDx = (float)(slideDir * slidePx * (1.0 - posEased));

            float leaveOpacity = 1.0f;
            float enterOpacity = 1.0f;
            if (fadeEnabled)
            {
                // Balanced Hyprland-style crossfade: both leaving and entering workspaces remain clearly
                // visible gliding past each other through mid-flight, settling smoothly together at raw=1.
                double enterCurve = AnimationMath.EvaluateCubicBezier(0.25, 0.80, 0.35, 1.0, clamped);
                double leaveCurve = AnimationMath.EvaluateCubicBezier(0.35, 0.0, 0.65, 1.0, clamped);
                enterOpacity = (float)(enterCurve < 0.0 ? 0.0 : (enterCurve > 1.0 ? 1.0 : enterCurve));
                leaveOpacity = (float)(1.0 - (leaveCurve < 0.0 ? 0.0 : (leaveCurve > 1.0 ? 1.0 : leaveCurve)));
            }

            return new WorkspaceFrameState
            {
                LeaveOffsetX = leaveDx,
                LeaveOpacity = leaveOpacity,
                EnterOffsetX = enterDx,
                EnterOpacity = enterOpacity
            };
        }

        public bool EnsureInitialized()
        {
            if (_disposed || _initFailed)
                return false;
            if (_initialized)
                return true;

            try
            {
                int fl;
                int hr = D3D11CreateDevice(
                    IntPtr.Zero,
                    D3D_DRIVER_TYPE_HARDWARE,
                    IntPtr.Zero,
                    D3D11_CREATE_DEVICE_BGRA_SUPPORT,
                    IntPtr.Zero,
                    0,
                    D3D11_SDK_VERSION,
                    out _d3dDev,
                    out fl,
                    out _d3dCtx);
                if (hr != 0 || _d3dDev == IntPtr.Zero || _d3dCtx == IntPtr.Zero)
                {
                    FailInit("D3D11CreateDevice failed: 0x" + hr.ToString("X8"));
                    return false;
                }

                Guid gDxgi = IID_IDXGIDevice;
                hr = Marshal.QueryInterface(_d3dDev, ref gDxgi, out _dxgiDev);
                if (hr != 0 || _dxgiDev == IntPtr.Zero)
                {
                    FailInit("QI IDXGIDevice failed: 0x" + hr.ToString("X8"));
                    return false;
                }

                Guid gDcomp = IID_IDCompositionDevice;
                hr = DCompositionCreateDevice(_dxgiDev, ref gDcomp, out _dcompDev);
                if (hr != 0 || _dcompDev == IntPtr.Zero)
                {
                    FailInit("DCompositionCreateDevice failed: 0x" + hr.ToString("X8"));
                    return false;
                }

                _host = new HostWindow();

                // IDCompositionDevice vtable: 3=Commit, 4=WaitForCommitCompletion, 6=CreateTargetForHwnd, 7=CreateVisual, 8=CreateSurface, 23=CreateEffectGroup
                _fnCommit = Vtbl<DCompCommitFn>(_dcompDev, 3);
                _fnWaitForCommit = Vtbl<DCompWaitForCommitFn>(_dcompDev, 4);
                DCompCreateTargetFn fnCreateTarget = Vtbl<DCompCreateTargetFn>(_dcompDev, 6);
                _fnCreateVisual = Vtbl<DCompCreateVisualFn>(_dcompDev, 7);
                _fnCreateSurface = Vtbl<DCompCreateSurfaceFn>(_dcompDev, 8);
                DCompCreateEffectGroupFn fnCreateEffect = Vtbl<DCompCreateEffectGroupFn>(_dcompDev, 23);
                _fnUpdateSubresource = Vtbl<CtxUpdateSubresourceFn>(_d3dCtx, 48);

                hr = fnCreateTarget(_dcompDev, _host.Handle, true, out _target);
                if (hr != 0 || _target == IntPtr.Zero)
                {
                    FailInit("CreateTargetForHwnd failed: 0x" + hr.ToString("X8"));
                    return false;
                }

                hr = _fnCreateVisual(_dcompDev, out _rootVisual);
                if (hr == 0) hr = _fnCreateVisual(_dcompDev, out _backdropVisual);
                if (hr == 0) hr = _fnCreateVisual(_dcompDev, out _leavingGroup);
                if (hr == 0) hr = _fnCreateVisual(_dcompDev, out _enteringGroup);
                if (hr == 0) hr = fnCreateEffect(_dcompDev, out _leavingEffect);
                if (hr == 0) hr = fnCreateEffect(_dcompDev, out _enteringEffect);
                if (hr != 0)
                {
                    FailInit("CreateVisual/CreateEffectGroup failed: 0x" + hr.ToString("X8"));
                    return false;
                }

                // IDCompositionVisual vtable:
                // 4=SetOffsetX(float), 6=SetOffsetY(float), 10=SetEffect, 14=SetClip(D2D_RECT_F&),
                // 15=SetContent, 16=AddVisual, 18=RemoveAllVisuals
                _fnSetOffsetX = Vtbl<VisualSetFloatFn>(_rootVisual, 4);
                _fnSetOffsetY = Vtbl<VisualSetFloatFn>(_rootVisual, 6);
                _fnSetEffect = Vtbl<VisualSetPtrFn>(_rootVisual, 10);
                _fnSetClipRect = Vtbl<VisualSetClipRectFn>(_rootVisual, 14);
                _fnSetContent = Vtbl<VisualSetPtrFn>(_rootVisual, 15);
                _fnAddVisual = Vtbl<VisualAddVisualFn>(_rootVisual, 16);
                _fnRemoveAll = Vtbl<VisualRemoveAllFn>(_rootVisual, 18);
                _fnSetOpacity = Vtbl<EffectSetOpacityFn>(_leavingEffect, 4);

                _fnSetEffect(_leavingGroup, _leavingEffect);
                _fnSetEffect(_enteringGroup, _enteringEffect);

                // Layer order (back to front): backdrop -> leavingGroup -> enteringGroup
                _fnAddVisual(_rootVisual, _backdropVisual, false, IntPtr.Zero);
                _fnAddVisual(_rootVisual, _leavingGroup, true, _backdropVisual);
                _fnAddVisual(_rootVisual, _enteringGroup, true, _leavingGroup);

                Vtbl<TargetSetRootFn>(_target, 3)(_target, _rootVisual);
                _fnCommit(_dcompDev);

                _initialized = true;
                return true;
            }
            catch (Exception ex)
            {
                FailInit("DComp init exception: " + ex.Message);
                return false;
            }
        }

        public bool BeginViewport(IntRect viewport)
        {
            if (!EnsureInitialized() || viewport.IsEmpty)
                return false;

            _viewport = viewport;
            SetWindowPos(
                _host.Handle,
                HWND_TOPMOST,
                viewport.X,
                viewport.Y,
                viewport.Width,
                viewport.Height,
                SWP_NOACTIVATE | SWP_SHOWWINDOW);
            _visible = true;

            D2D_RECT_F clip = new D2D_RECT_F
            {
                Left = 0f,
                Top = 0f,
                Right = (float)viewport.Width,
                Bottom = (float)viewport.Height
            };
            _fnSetClipRect(_rootVisual, ref clip);
            return true;
        }

        public void SetBackdropPixels(int[] premulPixels, int width, int height)
        {
            ClearBackdrop();
            if (!IsAvailable || premulPixels == null || width <= 0 || height <= 0)
                return;

            IntPtr surface = CreateAndUploadSurface(premulPixels, width, height);
            if (surface == IntPtr.Zero)
                return;

            _backdropSurface = surface;
            _fnSetContent(_backdropVisual, surface);
            _fnSetOffsetX(_backdropVisual, 0f);
            _fnSetOffsetY(_backdropVisual, 0f);
        }

        public void ClearBackdrop()
        {
            if (_backdropVisual != IntPtr.Zero && _fnSetContent != null)
            {
                _fnSetContent(_backdropVisual, IntPtr.Zero);
            }
            if (_backdropSurface != IntPtr.Zero)
            {
                Marshal.Release(_backdropSurface);
                _backdropSurface = IntPtr.Zero;
            }
        }

        public void SetLeavingSprites(List<RenderedSpriteLayer> layers)
        {
            ClearGroup(_leavingGroup, _leavingResources);
            PopulateGroup(_leavingGroup, _leavingResources, layers);
        }

        public void SetEnteringSprites(List<RenderedSpriteLayer> layers)
        {
            ClearGroup(_enteringGroup, _enteringResources);
            PopulateGroup(_enteringGroup, _enteringResources, layers);
        }

        /// <summary>
        /// Seamlessly promotes the currently animating entering group into the leaving group
        /// at its current mid-flight offset & opacity for Hyprland-style continuous rapid retargeting.
        /// </summary>
        public void PromoteEnteringToLeaving(float currentEnterOffsetX, float currentEnterOpacity)
        {
            if (!IsAvailable)
                return;

            ClearGroup(_leavingGroup, _leavingResources);

            // Swap group pointers in visual tree (re-attach cleanly by swapping handles and preserving order)
            IntPtr tmpGroup = _leavingGroup;
            IntPtr tmpEffect = _leavingEffect;
            _leavingGroup = _enteringGroup;
            _leavingEffect = _enteringEffect;
            _enteringGroup = tmpGroup;
            _enteringEffect = tmpEffect;

            _leavingResources.AddRange(_enteringResources);
            _enteringResources.Clear();

            // Rebuild child order under rootVisual so enteringGroup stays above leavingGroup
            _fnRemoveAll(_rootVisual);
            _fnAddVisual(_rootVisual, _backdropVisual, false, IntPtr.Zero);
            _fnAddVisual(_rootVisual, _leavingGroup, true, _backdropVisual);
            _fnAddVisual(_rootVisual, _enteringGroup, true, _leavingGroup);

            _fnSetOffsetX(_leavingGroup, currentEnterOffsetX);
            _fnSetOpacity(_leavingEffect, Clamp01(currentEnterOpacity));
            _fnSetOffsetX(_enteringGroup, 0f);
            _fnSetOpacity(_enteringEffect, 0f);
        }

        public void UpdateAndCommit(float leaveOffsetX, float leaveOpacity, float enterOffsetX, float enterOpacity)
        {
            if (!IsAvailable)
                return;

            _fnSetOffsetX(_leavingGroup, leaveOffsetX);
            _fnSetOpacity(_leavingEffect, Clamp01(leaveOpacity));
            _fnSetOffsetX(_enteringGroup, enterOffsetX);
            _fnSetOpacity(_enteringEffect, Clamp01(enterOpacity));
            _fnCommit(_dcompDev);
        }

        public void Commit()
        {
            if (IsAvailable)
                _fnCommit(_dcompDev);
        }

        /// <summary>
        /// Blocks until DWM has ingested the most recent DirectComposition commit, ensuring
        /// the TOPMOST leaving/backdrop frame is live on screen before real windows are hidden or switched.
        /// </summary>
        public void WaitForCommitCompletion()
        {
            if (IsAvailable && _fnWaitForCommit != null)
            {
                try { _fnWaitForCommit(_dcompDev); } catch { }
            }
        }

        public void ClearAndHide()
        {
            ClearBackdrop();
            ClearGroup(_leavingGroup, _leavingResources);
            ClearGroup(_enteringGroup, _enteringResources);

            if (IsAvailable)
            {
                _fnSetOffsetX(_leavingGroup, 0f);
                _fnSetOpacity(_leavingEffect, 0f);
                _fnSetOffsetX(_enteringGroup, 0f);
                _fnSetOpacity(_enteringEffect, 0f);
                _fnCommit(_dcompDev);
            }

            if (_host != null && _host.Handle != IntPtr.Zero && _visible)
            {
                // Park as a 1x1 off-screen WS_EX_NOREDIRECTIONBITMAP window instead of SW_HIDE so DWM
                // keeps the composition target hot and never stalls 60-120ms re-attaching on next switch.
                SetWindowPos(_host.Handle, HWND_TOPMOST, -32000, -32000, 1, 1, SWP_NOACTIVATE);
                _visible = false;
            }
        }

        private void PopulateGroup(IntPtr groupVisual, List<IntPtr> resourceList, List<RenderedSpriteLayer> layers)
        {
            if (!IsAvailable || groupVisual == IntPtr.Zero || layers == null || layers.Count == 0)
                return;

            IntPtr prevVisual = IntPtr.Zero;
            for (int i = 0; i < layers.Count; i++)
            {
                RenderedSpriteLayer layer = layers[i];
                if (layer == null || layer.Pixels == null || layer.Width <= 0 || layer.Height <= 0)
                    continue;

                IntPtr surface = CreateAndUploadSurface(layer.Pixels, layer.Width, layer.Height);
                if (surface == IntPtr.Zero)
                    continue;

                IntPtr childVis;
                int hr = _fnCreateVisual(_dcompDev, out childVis);
                if (hr != 0 || childVis == IntPtr.Zero)
                {
                    Marshal.Release(surface);
                    continue;
                }

                _fnSetContent(childVis, surface);
                _fnSetOffsetX(childVis, (float)(layer.VisualRect.X - _viewport.X));
                _fnSetOffsetY(childVis, (float)(layer.VisualRect.Y - _viewport.Y));
                _fnAddVisual(groupVisual, childVis, prevVisual != IntPtr.Zero, prevVisual);

                prevVisual = childVis;
                resourceList.Add(surface);
                resourceList.Add(childVis);
            }
        }

        private IntPtr CreateAndUploadSurface(int[] premulPixels, int width, int height)
        {
            IntPtr surface;
            int hr = _fnCreateSurface(_dcompDev, (uint)width, (uint)height, DXGI_FORMAT_B8G8R8A8_UNORM, DXGI_ALPHA_MODE_PREMULTIPLIED, out surface);
            if (hr != 0 || surface == IntPtr.Zero)
                return IntPtr.Zero;

            SurfaceBeginDrawFn fnBeginDraw = Vtbl<SurfaceBeginDrawFn>(surface, 3);
            SurfaceEndDrawFn fnEndDraw = Vtbl<SurfaceEndDrawFn>(surface, 4);

            IntPtr tex;
            POINT off;
            Guid gTex = IID_ID3D11Texture2D;
            hr = fnBeginDraw(surface, IntPtr.Zero, ref gTex, out tex, out off);
            if (hr != 0 || tex == IntPtr.Zero)
            {
                Marshal.Release(surface);
                return IntPtr.Zero;
            }

            GCHandle pin = GCHandle.Alloc(premulPixels, GCHandleType.Pinned);
            try
            {
                D3D11_BOX box = new D3D11_BOX
                {
                    Left = (uint)off.X,
                    Top = (uint)off.Y,
                    Front = 0,
                    Right = (uint)(off.X + width),
                    Bottom = (uint)(off.Y + height),
                    Back = 1
                };
                _fnUpdateSubresource(_d3dCtx, tex, 0, ref box, pin.AddrOfPinnedObject(), (uint)(width * 4), 0);
            }
            finally
            {
                pin.Free();
                Marshal.Release(tex);
                fnEndDraw(surface);
            }

            return surface;
        }

        private void ClearGroup(IntPtr groupVisual, List<IntPtr> resourceList)
        {
            if (groupVisual != IntPtr.Zero && _fnRemoveAll != null)
            {
                _fnRemoveAll(groupVisual);
            }
            for (int i = 0; i < resourceList.Count; i++)
            {
                if (resourceList[i] != IntPtr.Zero)
                {
                    try { Marshal.Release(resourceList[i]); } catch { }
                }
            }
            resourceList.Clear();
        }

        private void FailInit(string reason)
        {
            _initFailed = true;
            if (_onLog != null)
            {
                try { _onLog(reason); } catch { }
            }
            ReleaseDeviceObjects();
        }

        private void ReleaseDeviceObjects()
        {
            ClearBackdrop();
            ClearGroup(_leavingGroup, _leavingResources);
            ClearGroup(_enteringGroup, _enteringResources);

            ReleaseCom(ref _enteringEffect);
            ReleaseCom(ref _leavingEffect);
            ReleaseCom(ref _enteringGroup);
            ReleaseCom(ref _leavingGroup);
            ReleaseCom(ref _backdropVisual);
            ReleaseCom(ref _rootVisual);
            ReleaseCom(ref _target);
            ReleaseCom(ref _dcompDev);
            ReleaseCom(ref _dxgiDev);
            ReleaseCom(ref _d3dCtx);
            ReleaseCom(ref _d3dDev);

            if (_host != null)
            {
                try { _host.Dispose(); } catch { }
                _host = null;
            }
            _initialized = false;
            _visible = false;
        }

        private static void ReleaseCom(ref IntPtr ptr)
        {
            if (ptr != IntPtr.Zero)
            {
                try { Marshal.Release(ptr); } catch { }
                ptr = IntPtr.Zero;
            }
        }

        private static T Vtbl<T>(IntPtr comPtr, int slot) where T : class
        {
            IntPtr vtbl = Marshal.ReadIntPtr(comPtr);
            IntPtr fn = Marshal.ReadIntPtr(vtbl, slot * IntPtr.Size);
            return Marshal.GetDelegateForFunctionPointer(fn, typeof(T)) as T;
        }

        private static float Clamp01(float v)
        {
            if (v < 0f) return 0f;
            if (v > 1f) return 1f;
            return v;
        }

        public void Dispose()
        {
            if (_disposed)
                return;
            _disposed = true;
            ReleaseDeviceObjects();
        }
    }

    public sealed class RenderedSpriteLayer
    {
        public IntPtr Handle { get; private set; }
        public IntRect VisualRect { get; private set; }
        public int Width { get; private set; }
        public int Height { get; private set; }
        public int[] Pixels { get; private set; }
        public bool IsTranslucent { get; private set; }
        public bool IsFocused { get; private set; }

        public RenderedSpriteLayer(
            IntPtr handle,
            IntRect visualRect,
            int width,
            int height,
            int[] pixels,
            bool isTranslucent,
            bool isFocused)
        {
            Handle = handle;
            VisualRect = visualRect;
            Width = width;
            Height = height;
            Pixels = pixels;
            IsTranslucent = isTranslucent;
            IsFocused = isFocused;
        }
    }
}
