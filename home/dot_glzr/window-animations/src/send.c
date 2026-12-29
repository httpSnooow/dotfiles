/*
 * Ultra-fast pure-Win32 trigger for glazewm-window-animations.exe daemon.
 *
 * Posts WM_APP+1 (move direction) or WM_APP+2 (workspace slide) to the resident
 * daemon's HWND_MESSAGE window in <5ms, with automatic fallback to
 * glazewm-window-animations.exe if the daemon is not running.
 */
#ifndef UNICODE
#define UNICODE
#endif
#ifndef _UNICODE
#define _UNICODE
#endif
#define WIN32_LEAN_AND_MEAN
#include <windows.h>

#define WM_MOVE_ANIM (WM_APP + 1)
#define WM_WS_ANIM   (WM_APP + 2)
#define DAEMON_WINDOW_TITLE L"GlazeWMWindowAnimations_IPC_Window"

#define WS_NEXT   101
#define WS_PREV   102
#define WS_RECENT 103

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

static int parse_command(const wchar_t *arg, UINT *out_msg, WPARAM *out_wparam, const wchar_t **out_fallback) {
    if (!arg || !arg[0]) return 0;

    if (ieq_prefix(arg, L"left") || (arg[0] == L'l' && arg[1] == L'\0')) {
        *out_msg = WM_MOVE_ANIM; *out_wparam = 1; *out_fallback = L"left"; return 1;
    }
    if (ieq_prefix(arg, L"right") || (arg[0] == L'r' && arg[1] == L'\0')) {
        *out_msg = WM_MOVE_ANIM; *out_wparam = 2; *out_fallback = L"right"; return 1;
    }
    if (ieq_prefix(arg, L"up") || (arg[0] == L'u' && arg[1] == L'\0')) {
        *out_msg = WM_MOVE_ANIM; *out_wparam = 3; *out_fallback = L"up"; return 1;
    }
    if (ieq_prefix(arg, L"down") || (arg[0] == L'd' && arg[1] == L'\0')) {
        *out_msg = WM_MOVE_ANIM; *out_wparam = 4; *out_fallback = L"down"; return 1;
    }

    if (ieq_prefix(arg, L"next") || ieq_prefix(arg, L"ws-next")) {
        *out_msg = WM_WS_ANIM; *out_wparam = WS_NEXT; *out_fallback = L"next"; return 1;
    }
    if (ieq_prefix(arg, L"prev") || ieq_prefix(arg, L"ws-prev")) {
        *out_msg = WM_WS_ANIM; *out_wparam = WS_PREV; *out_fallback = L"prev"; return 1;
    }
    if (ieq_prefix(arg, L"recent") || ieq_prefix(arg, L"ws-recent")) {
        *out_msg = WM_WS_ANIM; *out_wparam = WS_RECENT; *out_fallback = L"recent"; return 1;
    }

    const wchar_t *digit = NULL;
    if ((arg[0] == L'w' || arg[0] == L'W') && (arg[1] == L's' || arg[1] == L'S') &&
        arg[2] >= L'1' && arg[2] <= L'9' && (arg[3] == L'\0' || arg[3] == L' ' || arg[3] == L'"')) {
        digit = &arg[2];
    } else if (arg[0] >= L'1' && arg[0] <= L'9' && (arg[1] == L'\0' || arg[1] == L' ' || arg[1] == L'"')) {
        digit = &arg[0];
    }

    if (digit) {
        static const wchar_t *ws_names[9] = { L"ws1", L"ws2", L"ws3", L"ws4", L"ws5", L"ws6", L"ws7", L"ws8", L"ws9" };
        int idx = (*digit - L'1');
        *out_msg = WM_WS_ANIM;
        *out_wparam = (WPARAM)(idx + 1);
        *out_fallback = ws_names[idx];
        return 1;
    }

    return 0;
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

    wchar_t cmdline[MAX_PATH + 80];
    const wchar_t *daemon_name = L"glazewm-window-animations.exe";
    int pos = 0;
    cmdline[pos++] = L'"';
    for (int i = 0; exe_path[i] && pos < MAX_PATH + 10; i++) cmdline[pos++] = exe_path[i];
    for (int i = 0; daemon_name[i] && pos < MAX_PATH + 50; i++) cmdline[pos++] = daemon_name[i];
    cmdline[pos++] = L'"';
    cmdline[pos++] = L' ';
    for (int i = 0; arg[i] && pos < MAX_PATH + 74; i++) cmdline[pos++] = arg[i];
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

    if (!lpCmdLine) return 1;
    while (*lpCmdLine == L' ' || *lpCmdLine == L'\t' || *lpCmdLine == L'"') lpCmdLine++;
    if (!*lpCmdLine) return 1;

    UINT msg = 0;
    WPARAM wparam = 0;
    const wchar_t *fallback = NULL;
    if (!parse_command(lpCmdLine, &msg, &wparam, &fallback)) return 1;

    HWND hwnd = FindWindowExW(HWND_MESSAGE, NULL, NULL, DAEMON_WINDOW_TITLE);
    if (hwnd != NULL && PostMessageW(hwnd, msg, wparam, 0)) {
        return 0;
    }

    if (fallback) {
        launch_fallback(fallback);
    }
    return 0;
}
