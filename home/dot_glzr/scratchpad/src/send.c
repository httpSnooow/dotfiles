/*
 * Ultra-fast pure-Win32 trigger for glazewm-scratchpad.exe --daemon.
 *
 * Supports generic scratchpad (toggle=1, stash=2) and Hyprland-style named
 * scratchpad slots (term=10, pad=11, btop=12) via WM_APP+2 in <5ms.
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

static int ieq_prefix(const wchar_t *a, const wchar_t *b) {
    while (*b) {
        wchar_t ca = *a;
        wchar_t cb = *b;
        if (ca >= L'A' && ca <= L'Z') ca = (wchar_t)(ca + 32);
        if (cb >= L'A' && cb <= L'Z') cb = (wchar_t)(cb + 32);
        if (ca != cb) return 0;
        a++;
        b++;
    }
    return (*a == L'\0' || *a == L' ' || *a == L'\t' || *a == L'"');
}

static WPARAM parse_action(const wchar_t *arg) {
    if (!arg || !arg[0]) return 1; /* default: toggle */
    if (ieq_prefix(arg, L"term")) return 10;
    if (ieq_prefix(arg, L"pad"))  return 11;
    if (ieq_prefix(arg, L"btop")) return 12;
    if (ieq_prefix(arg, L"toggle") || (arg[0] == L't' && arg[1] == L'\0')) return 1;
    if (ieq_prefix(arg, L"stash")  || (arg[0] == L's' && arg[1] == L'\0')) return 2;
    return 0;
}

static const wchar_t *action_name(WPARAM action) {
    switch (action) {
        case 1:  return L"toggle";
        case 2:  return L"stash";
        case 10: return L"term";
        case 11: return L"pad";
        case 12: return L"btop";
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
