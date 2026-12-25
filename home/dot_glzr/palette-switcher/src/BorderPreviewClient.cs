using System;
using System.Diagnostics;
using System.IO;
using System.Threading;

namespace GlazePaletteSwitcher
{
    public interface IBorderCommandRunner
    {
        void RunAsync(string exePath, string arguments);
        void RunSync(string exePath, string arguments, int timeoutMs);
    }

    internal sealed class ProcessBorderCommandRunner : IBorderCommandRunner
    {
        private readonly object _execGate = new object();

        public void RunAsync(string exePath, string arguments)
        {
            if (string.IsNullOrWhiteSpace(exePath) || !File.Exists(exePath))
                return;

            ThreadPool.QueueUserWorkItem(delegate
            {
                RunSync(exePath, arguments, 1500);
            });
        }

        public void RunSync(string exePath, string arguments, int timeoutMs)
        {
            if (string.IsNullOrWhiteSpace(exePath) || !File.Exists(exePath))
                return;

            lock (_execGate)
            {
                try
                {
                    ProcessStartInfo psi = new ProcessStartInfo
                    {
                        FileName = exePath,
                        Arguments = arguments ?? string.Empty,
                        UseShellExecute = false,
                        CreateNoWindow = true
                    };
                    using (Process proc = Process.Start(psi))
                    {
                        if (proc != null)
                            proc.WaitForExit(timeoutMs > 0 ? timeoutMs : 1500);
                    }
                }
                catch
                {
                }
            }
        }
    }

    public sealed class BorderPreviewClient : IDisposable
    {
        private readonly string _exePath;
        private readonly IBorderCommandRunner _runner;
        private readonly int _debounceMs;
        private readonly object _gate = new object();
        private readonly object _dispatchGate = new object();
        private readonly Timer _timer;
        private PalettePreset _pending;
        private string _lastSentKey;
        private int _generation;
        private bool _isDirty;
        private bool _confirmed;
        private bool _disposed;

        public bool IsDirty
        {
            get { lock (_gate) { return _isDirty; } }
        }

        public bool Confirmed
        {
            get { lock (_gate) { return _confirmed; } }
        }

        public BorderPreviewClient(string tackyBordersExePath, IBorderCommandRunner runner, int debounceMs)
        {
            _exePath = tackyBordersExePath ?? string.Empty;
            _runner = runner ?? new ProcessBorderCommandRunner();
            _debounceMs = debounceMs < 0 ? 0 : debounceMs;
            _timer = new Timer(OnTimerTick, null, Timeout.Infinite, Timeout.Infinite);
        }

        public void RequestPreview(PalettePreset preset)
        {
            if (preset == null)
                return;

            lock (_gate)
            {
                if (_disposed || _confirmed)
                    return;
                _pending = preset;
                _timer.Change(_debounceMs, Timeout.Infinite);
            }
        }

        public void CancelPending()
        {
            lock (_gate)
            {
                _generation++;
                _pending = null;
                if (!_disposed)
                    _timer.Change(Timeout.Infinite, Timeout.Infinite);
            }

            // Wait for any in-flight preview dispatch to complete before apply begins
            lock (_dispatchGate)
            {
            }
        }

        public void FlushPending()
        {
            string args = null;
            int myGen;
            lock (_gate)
            {
                if (_disposed || _confirmed || _pending == null)
                    return;

                _timer.Change(Timeout.Infinite, Timeout.Infinite);
                PalettePreset p = _pending;
                _pending = null;

                string c1 = ResolveStartHex(p);
                string c2 = ResolveEndHex(p);
                string key = c1 + "|" + c2;
                if (string.Equals(key, _lastSentKey, StringComparison.OrdinalIgnoreCase))
                    return;

                _lastSentKey = key;
                _isDirty = true;
                myGen = _generation;
                args = BuildSetColorArgs(p);
            }

            if (args != null)
            {
                lock (_dispatchGate)
                {
                    lock (_gate)
                    {
                        if (_disposed || _confirmed || _generation != myGen)
                            return;
                    }
                    _runner.RunAsync(_exePath, args);
                }
            }
        }

        public void MarkConfirmed()
        {
            lock (_gate)
            {
                _generation++;
                _confirmed = true;
                _pending = null;
                _isDirty = false;
                if (!_disposed)
                    _timer.Change(Timeout.Infinite, Timeout.Infinite);
            }
        }

        public void RestoreIfDirty()
        {
            bool shouldReload = false;
            lock (_gate)
            {
                _generation++;
                _pending = null;
                if (!_disposed)
                    _timer.Change(Timeout.Infinite, Timeout.Infinite);
                if (_isDirty && !_confirmed)
                {
                    _isDirty = false;
                    _lastSentKey = null;
                    shouldReload = true;
                }
            }

            if (shouldReload)
            {
                lock (_dispatchGate)
                {
                    // Synchronous reload ensures Main() exit never drops border restoration
                    _runner.RunSync(_exePath, "reload", 2000);
                }
            }
        }

        private static string ResolveStartHex(PalettePreset preset)
        {
            if (preset != null && PaletteColorMath.IsHex6(preset.BorderActiveStartHex))
                return preset.BorderActiveStartHex;
            if (preset != null && PaletteColorMath.IsHex6(preset.RoseHex))
                return preset.RoseHex;
            return "#fe8019";
        }

        private static string ResolveEndHex(PalettePreset preset)
        {
            if (preset != null && PaletteColorMath.IsHex6(preset.BorderActiveEndHex))
                return preset.BorderActiveEndHex;
            if (preset != null && string.Equals(preset.ChromeStyle, "mono", StringComparison.OrdinalIgnoreCase))
                return ResolveStartHex(preset);
            if (preset != null && PaletteColorMath.IsHex6(preset.IrisHex))
                return preset.IrisHex;
            return "#d3869b";
        }

        public static string BuildSetColorArgs(PalettePreset preset)
        {
            string c1 = ResolveStartHex(preset);
            string c2 = ResolveEndHex(preset);
            // Escape quotes for Win32 command-line parsing so JSON arrives intact at tacky-borders.exe
            string gradArg = "\"{\\\"colors\\\":[\\\"" + c1 + "\\\",\\\"" + c2 + "\\\"],\\\"direction\\\":\\\"45deg\\\"}\"";
            return "set-color --active " + gradArg + " --inactive " + gradArg;
        }

        private void OnTimerTick(object state)
        {
            FlushPending();
        }

        public void Dispose()
        {
            lock (_gate)
            {
                if (_disposed)
                    return;
                _disposed = true;
                _generation++;
                _pending = null;
                _timer.Dispose();
            }
        }
    }
}
