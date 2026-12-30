/*
 * Ultra-fast pure-Win32 trigger for GlazeWM Workspace Overview (Alt+W).
 *
 * Posts WM_APP+3 to the resident overview module hosted in glazewm-daemon.exe
 * in <3ms, with automatic fallback to standalone glazewm-workspace-overview.exe
 * if the daemon is not running.
 */
#ifndef UNICODE
#define UNICODE
#endif
#ifndef _UNICODE
#define _UNICODE
#endif
#define WIN32_LEAN_AND_MEAN
#include <windows.h>

#define WM_OVERVIEW_CMD (WM_APP + 3)
#define IPC_WINDOW_TITLE L"GlazeWMWorkspaceOverview_IPC_Window"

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

static WPARAM parse_cmd(const wchar_t *arg, const wchar_t **out_fallback) {
    if (!arg || !arg[0] || ieq_prefix(arg, L"toggle")) {
        *out_fallback = L"toggle";
        return 1;
    }
    if (ieq_prefix(arg, L"grid")) {
        *out_fallback = L"grid";
        return 2;
    }
    if (ieq_prefix(arg, L"list") || ieq_prefix(arg, L"fuzzy")) {
        *out_fallback = L"list";
        return 3;
    }
    if (ieq_prefix(arg, L"close")) {
        *out_fallback = L"close";
        return 4;
    }
    *out_fallback = L"toggle";
    return 1;
}

static void launch_fallback(const wchar_t *arg) {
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

    wchar_t cmdline[MAX_PATH + 96];
    const wchar_t *exe_name = L"glazewm-workspace-overview.exe";
    int pos = 0;
    cmdline[pos++] = L'"';
    for (int i = 0; exe_path[i] && pos < MAX_PATH + 10; i++) cmdline[pos++] = exe_path[i];
    for (int i = 0; exe_name[i] && pos < MAX_PATH + 60; i++) cmdline[pos++] = exe_name[i];
    cmdline[pos++] = L'"';
    if (arg && arg[0]) {
        cmdline[pos++] = L' ';
        for (int i = 0; arg[i] && pos < MAX_PATH + 90; i++) cmdline[pos++] = arg[i];
    }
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

    const wchar_t *fallback = L"toggle";
    WPARAM cmd = parse_cmd(p, &fallback);

    HWND hwnd = FindWindowExW(HWND_MESSAGE, NULL, NULL, IPC_WINDOW_TITLE);
    if (hwnd != NULL && PostMessageW(hwnd, WM_OVERVIEW_CMD, cmd, 0)) {
        return 0;
    }

    if (cmd != 4) {
        launch_fallback(fallback);
    }
    return 0;
}
