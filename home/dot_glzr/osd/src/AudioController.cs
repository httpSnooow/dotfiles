using System;
using System.Runtime.InteropServices;

namespace GlazeOsd
{
    public sealed class AudioController : IDisposable
    {
        private const int ERender = 0;
        private const int ECapture = 1;
        private const int ERoleMultimedia = 1;
        private const int ERoleCommunications = 2;
        private const int ClsctxAll = 23;
        private static readonly Guid IidAudioEndpointVolume = new Guid("5CDF2C82-841E-4546-9722-0CF74078229A");
        private static readonly Guid SelfEventContext = new Guid("A4F7B8C1-3D2E-4F5A-9B6C-1E2D3C4B5A69");

        public event Action<int, bool> VolumeChanged;
        public event Action<bool> MicMuteChanged;

        private readonly object _sync = new object();
        private IMMDeviceEnumerator _enumerator;
        private IMMDevice _device;
        private IAudioEndpointVolume _endpoint;
        private EndpointVolumeCallback _volCallback;
        private IMMDevice _micDevice;
        private IAudioEndpointVolume _micEndpoint;
        private MicVolumeCallback _micCallback;
        private DeviceNotificationClient _devCallback;
        private bool _disposed;

        public AudioController()
        {
            try
            {
                _enumerator = (IMMDeviceEnumerator)new MMDeviceEnumeratorComObject();
                _devCallback = new DeviceNotificationClient(this);
                _enumerator.RegisterEndpointNotificationCallback(_devCallback);
                BindDefaultDevice();
                BindDefaultMic();
            }
            catch
            {
            }
        }

        public bool GetState(out int percent, out bool muted)
        {
            percent = 0;
            muted = false;
            lock (_sync)
            {
                if (_endpoint == null) return false;
                try
                {
                    float scalar;
                    _endpoint.GetMasterVolumeLevelScalar(out scalar);
                    bool isMuted;
                    _endpoint.GetMute(out isMuted);
                    percent = (int)Math.Round(OsdTheme.ClampVolume(scalar) * 100.0);
                    muted = isMuted;
                    return true;
                }
                catch
                {
                    return false;
                }
            }
        }

        public bool StepVolume(float delta, out int percent, out bool muted)
        {
            percent = 0;
            muted = false;
            lock (_sync)
            {
                if (_endpoint == null)
                {
                    BindDefaultDevice();
                    if (_endpoint == null) return false;
                }
                try
                {
                    float cur;
                    _endpoint.GetMasterVolumeLevelScalar(out cur);
                    float next = OsdTheme.StepVolume(cur, delta);
                    Guid ctx = SelfEventContext;
                    _endpoint.SetMasterVolumeLevelScalar(next, ref ctx);
                    bool isMuted;
                    _endpoint.GetMute(out isMuted);
                    if (isMuted && delta > 0f)
                    {
                        _endpoint.SetMute(false, ref ctx);
                        isMuted = false;
                    }
                    percent = (int)Math.Round(next * 100.0);
                    muted = isMuted;
                    return true;
                }
                catch
                {
                    return false;
                }
            }
        }

        public bool ToggleMute(out int percent, out bool muted)
        {
            percent = 0;
            muted = false;
            lock (_sync)
            {
                if (_endpoint == null)
                {
                    BindDefaultDevice();
                    if (_endpoint == null) return false;
                }
                try
                {
                    bool curMuted;
                    _endpoint.GetMute(out curMuted);
                    bool nextMuted = !curMuted;
                    Guid ctx = SelfEventContext;
                    _endpoint.SetMute(nextMuted, ref ctx);
                    float scalar;
                    _endpoint.GetMasterVolumeLevelScalar(out scalar);
                    percent = (int)Math.Round(OsdTheme.ClampVolume(scalar) * 100.0);
                    muted = nextMuted;
                    return true;
                }
                catch
                {
                    return false;
                }
            }
        }

        public bool ToggleMicMute(out bool muted)
        {
            muted = false;
            lock (_sync)
            {
                if (_micEndpoint == null)
                {
                    BindDefaultMic();
                    if (_micEndpoint == null) return false;
                }
                try
                {
                    bool curMuted;
                    _micEndpoint.GetMute(out curMuted);
                    bool nextMuted = !curMuted;
                    Guid ctx = SelfEventContext;
                    _micEndpoint.SetMute(nextMuted, ref ctx);
                    muted = nextMuted;
                    return true;
                }
                catch
                {
                    return false;
                }
            }
        }

        private void BindDefaultMic()
        {
            lock (_sync)
            {
                ReleaseMicEndpoint();
                if (_enumerator == null) return;
                try
                {
                    IMMDevice dev = null;
                    try { _enumerator.GetDefaultAudioEndpoint(ECapture, ERoleCommunications, out dev); } catch { dev = null; }
                    if (dev == null)
                    {
                        try { _enumerator.GetDefaultAudioEndpoint(ECapture, ERoleMultimedia, out dev); } catch { dev = null; }
                    }
                    if (dev == null) return;
                    _micDevice = dev;
                    object obj;
                    Guid iid = IidAudioEndpointVolume;
                    _micDevice.Activate(ref iid, ClsctxAll, IntPtr.Zero, out obj);
                    if (obj == null) return;
                    _micEndpoint = (IAudioEndpointVolume)obj;
                    _micCallback = new MicVolumeCallback(this);
                    _micEndpoint.RegisterControlChangeNotify(_micCallback);
                }
                catch
                {
                    ReleaseMicEndpoint();
                }
            }
        }

        private void ReleaseMicEndpoint()
        {
            if (_micEndpoint != null)
            {
                try
                {
                    if (_micCallback != null)
                        _micEndpoint.UnregisterControlChangeNotify(_micCallback);
                }
                catch { }
                try { Marshal.ReleaseComObject(_micEndpoint); } catch { }
                _micEndpoint = null;
                _micCallback = null;
            }
            if (_micDevice != null)
            {
                try { Marshal.ReleaseComObject(_micDevice); } catch { }
                _micDevice = null;
            }
        }

        private void OnExternalMicNotify(Guid eventContext, bool muted)
        {
            if (eventContext == SelfEventContext)
                return;
            Action<bool> handler = MicMuteChanged;
            if (handler != null)
                handler(muted);
        }

        private void OnDefaultMicChangedInternal()
        {
            System.Threading.ThreadPool.QueueUserWorkItem(delegate { BindDefaultMic(); });
        }

        private void BindDefaultDevice()
        {
            lock (_sync)
            {
                ReleaseEndpoint();
                if (_enumerator == null) return;
                try
                {
                    IMMDevice dev;
                    _enumerator.GetDefaultAudioEndpoint(ERender, ERoleMultimedia, out dev);
                    if (dev == null) return;
                    _device = dev;
                    object obj;
                    Guid iid = IidAudioEndpointVolume;
                    _device.Activate(ref iid, ClsctxAll, IntPtr.Zero, out obj);
                    if (obj == null) return;
                    _endpoint = (IAudioEndpointVolume)obj;
                    _volCallback = new EndpointVolumeCallback(this);
                    _endpoint.RegisterControlChangeNotify(_volCallback);
                }
                catch
                {
                    ReleaseEndpoint();
                }
            }
        }

        private void ReleaseEndpoint()
        {
            if (_endpoint != null)
            {
                try
                {
                    if (_volCallback != null)
                        _endpoint.UnregisterControlChangeNotify(_volCallback);
                }
                catch { }
                try { Marshal.ReleaseComObject(_endpoint); } catch { }
                _endpoint = null;
                _volCallback = null;
            }
            if (_device != null)
            {
                try { Marshal.ReleaseComObject(_device); } catch { }
                _device = null;
            }
        }

        private void OnExternalNotify(Guid eventContext, float scalar, bool muted)
        {
            if (eventContext == SelfEventContext)
                return;
            int pct = (int)Math.Round(OsdTheme.ClampVolume(scalar) * 100.0);
            Action<int, bool> handler = VolumeChanged;
            if (handler != null)
                handler(pct, muted);
        }

        private void OnDefaultDeviceChangedInternal()
        {
            System.Threading.ThreadPool.QueueUserWorkItem(delegate { BindDefaultDevice(); });
        }

        public void Dispose()
        {
            lock (_sync)
            {
                if (_disposed) return;
                _disposed = true;
                ReleaseEndpoint();
                ReleaseMicEndpoint();
                if (_enumerator != null)
                {
                    try
                    {
                        if (_devCallback != null)
                            _enumerator.UnregisterEndpointNotificationCallback(_devCallback);
                    }
                    catch { }
                    try { Marshal.ReleaseComObject(_enumerator); } catch { }
                    _enumerator = null;
                    _devCallback = null;
                }
            }
        }

        [ComVisible(true)]
        [ClassInterface(ClassInterfaceType.None)]
        private sealed class EndpointVolumeCallback : IAudioEndpointVolumeCallback
        {
            private readonly AudioController _owner;
            public EndpointVolumeCallback(AudioController owner) { _owner = owner; }

            public void OnNotify(IntPtr notifyDataPtr)
            {
                if (notifyDataPtr == IntPtr.Zero) return;
                try
                {
                    AudioVolumeNotificationData data = (AudioVolumeNotificationData)Marshal.PtrToStructure(
                        notifyDataPtr,
                        typeof(AudioVolumeNotificationData));
                    _owner.OnExternalNotify(data.EventContext, data.MasterVolume, data.Muted != 0);
                }
                catch
                {
                }
            }
        }

        [ComVisible(true)]
        [ClassInterface(ClassInterfaceType.None)]
        private sealed class MicVolumeCallback : IAudioEndpointVolumeCallback
        {
            private readonly AudioController _owner;
            public MicVolumeCallback(AudioController owner) { _owner = owner; }

            public void OnNotify(IntPtr notifyDataPtr)
            {
                if (notifyDataPtr == IntPtr.Zero) return;
                try
                {
                    AudioVolumeNotificationData data = (AudioVolumeNotificationData)Marshal.PtrToStructure(
                        notifyDataPtr,
                        typeof(AudioVolumeNotificationData));
                    _owner.OnExternalMicNotify(data.EventContext, data.Muted != 0);
                }
                catch
                {
                }
            }
        }

        [ComVisible(true)]
        [ClassInterface(ClassInterfaceType.None)]
        private sealed class DeviceNotificationClient : IMMNotificationClient
        {
            private readonly AudioController _owner;
            public DeviceNotificationClient(AudioController owner) { _owner = owner; }
            public void OnDeviceStateChanged(string deviceId, int newState) { }
            public void OnDeviceAdded(string pwstrDeviceId) { }
            public void OnDeviceRemoved(string deviceId) { }
            public void OnDefaultDeviceChanged(int flow, int role, string defaultDeviceId)
            {
                if (flow == ERender && role == ERoleMultimedia)
                    _owner.OnDefaultDeviceChangedInternal();
                else if (flow == ECapture && (role == ERoleCommunications || role == ERoleMultimedia))
                    _owner.OnDefaultMicChangedInternal();
            }
            public void OnPropertyValueChanged(string pwstrDeviceId, PropertyKey key) { }
        }

        [StructLayout(LayoutKind.Sequential)]
        private struct AudioVolumeNotificationData
        {
            public Guid EventContext;
            public int Muted;
            public float MasterVolume;
            public uint Channels;
            public float ChannelVolume0;
        }

        [StructLayout(LayoutKind.Sequential)]
        public struct PropertyKey
        {
            public Guid fmtid;
            public int pid;
        }

        [ComImport]
        [Guid("BCDE0395-E52F-467C-8E3D-C4579291692E")]
        private class MMDeviceEnumeratorComObject { }

        [Guid("A95664D2-9614-4F35-A746-DE8DB63617E6")]
        [InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        private interface IMMDeviceEnumerator
        {
            void EnumAudioEndpoints(int dataFlow, int dwStateMask, out IntPtr ppDevices);
            void GetDefaultAudioEndpoint(int dataFlow, int role, out IMMDevice ppEndpoint);
            void GetDevice(string pwstrId, out IMMDevice ppDevice);
            void RegisterEndpointNotificationCallback(IMMNotificationClient pClient);
            void UnregisterEndpointNotificationCallback(IMMNotificationClient pClient);
        }

        [Guid("7991EEC9-7E89-4D85-8390-6C703CEC60C0")]
        [InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        private interface IMMNotificationClient
        {
            void OnDeviceStateChanged([MarshalAs(UnmanagedType.LPWStr)] string deviceId, int newState);
            void OnDeviceAdded([MarshalAs(UnmanagedType.LPWStr)] string pwstrDeviceId);
            void OnDeviceRemoved([MarshalAs(UnmanagedType.LPWStr)] string deviceId);
            void OnDefaultDeviceChanged(int flow, int role, [MarshalAs(UnmanagedType.LPWStr)] string defaultDeviceId);
            void OnPropertyValueChanged([MarshalAs(UnmanagedType.LPWStr)] string pwstrDeviceId, PropertyKey key);
        }

        [Guid("D666063F-1587-4E43-81F1-B948E807363F")]
        [InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        private interface IMMDevice
        {
            void Activate(ref Guid iid, int dwClsCtx, IntPtr pActivationParams, [MarshalAs(UnmanagedType.IUnknown)] out object ppInterface);
        }

        [Guid("657804FA-D6AD-4496-8A60-352752AF4F89")]
        [InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        private interface IAudioEndpointVolumeCallback
        {
            void OnNotify(IntPtr pNotify);
        }

        [Guid("5CDF2C82-841E-4546-9722-0CF74078229A")]
        [InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        private interface IAudioEndpointVolume
        {
            void RegisterControlChangeNotify(IAudioEndpointVolumeCallback pNotify);
            void UnregisterControlChangeNotify(IAudioEndpointVolumeCallback pNotify);
            void GetChannelCount(out uint pnChannelCount);
            void SetMasterVolumeLevel(float fLevelDB, ref Guid pguidEventContext);
            void SetMasterVolumeLevelScalar(float fLevel, ref Guid pguidEventContext);
            void GetMasterVolumeLevel(out float pfLevelDB);
            void GetMasterVolumeLevelScalar(out float pfLevel);
            void SetChannelVolumeLevel(uint nChannel, float fLevelDB, ref Guid pguidEventContext);
            void SetChannelVolumeLevelScalar(uint nChannel, float fLevel, ref Guid pguidEventContext);
            void GetChannelVolumeLevel(uint nChannel, out float pfLevelDB);
            void GetChannelVolumeLevelScalar(uint nChannel, out float pfLevel);
            void SetMute([MarshalAs(UnmanagedType.Bool)] bool bMute, ref Guid pguidEventContext);
            void GetMute([MarshalAs(UnmanagedType.Bool)] out bool pbMute);
        }
    }
}
