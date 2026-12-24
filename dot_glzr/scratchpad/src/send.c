/*
 * Ultra-fast pure-Win32 trigger for glazewm-scratchpad.exe --daemon.
 *
 * Cold/warm .NET Framework CLR startup measured ~300-1500ms per keypress.
 * Posting WM_APP+2 to the resident daemon's HWND_MESSAGE window completes
 * in <5ms, with automatic fallback to glazewm-scratchpad.exe if the daemon
 * is not running.
 */
#ifndef UNICODE
#define UNICODE
#endif
#ifndef _UNICODE
#define _UNICODE
#endif
#define WIN32_LEAN_AND_MEAN
#include <windows.h>

#define WM_SCRATCHPAD (WM_APP + 2)
#define DAEMON_WINDOW_TITLE L"GlazeWMScratchpad_IPC_Window"

static WPARAM parse_action(const wchar_t *arg) {
    if (!arg || !arg[0]) return 1; /* default: toggle */
    wchar_t c = arg[0];
    if (c == L't' || c == L'T') return 1; /* toggle */
    if (c == L's' || c == L'S') return 2; /* stash */
    return 0;
}

static const wchar_t *action_name(WPARAM action) {
    switch (action) {
        case 1: return L"toggle";
        case 2: return L"stash";
        default: return NULL;
    }
}

static void launch_fallback(const wchar_t *action_arg) {
    wchar_t exe_path[MAX_PATH];
    DWORD len = GetModuleFileNameW(NULL, exe_path, MAX_PATH);
    if (len == 0 || len >= MAX_PATH) return;

    wchar_t *last_sep = NULL;
    for (DWORD i = 0; i < len; i++) {
        if (exe_path[i] == L'\\' || exe_path[i] == L'/') {
            last_sep = &exe_path[i];
        }
    }
    if (!last_sep) return;
    *(last_sep + 1) = L'\0';

    wchar_t cmdline[MAX_PATH + 64];
    const wchar_t *daemon_name = L"glazewm-scratchpad.exe";
    int pos = 0;
    cmdline[pos++] = L'"';
    for (int i = 0; exe_path[i] && pos < MAX_PATH + 10; i++) cmdline[pos++] = exe_path[i];
    for (int i = 0; daemon_name[i] && pos < MAX_PATH + 40; i++) cmdline[pos++] = daemon_name[i];
    cmdline[pos++] = L'"';
    cmdline[pos++] = L' ';
    for (int i = 0; action_arg[i] && pos < MAX_PATH + 60; i++) cmdline[pos++] = action_arg[i];
    cmdline[pos] = L'\0';

    STARTUPINFOW si;
    PROCESS_INFORMATION pi;
    ZeroMemory(&si, sizeof(si));
    ZeroMemory(&pi, sizeof(pi));
    si.cb = sizeof(si);
    si.dwFlags = STARTF_USESHOWWINDOW;
    si.wShowWindow = SW_HIDE;

    if (CreateProcessW(NULL, cmdline, NULL, NULL, FALSE, CREATE_NO_WINDOW, NULL, NULL, &si, &pi)) {
        CloseHandle(pi.hThread);
        CloseHandle(pi.hProcess);
    }
}

int WINAPI wWinMain(HINSTANCE hInst, HINSTANCE hPrev, LPWSTR lpCmdLine, int nShowCmd) {
    (void)hInst;
    (void)hPrev;
    (void)nShowCmd;

    const wchar_t *p = lpCmdLine ? lpCmdLine : L"";
    while (*p == L' ' || *p == L'\t' || *p == L'"') p++;

    WPARAM action = parse_action(p);
    if (action == 0) return 1;

    HWND hwnd = FindWindowExW(HWND_MESSAGE, NULL, NULL, DAEMON_WINDOW_TITLE);
    if (hwnd != NULL && PostMessageW(hwnd, WM_SCRATCHPAD, action, 0)) {
        return 0;
    }

    const wchar_t *canonical = action_name(action);
    if (canonical) {
        launch_fallback(canonical);
    }
    return 0;
}
