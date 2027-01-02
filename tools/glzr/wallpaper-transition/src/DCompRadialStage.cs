using System;
using System.Collections.Generic;
using System.Drawing;
using System.Runtime.InteropServices;
using System.Text;
using System.Windows.Forms;

namespace GlazeWallpaperTransition
{
    /// <summary>
    /// Hardware-accelerated multi-monitor Hyprland/swww circular reveal stage using
    /// D3D11 + DXGI Composition SwapChains + DirectComposition + HLSL Pixel Shader.
    /// Freezes the OLD desktop across every monitor, then punches an expanding anti-aliased
    /// circular aperture with a subtle luminous accent-color wavefront rim, revealing the LIVE
    /// NEW desktop underneath at 60fps VSync with zero CPU copies per frame.
    /// </summary>
    internal sealed class DCompRadialStage : IDisposable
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

        private const int D3D_DRIVER_TYPE_HARDWARE = 1;
        private const uint D3D11_CREATE_DEVICE_BGRA_SUPPORT = 0x20;
        private const uint D3D11_SDK_VERSION = 7;
        private const uint DXGI_FORMAT_B8G8R8A8_UNORM = 87;
        private const uint DXGI_USAGE_RENDER_TARGET_OUTPUT = 0x20;
        private const uint DXGI_SCALING_STRETCH = 0;
        private const uint DXGI_SWAP_EFFECT_FLIP_SEQUENTIAL = 3;
        private const uint DXGI_ALPHA_MODE_PREMULTIPLIED = 1;

        private const uint D3D11_USAGE_DEFAULT = 0;
        private const uint D3D11_BIND_SHADER_RESOURCE = 0x08;
        private const uint D3D11_BIND_CONSTANT_BUFFER = 0x04;
        private const uint D3D11_PRIMITIVE_TOPOLOGY_TRIANGLELIST = 4;
        private const uint D3D11_FILTER_MIN_MAG_MIP_POINT = 0;
        private const uint D3D11_TEXTURE_ADDRESS_CLAMP = 3;
        private const uint D3D11_COMPARISON_NEVER = 1;

        private const int DWMWA_TRANSITIONS_FORCEDISABLED = 3;
        private const int DWMWA_WINDOW_CORNER_PREFERENCE = 33;
        private const int DWMWCP_DONOTROUND = 1;

        private static readonly Guid IID_IDXGIDevice = new Guid("54ec77fa-1377-44e6-8c32-88fd5f44c84c");
        private static readonly Guid IID_IDXGIFactory2 = new Guid("50c83a1c-e072-4c48-87b0-3630fa36a6d0");
        private static readonly Guid IID_IDCompositionDevice = new Guid("C37EA93A-E7AA-450D-B16F-9746CB0407F3");
        private static readonly Guid IID_ID3D11Texture2D = new Guid("6f15aaf2-d208-4e89-9ab4-489535d34f9c");

        private const string VsSource = @"
struct VSOut {
    float4 pos : SV_POSITION;
    float2 uv  : TEXCOORD0;
};
VSOut main(uint id : SV_VertexID) {
    VSOut o;
    o.uv = float2((id << 1) & 2, id & 2);
    o.pos = float4(o.uv * float2(2.0, -2.0) + float2(-1.0, 1.0), 0.0, 1.0);
    return o;
}";

        private const string PsSource = @"
Texture2D oldTex : register(t0);
SamplerState samp : register(s0);
cbuffer Params : register(b0) {
    float2 origin;
    float radius;
    float feather;
    float3 accent;
    float rimAlpha;
};
struct VSOut {
    float4 pos : SV_POSITION;
    float2 uv  : TEXCOORD0;
};
float4 main(VSOut inp) : SV_TARGET {
    float4 oldCol = oldTex.Sample(samp, inp.uv);
    float d = distance(inp.pos.xy, origin);
    float mask = smoothstep(radius - feather, radius + feather, d);
    float f = max(6.0, feather * 0.55);
    float diff = (d - radius) / f;
    float rim = exp(-(diff * diff)) * rimAlpha;
    float3 rgb = oldCol.rgb * mask + accent * rim;
    float a = saturate(mask + rim * 0.65);
    return float4(rgb, a);
}";

        [StructLayout(LayoutKind.Sequential)]
        private struct DXGI_SAMPLE_DESC { public uint Count; public uint Quality; }

        [StructLayout(LayoutKind.Sequential)]
        private struct DXGI_SWAP_CHAIN_DESC1
        {
            public uint Width;
            public uint Height;
            public uint Format;
            [MarshalAs(UnmanagedType.Bool)] public bool Stereo;
            public DXGI_SAMPLE_DESC SampleDesc;
            public uint BufferUsage;
            public uint BufferCount;
            public uint Scaling;
            public uint SwapEffect;
            public uint AlphaMode;
            public uint Flags;
        }

        [StructLayout(LayoutKind.Sequential)]
        private struct D3D11_TEXTURE2D_DESC
        {
            public uint Width, Height, MipLevels, ArraySize, Format;
            public DXGI_SAMPLE_DESC SampleDesc;
            public uint Usage, BindFlags, CPUAccessFlags, MiscFlags;
        }

        [StructLayout(LayoutKind.Sequential)]
        private struct D3D11_SUBRESOURCE_DATA
        {
            public IntPtr pSysMem;
            public uint SysMemPitch;
            public uint SysMemSlicePitch;
        }

        [StructLayout(LayoutKind.Sequential)]
        private struct D3D11_BUFFER_DESC
        {
            public uint ByteWidth, Usage, BindFlags, CPUAccessFlags, MiscFlags, StructureByteStride;
        }

        [StructLayout(LayoutKind.Sequential)]
        private struct D3D11_SAMPLER_DESC
        {
            public uint Filter, AddressU, AddressV, AddressW;
            public float MipLODBias;
            public uint MaxAnisotropy, ComparisonFunc;
            public float Border0, Border1, Border2, Border3;
            public float MinLOD, MaxLOD;
        }

        [StructLayout(LayoutKind.Sequential)]
        private struct D3D11_VIEWPORT
        {
            public float TopLeftX, TopLeftY, Width, Height, MinDepth, MaxDepth;
        }

        [StructLayout(LayoutKind.Sequential)]
        private struct RevealConstants
        {
            public float OriginX;
            public float OriginY;
            public float Radius;
            public float Feather;
            public float AccentR;
            public float AccentG;
            public float AccentB;
            public float RimAlpha;
        }

        [DllImport("d3d11.dll")]
        private static extern int D3D11CreateDevice(
            IntPtr pAdapter, int driverType, IntPtr software, uint flags,
            IntPtr featureLevels, uint numFeatureLevels, uint sdkVersion,
            out IntPtr ppDevice, out int pFeatureLevel, out IntPtr ppImmediateContext);

        [DllImport("dcomp.dll")]
        private static extern int DCompositionCreateDevice(IntPtr dxgiDevice, ref Guid iid, out IntPtr dcompDevice);

        [DllImport("d3dcompiler_47.dll", CallingConvention = CallingConvention.StdCall)]
        private static extern int D3DCompile(
            [MarshalAs(UnmanagedType.LPStr)] string srcData,
            UIntPtr srcDataSize,
            [MarshalAs(UnmanagedType.LPStr)] string sourceName,
            IntPtr defines,
            IntPtr include,
            [MarshalAs(UnmanagedType.LPStr)] string entryPoint,
            [MarshalAs(UnmanagedType.LPStr)] string target,
            uint flags1,
            uint flags2,
            out IntPtr code,
            out IntPtr errorMsgs);

        [DllImport("user32.dll", SetLastError = true)]
        private static extern bool SetWindowPos(IntPtr hWnd, IntPtr hWndInsertAfter, int x, int y, int cx, int cy, uint uFlags);

        [DllImport("dwmapi.dll")]
        private static extern int DwmSetWindowAttribute(IntPtr hwnd, int dwAttribute, ref int pvAttribute, int cbAttribute);

        // COM delegate signatures
        [UnmanagedFunctionPointer(CallingConvention.StdCall)] private delegate IntPtr BlobGetPtrFn(IntPtr self);
        [UnmanagedFunctionPointer(CallingConvention.StdCall)] private delegate UIntPtr BlobGetSizeFn(IntPtr self);
        [UnmanagedFunctionPointer(CallingConvention.StdCall)] private delegate int DxgiGetParentFn(IntPtr self, ref Guid riid, out IntPtr parent);
        [UnmanagedFunctionPointer(CallingConvention.StdCall)] private delegate int DxgiGetAdapterFn(IntPtr self, out IntPtr adapter);
        [UnmanagedFunctionPointer(CallingConvention.StdCall)] private delegate int FactoryCreateCompScFn(IntPtr self, IntPtr device, ref DXGI_SWAP_CHAIN_DESC1 desc, IntPtr restrict, out IntPtr swapChain);
        [UnmanagedFunctionPointer(CallingConvention.StdCall)] private delegate int ScPresentFn(IntPtr self, uint sync, uint flags);
        [UnmanagedFunctionPointer(CallingConvention.StdCall)] private delegate int ScGetBufferFn(IntPtr self, uint buf, ref Guid riid, out IntPtr surf);
        [UnmanagedFunctionPointer(CallingConvention.StdCall)] private delegate int DevCreateBufferFn(IntPtr self, ref D3D11_BUFFER_DESC desc, IntPtr initData, out IntPtr buf);
        [UnmanagedFunctionPointer(CallingConvention.StdCall)] private delegate int DevCreateTex2DFn(IntPtr self, ref D3D11_TEXTURE2D_DESC desc, ref D3D11_SUBRESOURCE_DATA initData, out IntPtr tex);
        [UnmanagedFunctionPointer(CallingConvention.StdCall)] private delegate int DevCreateSrvFn(IntPtr self, IntPtr res, IntPtr descNull, out IntPtr srv);
        [UnmanagedFunctionPointer(CallingConvention.StdCall)] private delegate int DevCreateRtvFn(IntPtr self, IntPtr res, IntPtr descNull, out IntPtr rtv);
        [UnmanagedFunctionPointer(CallingConvention.StdCall)] private delegate int DevCreateShaderFn(IntPtr self, IntPtr bytecode, UIntPtr len, IntPtr linkage, out IntPtr shader);
        [UnmanagedFunctionPointer(CallingConvention.StdCall)] private delegate int DevCreateSamplerFn(IntPtr self, ref D3D11_SAMPLER_DESC desc, out IntPtr sampler);
        [UnmanagedFunctionPointer(CallingConvention.StdCall)] private delegate void CtxSetResourcesFn(IntPtr self, uint startSlot, uint count, ref IntPtr res);
        [UnmanagedFunctionPointer(CallingConvention.StdCall)] private delegate void CtxSetShaderFn(IntPtr self, IntPtr shader, IntPtr classInst, uint numClass);
        [UnmanagedFunctionPointer(CallingConvention.StdCall)] private delegate void CtxDrawFn(IntPtr self, uint vertexCount, uint startVertex);
        [UnmanagedFunctionPointer(CallingConvention.StdCall)] private delegate void CtxSetTopologyFn(IntPtr self, uint topology);
        [UnmanagedFunctionPointer(CallingConvention.StdCall)] private delegate void CtxSetRtvFn(IntPtr self, uint numViews, ref IntPtr rtv, IntPtr dsv);
        [UnmanagedFunctionPointer(CallingConvention.StdCall)] private delegate void CtxSetViewportFn(IntPtr self, uint numVp, ref D3D11_VIEWPORT vp);
        [UnmanagedFunctionPointer(CallingConvention.StdCall)] private delegate void CtxUpdateSubresourceNullFn(IntPtr self, IntPtr dst, uint sub, IntPtr boxNull, IntPtr src, uint rowPitch, uint depthPitch);
        [UnmanagedFunctionPointer(CallingConvention.StdCall)] private delegate void CtxClearRtvFn(IntPtr self, IntPtr rtv, [MarshalAs(UnmanagedType.LPArray, SizeConst = 4)] float[] color);
        [UnmanagedFunctionPointer(CallingConvention.StdCall)] private delegate int DCompCommitFn(IntPtr self);
        [UnmanagedFunctionPointer(CallingConvention.StdCall)] private delegate int DCompWaitFn(IntPtr self);
        [UnmanagedFunctionPointer(CallingConvention.StdCall)] private delegate int DCompCreateTargetFn(IntPtr self, IntPtr hwnd, [MarshalAs(UnmanagedType.Bool)] bool topmost, out IntPtr target);
        [UnmanagedFunctionPointer(CallingConvention.StdCall)] private delegate int DCompCreateVisualFn(IntPtr self, out IntPtr visual);
        [UnmanagedFunctionPointer(CallingConvention.StdCall)] private delegate int TargetSetRootFn(IntPtr self, IntPtr visual);
        [UnmanagedFunctionPointer(CallingConvention.StdCall)] private delegate int VisualSetPtrFn(IntPtr self, IntPtr ptr);

        private sealed class HostWindow : NativeWindow, IDisposable
        {
            private bool _disposed;
            public HostWindow(Rectangle bounds)
            {
                CreateParams cp = new CreateParams();
                cp.Caption = "GlazeWM Palette Transition Stage";
                cp.Style = WS_POPUP;
                cp.ExStyle = WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE | WS_EX_TRANSPARENT | WS_EX_NOREDIRECTIONBITMAP | WS_EX_TOPMOST;
                cp.X = bounds.X;
                cp.Y = bounds.Y;
                cp.Width = bounds.Width;
                cp.Height = bounds.Height;
                CreateHandle(cp);

                int one = 1;
                DwmSetWindowAttribute(Handle, DWMWA_TRANSITIONS_FORCEDISABLED, ref one, sizeof(int));
                int noRound = DWMWCP_DONOTROUND;
                DwmSetWindowAttribute(Handle, DWMWA_WINDOW_CORNER_PREFERENCE, ref noRound, sizeof(int));
                SetWindowPos(Handle, HWND_TOPMOST, bounds.X, bounds.Y, bounds.Width, bounds.Height, SWP_NOACTIVATE | SWP_SHOWWINDOW);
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

        private sealed class MonitorTarget : IDisposable
        {
            public Rectangle Bounds;
            public HostWindow Host;
            public IntPtr DCompTarget;
            public IntPtr Visual;
            public IntPtr SwapChain;
            public IntPtr BackBufRtv;
            public IntPtr OldTex;
            public IntPtr OldSrv;
            public ScPresentFn FnPresent;

            public void Dispose()
            {
                Release(ref OldSrv);
                Release(ref OldTex);
                Release(ref BackBufRtv);
                Release(ref SwapChain);
                Release(ref Visual);
                Release(ref DCompTarget);
                if (Host != null) { Host.Dispose(); Host = null; }
            }
        }

        private IntPtr _d3dDev, _d3dCtx, _dxgiDev, _dxgiAdapter, _dxgiFactory2, _dcompDev;
        private IntPtr _vs, _ps, _cbuf, _sampler;
        private readonly List<MonitorTarget> _targets = new List<MonitorTarget>();

        private DCompCommitFn _fnCommit;
        private DCompWaitFn _fnWait;
        private CtxSetShaderFn _fnVsSet, _fnPsSet;
        private CtxSetResourcesFn _fnPsSetSrv, _fnPsSetCb, _fnPsSetSamp;
        private CtxSetTopologyFn _fnSetTopo;
        private CtxSetRtvFn _fnSetRtv;
        private CtxSetViewportFn _fnSetVp;
        private CtxDrawFn _fnDraw;
        private CtxUpdateSubresourceNullFn _fnUpdateBuf;
        private CtxClearRtvFn _fnClearRtv;
        private static readonly float[] ClearTransparent = new float[] { 0f, 0f, 0f, 0f };
        public string LastError = string.Empty;

        public bool Initialize(Rectangle[] monitorBounds, int[][] capturedPixels)
        {
            if (monitorBounds == null || capturedPixels == null || monitorBounds.Length == 0 || monitorBounds.Length != capturedPixels.Length)
            {
                LastError = "invalid-args";
                return false;
            }

            try
            {
                int fl;
                int hr = D3D11CreateDevice(IntPtr.Zero, D3D_DRIVER_TYPE_HARDWARE, IntPtr.Zero, D3D11_CREATE_DEVICE_BGRA_SUPPORT,
                    IntPtr.Zero, 0, D3D11_SDK_VERSION, out _d3dDev, out fl, out _d3dCtx);
                if (hr != 0 || _d3dDev == IntPtr.Zero) { LastError = "D3D11CreateDevice:0x" + hr.ToString("X8"); return false; }

                Guid gDxgi = IID_IDXGIDevice;
                hr = Marshal.QueryInterface(_d3dDev, ref gDxgi, out _dxgiDev);
                if (hr != 0 || _dxgiDev == IntPtr.Zero) { LastError = "QI_IDXGIDevice:0x" + hr.ToString("X8"); return false; }

                hr = Vtbl<DxgiGetAdapterFn>(_dxgiDev, 7)(_dxgiDev, out _dxgiAdapter);
                if (hr != 0 || _dxgiAdapter == IntPtr.Zero) { LastError = "GetAdapter:0x" + hr.ToString("X8"); return false; }

                Guid gFac2 = IID_IDXGIFactory2;
                hr = Vtbl<DxgiGetParentFn>(_dxgiAdapter, 6)(_dxgiAdapter, ref gFac2, out _dxgiFactory2);
                if (hr != 0 || _dxgiFactory2 == IntPtr.Zero) { LastError = "GetFactory2:0x" + hr.ToString("X8"); return false; }

                Guid gDcomp = IID_IDCompositionDevice;
                hr = DCompositionCreateDevice(_dxgiDev, ref gDcomp, out _dcompDev);
                if (hr != 0 || _dcompDev == IntPtr.Zero) { LastError = "DCompCreate:0x" + hr.ToString("X8"); return false; }

                if (!CreateShadersAndBuffers())
                    return false;

                _fnCommit = Vtbl<DCompCommitFn>(_dcompDev, 3);
                _fnWait = Vtbl<DCompWaitFn>(_dcompDev, 4);
                DCompCreateTargetFn fnCreateTarget = Vtbl<DCompCreateTargetFn>(_dcompDev, 6);
                DCompCreateVisualFn fnCreateVisual = Vtbl<DCompCreateVisualFn>(_dcompDev, 7);
                FactoryCreateCompScFn fnCreateSc = Vtbl<FactoryCreateCompScFn>(_dxgiFactory2, 24);
                DevCreateTex2DFn fnCreateTex = Vtbl<DevCreateTex2DFn>(_d3dDev, 5);
                DevCreateSrvFn fnCreateSrv = Vtbl<DevCreateSrvFn>(_d3dDev, 7);
                DevCreateRtvFn fnCreateRtv = Vtbl<DevCreateRtvFn>(_d3dDev, 9);

                _fnPsSetSrv = Vtbl<CtxSetResourcesFn>(_d3dCtx, 8);
                _fnPsSet = Vtbl<CtxSetShaderFn>(_d3dCtx, 9);
                _fnPsSetSamp = Vtbl<CtxSetResourcesFn>(_d3dCtx, 10);
                _fnVsSet = Vtbl<CtxSetShaderFn>(_d3dCtx, 11);
                _fnDraw = Vtbl<CtxDrawFn>(_d3dCtx, 13);
                _fnPsSetCb = Vtbl<CtxSetResourcesFn>(_d3dCtx, 16);
                _fnSetTopo = Vtbl<CtxSetTopologyFn>(_d3dCtx, 24);
                _fnSetRtv = Vtbl<CtxSetRtvFn>(_d3dCtx, 33);
                _fnSetVp = Vtbl<CtxSetViewportFn>(_d3dCtx, 44);
                _fnUpdateBuf = Vtbl<CtxUpdateSubresourceNullFn>(_d3dCtx, 48);
                _fnClearRtv = Vtbl<CtxClearRtvFn>(_d3dCtx, 50);

                for (int i = 0; i < monitorBounds.Length; i++)
                {
                    Rectangle b = monitorBounds[i];
                    int[] px = capturedPixels[i];
                    if (b.Width <= 0 || b.Height <= 0 || px == null || px.Length < b.Width * b.Height)
                        return false;

                    MonitorTarget mt = new MonitorTarget { Bounds = b };
                    _targets.Add(mt);

                    // Upload frozen OLD screen to immutable GPU texture
                    D3D11_TEXTURE2D_DESC td = new D3D11_TEXTURE2D_DESC
                    {
                        Width = (uint)b.Width,
                        Height = (uint)b.Height,
                        MipLevels = 1,
                        ArraySize = 1,
                        Format = DXGI_FORMAT_B8G8R8A8_UNORM,
                        SampleDesc = new DXGI_SAMPLE_DESC { Count = 1, Quality = 0 },
                        Usage = D3D11_USAGE_DEFAULT,
                        BindFlags = D3D11_BIND_SHADER_RESOURCE
                    };
                    GCHandle pin = GCHandle.Alloc(px, GCHandleType.Pinned);
                    try
                    {
                        D3D11_SUBRESOURCE_DATA sd = new D3D11_SUBRESOURCE_DATA
                        {
                            pSysMem = pin.AddrOfPinnedObject(),
                            SysMemPitch = (uint)(b.Width * 4)
                        };
                        if (fnCreateTex(_d3dDev, ref td, ref sd, out mt.OldTex) != 0 || mt.OldTex == IntPtr.Zero)
                            return false;
                    }
                    finally { pin.Free(); }

                    if (fnCreateSrv(_d3dDev, mt.OldTex, IntPtr.Zero, out mt.OldSrv) != 0 || mt.OldSrv == IntPtr.Zero)
                        return false;

                    DXGI_SWAP_CHAIN_DESC1 scDesc = new DXGI_SWAP_CHAIN_DESC1
                    {
                        Width = (uint)b.Width,
                        Height = (uint)b.Height,
                        Format = DXGI_FORMAT_B8G8R8A8_UNORM,
                        Stereo = false,
                        SampleDesc = new DXGI_SAMPLE_DESC { Count = 1, Quality = 0 },
                        BufferUsage = DXGI_USAGE_RENDER_TARGET_OUTPUT,
                        BufferCount = 2,
                        Scaling = DXGI_SCALING_STRETCH,
                        SwapEffect = DXGI_SWAP_EFFECT_FLIP_SEQUENTIAL,
                        AlphaMode = DXGI_ALPHA_MODE_PREMULTIPLIED,
                        Flags = 0
                    };
                    if (fnCreateSc(_dxgiFactory2, _d3dDev, ref scDesc, IntPtr.Zero, out mt.SwapChain) != 0 || mt.SwapChain == IntPtr.Zero)
                        return false;

                    mt.FnPresent = Vtbl<ScPresentFn>(mt.SwapChain, 8);
                    Guid gTex = IID_ID3D11Texture2D;
                    IntPtr backBuf;
                    if (Vtbl<ScGetBufferFn>(mt.SwapChain, 9)(mt.SwapChain, 0, ref gTex, out backBuf) != 0 || backBuf == IntPtr.Zero)
                        return false;
                    try
                    {
                        if (fnCreateRtv(_d3dDev, backBuf, IntPtr.Zero, out mt.BackBufRtv) != 0 || mt.BackBufRtv == IntPtr.Zero)
                            return false;
                    }
                    finally { Marshal.Release(backBuf); }

                    mt.Host = new HostWindow(b);
                    if (fnCreateTarget(_dcompDev, mt.Host.Handle, true, out mt.DCompTarget) != 0 || mt.DCompTarget == IntPtr.Zero)
                        return false;
                    if (fnCreateVisual(_dcompDev, out mt.Visual) != 0 || mt.Visual == IntPtr.Zero)
                        return false;

                    Vtbl<VisualSetPtrFn>(mt.Visual, 15)(mt.Visual, mt.SwapChain);
                    Vtbl<TargetSetRootFn>(mt.DCompTarget, 3)(mt.DCompTarget, mt.Visual);
                }

                // Bind static pipeline state once
                _fnSetTopo(_d3dCtx, D3D11_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
                _fnVsSet(_d3dCtx, _vs, IntPtr.Zero, 0);
                _fnPsSet(_d3dCtx, _ps, IntPtr.Zero, 0);
                IntPtr samp = _sampler;
                _fnPsSetSamp(_d3dCtx, 0, 1, ref samp);
                IntPtr cb = _cbuf;
                _fnPsSetCb(_d3dCtx, 0, 1, ref cb);

                return true;
            }
            catch (Exception ex)
            {
                LastError = "ex:" + ex.GetType().Name + ":" + ex.Message;
                return false;
            }
        }

        private bool CreateShadersAndBuffers()
        {
            IntPtr vsBlob = IntPtr.Zero, psBlob = IntPtr.Zero, errBlob = IntPtr.Zero;
            try
            {
                int hrc = D3DCompile(VsSource, (UIntPtr)Encoding.ASCII.GetByteCount(VsSource), null, IntPtr.Zero, IntPtr.Zero,
                    "main", "vs_4_0", 0, 0, out vsBlob, out errBlob);
                if (hrc != 0 || vsBlob == IntPtr.Zero) { LastError = "VSCompile:0x" + hrc.ToString("X8"); return false; }
                Release(ref errBlob);

                hrc = D3DCompile(PsSource, (UIntPtr)Encoding.ASCII.GetByteCount(PsSource), null, IntPtr.Zero, IntPtr.Zero,
                    "main", "ps_4_0", 0, 0, out psBlob, out errBlob);
                if (hrc != 0 || psBlob == IntPtr.Zero) { LastError = "PSCompile:0x" + hrc.ToString("X8"); return false; }
                Release(ref errBlob);

                DevCreateShaderFn fnCreateVs = Vtbl<DevCreateShaderFn>(_d3dDev, 12);
                DevCreateShaderFn fnCreatePs = Vtbl<DevCreateShaderFn>(_d3dDev, 15);
                IntPtr vsPtr = Vtbl<BlobGetPtrFn>(vsBlob, 3)(vsBlob);
                UIntPtr vsSz = Vtbl<BlobGetSizeFn>(vsBlob, 4)(vsBlob);
                if (fnCreateVs(_d3dDev, vsPtr, vsSz, IntPtr.Zero, out _vs) != 0 || _vs == IntPtr.Zero)
                    return false;

                IntPtr psPtr = Vtbl<BlobGetPtrFn>(psBlob, 3)(psBlob);
                UIntPtr psSz = Vtbl<BlobGetSizeFn>(psBlob, 4)(psBlob);
                if (fnCreatePs(_d3dDev, psPtr, psSz, IntPtr.Zero, out _ps) != 0 || _ps == IntPtr.Zero)
                    return false;

                D3D11_BUFFER_DESC bd = new D3D11_BUFFER_DESC
                {
                    ByteWidth = 32,
                    Usage = D3D11_USAGE_DEFAULT,
                    BindFlags = D3D11_BIND_CONSTANT_BUFFER
                };
                if (Vtbl<DevCreateBufferFn>(_d3dDev, 3)(_d3dDev, ref bd, IntPtr.Zero, out _cbuf) != 0 || _cbuf == IntPtr.Zero)
                    return false;

                D3D11_SAMPLER_DESC sd = new D3D11_SAMPLER_DESC
                {
                    Filter = D3D11_FILTER_MIN_MAG_MIP_POINT,
                    AddressU = D3D11_TEXTURE_ADDRESS_CLAMP,
                    AddressV = D3D11_TEXTURE_ADDRESS_CLAMP,
                    AddressW = D3D11_TEXTURE_ADDRESS_CLAMP,
                    ComparisonFunc = D3D11_COMPARISON_NEVER,
                    MaxLOD = float.MaxValue
                };
                if (Vtbl<DevCreateSamplerFn>(_d3dDev, 23)(_d3dDev, ref sd, out _sampler) != 0 || _sampler == IntPtr.Zero)
                    return false;

                return true;
            }
            finally
            {
                Release(ref errBlob);
                Release(ref psBlob);
                Release(ref vsBlob);
            }
        }

        public void RenderFrame(float virtualOriginX, float virtualOriginY, float radius, float featherPx, Color accent, float rimAlpha, bool waitCommit)
        {
            float ar = accent.R / 255f;
            float ag = accent.G / 255f;
            float ab = accent.B / 255f;

            for (int i = 0; i < _targets.Count; i++)
            {
                MonitorTarget mt = _targets[i];
                RevealConstants c = new RevealConstants
                {
                    OriginX = virtualOriginX - mt.Bounds.X,
                    OriginY = virtualOriginY - mt.Bounds.Y,
                    Radius = radius,
                    Feather = featherPx,
                    AccentR = ar,
                    AccentG = ag,
                    AccentB = ab,
                    RimAlpha = rimAlpha
                };

                GCHandle pin = GCHandle.Alloc(c, GCHandleType.Pinned);
                try { _fnUpdateBuf(_d3dCtx, _cbuf, 0, IntPtr.Zero, pin.AddrOfPinnedObject(), 0, 0); }
                finally { pin.Free(); }

                IntPtr rtv = mt.BackBufRtv;
                _fnSetRtv(_d3dCtx, 1, ref rtv, IntPtr.Zero);
                _fnClearRtv(_d3dCtx, rtv, ClearTransparent);

                D3D11_VIEWPORT vp = new D3D11_VIEWPORT
                {
                    TopLeftX = 0f,
                    TopLeftY = 0f,
                    Width = mt.Bounds.Width,
                    Height = mt.Bounds.Height,
                    MinDepth = 0f,
                    MaxDepth = 1f
                };
                _fnSetVp(_d3dCtx, 1, ref vp);

                IntPtr srv = mt.OldSrv;
                _fnPsSetSrv(_d3dCtx, 0, 1, ref srv);
                _fnDraw(_d3dCtx, 3, 0);
                mt.FnPresent(mt.SwapChain, 0, 0);
            }

            _fnCommit(_dcompDev);
            if (waitCommit && _fnWait != null)
            {
                try { _fnWait(_dcompDev); } catch { }
            }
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
            for (int i = 0; i < _targets.Count; i++)
                _targets[i].Dispose();
            _targets.Clear();

            Release(ref _sampler);
            Release(ref _cbuf);
            Release(ref _ps);
            Release(ref _vs);
            Release(ref _dcompDev);
            Release(ref _dxgiFactory2);
            Release(ref _dxgiAdapter);
            Release(ref _dxgiDev);
            Release(ref _d3dCtx);
            Release(ref _d3dDev);
        }
    }
}
