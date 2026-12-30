using System;
using System.Collections.Generic;
using System.IO;
using System.Threading;

namespace GlazeDaemon
{
    public sealed class DaemonOptions
    {
        public static readonly string[] AllModules =
        {
            "focus-trail",
            "auto-tiling",
            "smart-focus",
            "scratchpad",
            "window-animations",
            "osd",
            "inactive-dim",
            "idle-daemon",
            "workspace-overview"
        };

        public bool StopOnly { get; set; }
        public bool StatusOnly { get; set; }
        public string GlzrRoot { get; set; }
        public HashSet<string> OnlyModules { get; private set; }
        public HashSet<string> ExcludeModules { get; private set; }

        public DaemonOptions()
        {
            OnlyModules = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            ExcludeModules = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
        }

        public static DaemonOptions Parse(string[] args, string defaultGlzrRoot)
        {
            DaemonOptions opts = new DaemonOptions { GlzrRoot = defaultGlzrRoot };
            if (args == null)
                return opts;

            for (int i = 0; i < args.Length; i++)
            {
                string a = (args[i] ?? string.Empty).Trim();
                if (string.Equals(a, "--stop", StringComparison.OrdinalIgnoreCase))
                {
                    opts.StopOnly = true;
                }
                else if (string.Equals(a, "--status", StringComparison.OrdinalIgnoreCase))
                {
                    opts.StatusOnly = true;
                }
                else if (a.StartsWith("--only=", StringComparison.OrdinalIgnoreCase))
                {
                    AddCsv(opts.OnlyModules, a.Substring("--only=".Length));
                }
                else if (string.Equals(a, "--only", StringComparison.OrdinalIgnoreCase) && i + 1 < args.Length)
                {
                    AddCsv(opts.OnlyModules, args[++i]);
                }
                else if (a.StartsWith("--exclude=", StringComparison.OrdinalIgnoreCase))
                {
                    AddCsv(opts.ExcludeModules, a.Substring("--exclude=".Length));
                }
                else if (string.Equals(a, "--exclude", StringComparison.OrdinalIgnoreCase) && i + 1 < args.Length)
                {
                    AddCsv(opts.ExcludeModules, args[++i]);
                }
                else if (a.StartsWith("--glzr-dir=", StringComparison.OrdinalIgnoreCase))
                {
                    opts.GlzrRoot = a.Substring("--glzr-dir=".Length);
                }
                else if (string.Equals(a, "--glzr-dir", StringComparison.OrdinalIgnoreCase) && i + 1 < args.Length)
                {
                    opts.GlzrRoot = args[++i];
                }
            }
            return opts;
        }

        public bool IsModuleEnabled(string moduleName)
        {
            if (string.IsNullOrWhiteSpace(moduleName))
                return false;
            if (ExcludeModules.Contains(moduleName))
                return false;
            if (OnlyModules.Count > 0)
                return OnlyModules.Contains(moduleName);
            return true;
        }

        private static void AddCsv(HashSet<string> target, string raw)
        {
            if (string.IsNullOrWhiteSpace(raw))
                return;
            string[] parts = raw.Split(new[] { ',' }, StringSplitOptions.RemoveEmptyEntries);
            for (int i = 0; i < parts.Length; i++)
            {
                string p = parts[i].Trim();
                if (p.Length > 0)
                    target.Add(p);
            }
        }
    }

    public sealed class ModuleSpec
    {
        public string Name { get; private set; }
        public Action<CancellationToken> Runner { get; private set; }

        public ModuleSpec(string name, Action<CancellationToken> runner)
        {
            Name = name;
            Runner = runner;
        }
    }

    public sealed class ModuleRuntimeState
    {
        public string Name;
        public string Status;
        public int Restarts;
        public string LastError;
    }

    public sealed class ModuleSupervisor : IDisposable
    {
        private readonly List<ModuleSpec> _specs;
        private readonly Action<string> _log;
        private readonly Action<Dictionary<string, ModuleRuntimeState>> _onStateChanged;
        private readonly int _initialBackoffMs;
        private readonly int _maxBackoffMs;
        private readonly object _gate = new object();
        private readonly Dictionary<string, ModuleRuntimeState> _states = new Dictionary<string, ModuleRuntimeState>(StringComparer.OrdinalIgnoreCase);
        private readonly List<Thread> _threads = new List<Thread>();
        private readonly CancellationTokenSource _cts = new CancellationTokenSource();
        private bool _started;
        private bool _disposed;

        public ModuleSupervisor(
            IEnumerable<ModuleSpec> specs,
            Action<string> log,
            Action<Dictionary<string, ModuleRuntimeState>> onStateChanged = null,
            int initialBackoffMs = 500,
            int maxBackoffMs = 5000)
        {
            _specs = new List<ModuleSpec>(specs);
            _log = log ?? delegate { };
            _onStateChanged = onStateChanged;
            _initialBackoffMs = Math.Max(10, initialBackoffMs);
            _maxBackoffMs = Math.Max(_initialBackoffMs, maxBackoffMs);

            for (int i = 0; i < _specs.Count; i++)
            {
                _states[_specs[i].Name] = new ModuleRuntimeState
                {
                    Name = _specs[i].Name,
                    Status = "pending",
                    Restarts = 0,
                    LastError = string.Empty
                };
            }
        }

        public void Start()
        {
            if (_started || _disposed)
                return;
            _started = true;

            for (int i = 0; i < _specs.Count; i++)
            {
                ModuleSpec spec = _specs[i];
                Thread t = new Thread((ThreadStart)delegate { RunModuleLoop(spec); });
                t.Name = "glazewm-mod-" + spec.Name;
                t.IsBackground = true;
                t.SetApartmentState(ApartmentState.STA);
                _threads.Add(t);
                t.Start();
            }
        }

        public void Stop(int joinTimeoutMs = 3000)
        {
            if (!_started)
                return;
            try { _cts.Cancel(); } catch { }
            int perThread = Math.Max(200, joinTimeoutMs / Math.Max(1, _threads.Count));
            for (int i = 0; i < _threads.Count; i++)
            {
                try
                {
                    if (_threads[i].IsAlive)
                        _threads[i].Join(perThread);
                }
                catch
                {
                }
            }
        }

        public Dictionary<string, ModuleRuntimeState> SnapshotStates()
        {
            lock (_gate)
            {
                Dictionary<string, ModuleRuntimeState> copy = new Dictionary<string, ModuleRuntimeState>(StringComparer.OrdinalIgnoreCase);
                foreach (KeyValuePair<string, ModuleRuntimeState> kv in _states)
                {
                    copy[kv.Key] = new ModuleRuntimeState
                    {
                        Name = kv.Value.Name,
                        Status = kv.Value.Status,
                        Restarts = kv.Value.Restarts,
                        LastError = kv.Value.LastError
                    };
                }
                return copy;
            }
        }

        private void UpdateState(string name, string status, int? restartsDelta = null, string lastError = null)
        {
            Dictionary<string, ModuleRuntimeState> snap;
            lock (_gate)
            {
                ModuleRuntimeState st;
                if (!_states.TryGetValue(name, out st))
                    return;
                st.Status = status;
                if (restartsDelta.HasValue)
                    st.Restarts += restartsDelta.Value;
                if (lastError != null)
                    st.LastError = lastError;
                snap = SnapshotStates();
                if (_onStateChanged != null)
                {
                    try { _onStateChanged(snap); } catch { }
                }
            }
        }

        private void RunModuleLoop(ModuleSpec spec)
        {
            CancellationToken ct = _cts.Token;
            int backoff = _initialBackoffMs;

            while (!ct.IsCancellationRequested)
            {
                UpdateState(spec.Name, "running");
                DateTime startedAt = DateTime.UtcNow;
                try
                {
                    spec.Runner(ct);
                    if (ct.IsCancellationRequested)
                        break;

                    // Clean early return (e.g., standalone instance already holds mutex) -> do not spin
                    UpdateState(spec.Name, "idle");
                    break;
                }
                catch (OperationCanceledException)
                {
                    break;
                }
                catch (Exception ex)
                {
                    string msg = ex.GetType().Name + ": " + ex.Message;
                    _log("[" + spec.Name + "] crashed (" + msg + "); restarting in " + backoff + "ms");
                    UpdateState(spec.Name, "restarting", 1, msg);

                    // Reset backoff if module stayed healthy for at least 15s
                    if ((DateTime.UtcNow - startedAt).TotalSeconds >= 15.0)
                        backoff = _initialBackoffMs;

                    if (ct.WaitHandle.WaitOne(backoff))
                        break;
                    backoff = Math.Min(backoff * 2, _maxBackoffMs);
                }
            }

            UpdateState(spec.Name, "stopped");
        }

        public void Dispose()
        {
            if (_disposed)
                return;
            _disposed = true;
            Stop();
            try { _cts.Dispose(); } catch { }
        }
    }
}
