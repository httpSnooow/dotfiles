/*
 * Ultra-lightweight pure-Win32 watchdog for glazewm-daemon.exe.
 *
 * Uses ~1.5 MB RAM and 0% idle CPU by blocking in the kernel on
 * WaitForMultipleObjects({hDaemonProcess, hStopEvent}, INFINITE).
 *
 * Lifecycle:
 *   - Enforces singleton via Local\GlazeWMDaemon_Watchdog.
 *   - Resets Local\GlazeWMDaemon_StopEvent on start, spawns glazewm-daemon.exe.
 *   - Exits cleanly when Local\GlazeWMDaemon_StopEvent is signaled (glazewm-daemon.exe --stop).
 *   - Exits cleanly if glazewm.exe is no longer running when the child exits.
 *   - Otherwise logs the unexpected exit to daemon.log and restarts with exponential backoff
 *     (1s -> 2s -> 4s -> 8s -> 15s, circuit-breaker after 10 rapid crashes < 30s uptime).
 */
#ifndef UNICODE
#define UNICODE
#endif
#ifndef _UNICODE
#define _UNICODE
#endif
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <tlhelp32.h>
#include <stdio.h>

#define WATCHDOG_MUTEX_NAME L"Local\\GlazeWMDaemon_Watchdog"
#define STOP_EVENT_NAME     L"Local\\GlazeWMDaemon_StopEvent"

#define INITIAL_BACKOFF_MS  1000
#define MAX_BACKOFF_MS      15000
#define HEALTHY_UPTIME_MS   30000
#define MAX_RAPID_CRASHES   10

static void append_log(const wchar_t *log_path, const char *msg) {
    HANDLE h = CreateFileW(log_path, FILE_APPEND_DATA, FILE_SHARE_READ | FILE_SHARE_WRITE,
                           NULL, OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
    if (h == INVALID_HANDLE_VALUE) return;

    SYSTEMTIME st;
    GetLocalTime(&st);
    char line[512];
    int n = _snprintf(line, sizeof(line) - 1, "%04d-%02d-%02d %02d:%02d:%02d.%03d [watchdog] %s\r\n",
                      st.wYear, st.wMonth, st.wDay, st.wHour, st.wMinute, st.wSecond, st.wMilliseconds, msg);
    if (n > 0) {
        DWORD written = 0;
        WriteFile(h, line, (DWORD)n, &written, NULL);
    }
    CloseHandle(h);
}

static int is_process_running(const wchar_t *target_exe) {
    HANDLE snap = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0);
    if (snap == INVALID_HANDLE_VALUE) return 1; /* fail-open if snapshot unavailable */

    PROCESSENTRY32W pe;
    pe.dwSize = sizeof(pe);
    int found = 0;
    if (Process32FirstW(snap, &pe)) {
        do {
            if (_wcsicmp(pe.szExeFile, target_exe) == 0) {
                found = 1;
                break;
            }
        } while (Process32NextW(snap, &pe));
    }
    CloseHandle(snap);
    return found;
}

static void get_exe_dir(wchar_t *out_dir, size_t cap) {
    DWORD len = GetModuleFileNameW(NULL, out_dir, (DWORD)cap);
    if (len == 0 || len >= cap) {
        out_dir[0] = L'\0';
        return;
    }
    for (DWORD i = len; i > 0; i--) {
        if (out_dir[i - 1] == L'\\' || out_dir[i - 1] == L'/') {
            out_dir[i] = L'\0';
            return;
        }
    }
    out_dir[0] = L'\0';
}

int WINAPI wWinMain(HINSTANCE hInst, HINSTANCE hPrev, LPWSTR lpCmdLine, int nShowCmd) {
    (void)hInst; (void)hPrev; (void)nShowCmd;

    HANDLE hMutex = CreateMutexW(NULL, TRUE, WATCHDOG_MUTEX_NAME);
    if (!hMutex) return 1;
    if (GetLastError() == ERROR_ALREADY_EXISTS) {
        CloseHandle(hMutex);
        return 0;
    }

    HANDLE hStop = CreateEventW(NULL, TRUE, FALSE, STOP_EVENT_NAME);
    if (!hStop) {
        ReleaseMutex(hMutex);
        CloseHandle(hMutex);
        return 1;
    }
    ResetEvent(hStop);

    wchar_t dir[MAX_PATH];
    get_exe_dir(dir, MAX_PATH);
    if (!dir[0]) {
        CloseHandle(hStop);
        ReleaseMutex(hMutex);
        CloseHandle(hMutex);
        return 1;
    }

    wchar_t daemon_exe[MAX_PATH];
    wchar_t log_path[MAX_PATH];
    _snwprintf(daemon_exe, MAX_PATH, L"%lsglazewm-daemon.exe", dir);
    daemon_exe[MAX_PATH - 1] = L'\0';
    _snwprintf(log_path, MAX_PATH, L"%lsdaemon.log", dir);
    log_path[MAX_PATH - 1] = L'\0';

    DWORD backoff_ms = INITIAL_BACKOFF_MS;
    int rapid_crashes = 0;

    for (;;) {
        if (WaitForSingleObject(hStop, 0) == WAIT_OBJECT_0) {
            break;
        }

        wchar_t cmd[2048];
        if (lpCmdLine && lpCmdLine[0]) {
            _snwprintf(cmd, 2048, L"\"%ls\" %ls", daemon_exe, lpCmdLine);
        } else {
            _snwprintf(cmd, 2048, L"\"%ls\"", daemon_exe);
        }
        cmd[2047] = L'\0';

        STARTUPINFOW si;
        PROCESS_INFORMATION pi;
        ZeroMemory(&si, sizeof(si));
        ZeroMemory(&pi, sizeof(pi));
        si.cb = sizeof(si);
        si.dwFlags = STARTF_USESHOWWINDOW;
        si.wShowWindow = SW_HIDE;

        ULONGLONG start_tick = GetTickCount64();
        BOOL ok = CreateProcessW(
            daemon_exe,
            cmd,
            NULL,
            NULL,
            FALSE,
            CREATE_NO_WINDOW,
            NULL,
            dir,
            &si,
            &pi
        );

        if (!ok) {
            char buf[160];
            _snprintf(buf, sizeof(buf), "Failed to spawn glazewm-daemon.exe (err=%lu)", GetLastError());
            append_log(log_path, buf);
            rapid_crashes++;
            if (rapid_crashes >= MAX_RAPID_CRASHES) {
                append_log(log_path, "Circuit breaker tripped after repeated spawn failures; exiting.");
                break;
            }
            if (WaitForSingleObject(hStop, backoff_ms) == WAIT_OBJECT_0) break;
            backoff_ms = (backoff_ms * 2 > MAX_BACKOFF_MS) ? MAX_BACKOFF_MS : (backoff_ms * 2);
            continue;
        }

        CloseHandle(pi.hThread);

        HANDLE handles[2] = { pi.hProcess, hStop };
        DWORD wait_res = WaitForMultipleObjects(2, handles, FALSE, INFINITE);

        if (wait_res == WAIT_OBJECT_0 + 1) {
            /* StopEvent signaled: wait for daemon graceful exit */
            WaitForSingleObject(pi.hProcess, 4500);
            CloseHandle(pi.hProcess);
            break;
        }

        DWORD exit_code = 0;
        GetExitCodeProcess(pi.hProcess, &exit_code);
        CloseHandle(pi.hProcess);

        if (WaitForSingleObject(hStop, 0) == WAIT_OBJECT_0) {
            break;
        }

        if (!is_process_running(L"glazewm.exe")) {
            append_log(log_path, "glazewm.exe is not running; watchdog exiting cleanly.");
            break;
        }

        ULONGLONG uptime = GetTickCount64() - start_tick;
        if (uptime >= HEALTHY_UPTIME_MS) {
            backoff_ms = INITIAL_BACKOFF_MS;
            rapid_crashes = 0;
        } else {
            rapid_crashes++;
        }

        char buf[192];
        _snprintf(buf, sizeof(buf),
                  "glazewm-daemon.exe exited unexpectedly (code=%lu, uptime=%llums); restarting in %lums (%d/%d)",
                  exit_code, (unsigned long long)uptime, backoff_ms, rapid_crashes, MAX_RAPID_CRASHES);
        append_log(log_path, buf);

        if (rapid_crashes >= MAX_RAPID_CRASHES) {
            append_log(log_path, "Circuit breaker tripped after repeated rapid crashes; exiting.");
            break;
        }

        if (WaitForSingleObject(hStop, backoff_ms) == WAIT_OBJECT_0) {
            break;
        }
        backoff_ms = (backoff_ms * 2 > MAX_BACKOFF_MS) ? MAX_BACKOFF_MS : (backoff_ms * 2);
    }

    CloseHandle(hStop);
    ReleaseMutex(hMutex);
    CloseHandle(hMutex);
    return 0;
}
