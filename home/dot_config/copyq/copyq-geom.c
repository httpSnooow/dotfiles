/* Pure Win32 helper for CopyQ Nebula:
 *  1) Resolves the GlazeWM-focused monitor via localhost IPC (ws://127.0.0.1:6123),
 *     falling back to GetForegroundWindow() and then cursor position
 *  2) Pre-sizes & pre-positions CopyQ's MainWindow HWND (even while hidden!) to exact
 *     physical pixels via SetWindowPos + applies Windows 11 DWM rounded corners & border,
 *     eliminating both Qt pointsToPixels() DPI drift and post-open resize flash
 *  3) Prints exact Qt 6 multi-monitor logical origin [logX,logY] for showAt(logX, logY)
 *
 * Build: gcc -O2 -s -mwindows copyq-geom.c -o copyq-geom.exe -luser32 -lkernel32 -ldwmapi -lws2_32
 */

#define WIN32_LEAN_AND_MEAN
#include <winsock2.h>
#include <ws2tcpip.h>
#include <windows.h>
#include <dwmapi.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#ifndef DWMWA_WINDOW_CORNER_PREFERENCE
#define DWMWA_WINDOW_CORNER_PREFERENCE 33
#endif
#ifndef DWMWA_BORDER_COLOR
#define DWMWA_BORDER_COLOR 34
#endif

typedef BOOL (WINAPI *SetProcessDpiAwarenessContextFn)(HANDLE);
typedef HRESULT (WINAPI *GetDpiForMonitorFn)(HMONITOR, int, UINT *, UINT *);

typedef struct {
    DWORD borderColorRef;
    DWORD cornerPref;
    int x;
    int y;
    int w;
    int h;
} WindowCtx;

static DWORD resolve_corner_preference(void) {
    WCHAR home[MAX_PATH];
    DWORD len = GetEnvironmentVariableW(L"USERPROFILE", home, MAX_PATH);
    if (len == 0 || len >= MAX_PATH - 32) return 2; /* DWMWCP_ROUND */
    WCHAR path[MAX_PATH];
    _snwprintf(path, MAX_PATH, L"%s\\.config\\colors\\corners.local.json", home);
    path[MAX_PATH - 1] = L'\0';
    HANDLE fh = CreateFileW(path, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE,
                            NULL, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, NULL);
    if (fh == INVALID_HANDLE_VALUE) return 2;
    char buf[256];
    DWORD read = 0;
    BOOL ok = ReadFile(fh, buf, sizeof(buf) - 1, &read, NULL);
    CloseHandle(fh);
    if (!ok || read == 0) return 2;
    buf[read] = '\0';
    return (strstr(buf, "\"square\"") != NULL) ? 1 : 2; /* 1 = DWMWCP_DONOTROUND, 2 = DWMWCP_ROUND */
}

static int hex_nibble(char c) {
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return 10 + (c - 'a');
    if (c >= 'A' && c <= 'F') return 10 + (c - 'A');
    return -1;
}

static DWORD resolve_border_color(DWORD fallback) {
    WCHAR home[MAX_PATH];
    DWORD len = GetEnvironmentVariableW(L"USERPROFILE", home, MAX_PATH);
    if (len == 0 || len >= MAX_PATH - 48) return fallback;
    WCHAR path[MAX_PATH];
    _snwprintf(path, MAX_PATH, L"%s\\.config\\copyq\\rose-pine-nebula.ini", home);
    path[MAX_PATH - 1] = L'\0';
    HANDLE fh = CreateFileW(path, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE,
                            NULL, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, NULL);
    if (fh == INVALID_HANDLE_VALUE) return fallback;

    LARGE_INTEGER sz;
    if (!GetFileSizeEx(fh, &sz) || sz.QuadPart <= 0 || sz.QuadPart > 262144) {
        CloseHandle(fh);
        return fallback;
    }
    DWORD cap = (DWORD)sz.QuadPart;
    char *buf = (char *)malloc(cap + 1);
    if (!buf) {
        CloseHandle(fh);
        return fallback;
    }
    DWORD read = 0;
    BOOL ok = ReadFile(fh, buf, cap, &read, NULL);
    CloseHandle(fh);
    if (!ok || read == 0) {
        free(buf);
        return fallback;
    }
    buf[read] = '\0';

    DWORD result = fallback;
    const char *p = buf;
    const char *key = "num_sel_fg=#";
    const size_t klen = 12;
    while (*p) {
        if (strncmp(p, key, klen) == 0) {
            const char *hx = p + klen;
            if ((size_t)((buf + read) - hx) >= 6) {
                int d0 = hex_nibble(hx[0]), d1 = hex_nibble(hx[1]);
                int d2 = hex_nibble(hx[2]), d3 = hex_nibble(hx[3]);
                int d4 = hex_nibble(hx[4]), d5 = hex_nibble(hx[5]);
                if (d0 >= 0 && d1 >= 0 && d2 >= 0 && d3 >= 0 && d4 >= 0 && d5 >= 0) {
                    DWORD r = (DWORD)((d0 << 4) | d1);
                    DWORD g = (DWORD)((d2 << 4) | d3);
                    DWORD b = (DWORD)((d4 << 4) | d5);
                    result = (b << 16) | (g << 8) | r;
                    break;
                }
            }
        }
        const char *nl = strchr(p, '\n');
        if (!nl) break;
        p = nl + 1;
    }
    free(buf);
    return result;
}

static int is_copyq_process(DWORD pid) {
    HANDLE proc = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, FALSE, pid);
    if (!proc) return 0;
    WCHAR path[MAX_PATH];
    DWORD len = MAX_PATH;
    int match = 0;
    if (QueryFullProcessImageNameW(proc, 0, path, &len) && len > 0) {
        const WCHAR *base = wcsrchr(path, L'\\');
        base = base ? (base + 1) : path;
        if (_wcsicmp(base, L"copyq.exe") == 0) {
            match = 1;
        }
    }
    CloseHandle(proc);
    return match;
}

static BOOL CALLBACK enum_copyq_windows(HWND hwnd, LPARAM lParam) {
    WindowCtx *ctx = (WindowCtx *)lParam;
    DWORD pid = 0;
    GetWindowThreadProcessId(hwnd, &pid);
    if (!pid || !is_copyq_process(pid)) return TRUE;

    WCHAR cls[128];
    int n = GetClassNameW(hwnd, cls, 128);
    if (n <= 0) return TRUE;

    int isMain = (wcsstr(cls, L"QWindowTool") != NULL);
    int isIcon = (wcsstr(cls, L"QWindowIcon") != NULL);
    if (isMain || isIcon) {
        DWORD roundPref = ctx->cornerPref;
        DwmSetWindowAttribute(hwnd, DWMWA_WINDOW_CORNER_PREFERENCE, &roundPref, sizeof(roundPref));
        DwmSetWindowAttribute(hwnd, DWMWA_BORDER_COLOR, &ctx->borderColorRef, sizeof(ctx->borderColorRef));
        /* Pre-apply exact physical geometry on the MainWindow HWND (even while hidden)
         * so showAt(logX, logY) renders at the exact final size on frame 0 with zero jump. */
        if (isMain && ctx->w > 100 && ctx->h > 100) {
            SetWindowPos(hwnd, NULL, ctx->x, ctx->y, ctx->w, ctx->h,
                         SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED);
        }
    }
    return TRUE;
}

static int recv_exact(SOCKET s, char *buf, int len) {
    int got = 0;
    while (got < len) {
        int r = recv(s, buf + got, len - got, 0);
        if (r <= 0) return 0;
        got += r;
    }
    return 1;
}

static const char *skip_json_string(const char *p, const char *end) {
    if (p < end && *p == '"') p++;
    while (p < end) {
        if (*p == '\\') {
            p += 2;
        } else if (*p == '"') {
            return p + 1;
        } else {
            p++;
        }
    }
    return end;
}

/* Depth-aware parser over GlazeWM's "monitors":[...] array (ignores nested children). */
static int parse_focused_monitor_center(const char *json, size_t len, POINT *outCenter) {
    const char *end = json + len;
    const char *p = strstr(json, "\"monitors\"");
    if (!p) return 0;
    p = strchr(p, '[');
    if (!p) return 0;
    p++;

    while (p < end) {
        while (p < end && (*p == ' ' || *p == '\t' || *p == '\r' || *p == '\n' || *p == ',')) p++;
        if (p >= end || *p == ']') break;
        if (*p != '{') { p++; continue; }

        int depth = 0;
        int hasFocus = 0, hasX = 0, hasY = 0, hasW = 0, hasH = 0;
        int mx = 0, my = 0, mw = 0, mh = 0;

        while (p < end) {
            char c = *p;
            if (c == '"') {
                if (depth == 1) {
                    const char *ks = p + 1;
                    const char *ke = skip_json_string(p, end);
                    size_t klen = (ke > ks + 1) ? (size_t)(ke - ks - 1) : 0;
                    p = ke;
                    while (p < end && (*p == ' ' || *p == '\t' || *p == '\r' || *p == '\n')) p++;
                    if (p < end && *p == ':') {
                        p++;
                        while (p < end && (*p == ' ' || *p == '\t' || *p == '\r' || *p == '\n')) p++;
                        if (klen == 8 && memcmp(ks, "hasFocus", 8) == 0) {
                            if (p + 4 <= end && memcmp(p, "true", 4) == 0) hasFocus = 1;
                        } else if (klen == 1 && ks[0] == 'x') {
                            mx = atoi(p); hasX = 1;
                        } else if (klen == 1 && ks[0] == 'y') {
                            my = atoi(p); hasY = 1;
                        } else if (klen == 5 && memcmp(ks, "width", 5) == 0) {
                            mw = atoi(p); hasW = 1;
                        } else if (klen == 6 && memcmp(ks, "height", 6) == 0) {
                            mh = atoi(p); hasH = 1;
                        }
                    }
                    continue;
                }
                p = skip_json_string(p, end);
                continue;
            }
            if (c == '{' || c == '[') {
                depth++;
            } else if (c == '}' || c == ']') {
                depth--;
                p++;
                if (depth == 0) break;
                continue;
            }
            p++;
        }

        if (hasFocus && hasX && hasY && hasW && hasH && mw > 0 && mh > 0) {
            outCenter->x = mx + mw / 2;
            outCenter->y = my + mh / 2;
            return 1;
        }
    }
    return 0;
}

static int query_glazewm_focused_monitor(POINT *outCenter) {
    WSADATA wsa;
    if (WSAStartup(MAKEWORD(2, 2), &wsa) != 0) return 0;

    int found = 0;
    SOCKET s = socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
    if (s != INVALID_SOCKET) {
        DWORD timeout = 60;
        BOOL nodelay = TRUE;
        setsockopt(s, SOL_SOCKET, SO_RCVTIMEO, (const char *)&timeout, sizeof(timeout));
        setsockopt(s, SOL_SOCKET, SO_SNDTIMEO, (const char *)&timeout, sizeof(timeout));
        setsockopt(s, IPPROTO_TCP, TCP_NODELAY, (const char *)&nodelay, sizeof(nodelay));

        struct sockaddr_in addr;
        memset(&addr, 0, sizeof(addr));
        addr.sin_family = AF_INET;
        addr.sin_port = htons(6123);
        addr.sin_addr.s_addr = htonl(INADDR_LOOPBACK);

        if (connect(s, (struct sockaddr *)&addr, sizeof(addr)) == 0) {
            const char *handshake =
                "GET / HTTP/1.1\r\n"
                "Host: 127.0.0.1:6123\r\n"
                "Upgrade: websocket\r\n"
                "Connection: Upgrade\r\n"
                "Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\n"
                "Sec-WebSocket-Version: 13\r\n\r\n";
            if (send(s, handshake, (int)strlen(handshake), 0) > 0) {
                char hdr[1024];
                int hlen = 0;
                int upgraded = 0;
                while (hlen < (int)sizeof(hdr) - 1) {
                    int r = recv(s, hdr + hlen, 1, 0);
                    if (r <= 0) break;
                    hlen += r;
                    hdr[hlen] = '\0';
                    if (hlen >= 4 && memcmp(hdr + hlen - 4, "\r\n\r\n", 4) == 0) {
                        upgraded = (strstr(hdr, " 101 ") != NULL);
                        break;
                    }
                }

                if (upgraded) {
                    const char *cmd = "query monitors";
                    const int clen = 14;
                    unsigned char mask[4] = {0x37, 0xFA, 0x21, 0x3D};
                    unsigned char frame[6 + 14];
                    frame[0] = 0x81;
                    frame[1] = (unsigned char)(0x80 | clen);
                    memcpy(frame + 2, mask, 4);
                    for (int i = 0; i < clen; i++) {
                        frame[6 + i] = (unsigned char)cmd[i] ^ mask[i & 3];
                    }

                    if (send(s, (const char *)frame, sizeof(frame), 0) == sizeof(frame)) {
                        unsigned char fh[2];
                        if (recv_exact(s, (char *)fh, 2)) {
                            unsigned long long plen = fh[1] & 0x7F;
                            int ok = 1;
                            if (plen == 126) {
                                unsigned char ext[2];
                                ok = recv_exact(s, (char *)ext, 2);
                                plen = ((unsigned long long)ext[0] << 8) | ext[1];
                            } else if (plen == 127) {
                                unsigned char ext[8];
                                ok = recv_exact(s, (char *)ext, 8);
                                plen = 0;
                                for (int i = 0; i < 8; i++) plen = (plen << 8) | ext[i];
                            }
                            if (ok && plen > 0 && plen <= 512 * 1024) {
                                char *payload = (char *)malloc((size_t)plen + 1);
                                if (payload) {
                                    if (recv_exact(s, payload, (int)plen)) {
                                        payload[plen] = '\0';
                                        found = parse_focused_monitor_center(payload, (size_t)plen, outCenter);
                                    }
                                    free(payload);
                                }
                            }
                        }
                    }
                }
            }
        }
        closesocket(s);
    }

    WSACleanup();
    return found;
}

static UINT get_monitor_dpi(HMONITOR mon) {
    HMODULE shcore = LoadLibraryW(L"shcore.dll");
    UINT dpiX = 96, dpiY = 96;
    if (shcore) {
        GetDpiForMonitorFn fn = (GetDpiForMonitorFn)GetProcAddress(shcore, "GetDpiForMonitor");
        if (fn) {
            if (FAILED(fn(mon, 0 /* MDT_EFFECTIVE_DPI */, &dpiX, &dpiY)) || dpiX < 72) {
                dpiX = 96;
            }
        }
        FreeLibrary(shcore);
    }
    return dpiX;
}

int WINAPI WinMain(HINSTANCE hInst, HINSTANCE hPrev, LPSTR lpCmdLine, int nShowCmd) {
    (void)hInst; (void)hPrev; (void)lpCmdLine; (void)nShowCmd;

    /* Opt into Per-Monitor V2 DPI awareness so Win32 monitor rects & SetWindowPos use physical pixels. */
    HMODULE user32 = GetModuleHandleW(L"user32.dll");
    if (user32) {
        SetProcessDpiAwarenessContextFn fn =
            (SetProcessDpiAwarenessContextFn)GetProcAddress(user32, "SetProcessDpiAwarenessContext");
        if (fn) {
            fn((HANDLE)(INT_PTR)-4); /* DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 */
        }
    }

    int maxLogW = 640;
    int maxLogH = 460;
    DWORD borderColor = 0x00C7A3BE; /* default Rose Pine accent.rose (#bea3c7) */

    if (__argc >= 3) {
        int w = atoi(__argv[1]);
        int h = atoi(__argv[2]);
        if (w > 100 && w < 4000) maxLogW = w;
        if (h > 100 && h < 4000) maxLogH = h;
    }
    if (__argc >= 4) {
        borderColor = (DWORD)strtoul(__argv[3], NULL, 0);
    }

    /* 1) GlazeWM-focused monitor (authoritative even on empty workspaces),
     * 2) Fallback: foreground window's monitor,
     * 3) Fallback: cursor monitor.
     */
    HMONITOR mon = NULL;
    POINT focusedCenter = {0, 0};
    if (query_glazewm_focused_monitor(&focusedCenter)) {
        mon = MonitorFromPoint(focusedCenter, MONITOR_DEFAULTTONEAREST);
    }
    if (!mon) {
        HWND fg = GetForegroundWindow();
        if (fg) {
            mon = MonitorFromWindow(fg, MONITOR_DEFAULTTONEAREST);
        }
    }
    if (!mon) {
        POINT cursor = {0, 0};
        GetCursorPos(&cursor);
        mon = MonitorFromPoint(cursor, MONITOR_DEFAULTTONEAREST);
    }

    MONITORINFO mi;
    mi.cbSize = sizeof(mi);
    if (!GetMonitorInfoW(mon, &mi)) {
        return 1;
    }

    UINT monDpi = get_monitor_dpi(mon);
    RECT area = mi.rcWork;
    int physAreaW = area.right - area.left;
    int physAreaH = area.bottom - area.top;

    /* Desired physical size matching Flow Launcher logical DIPs (maxLogW * monDpi / 96). */
    int targetPhysW = MulDiv(maxLogW, (int)monDpi, 96);
    int targetPhysH = MulDiv(maxLogH, (int)monDpi, 96);
    int physLimitW = (physAreaW * 90) / 100;
    int physLimitH = (physAreaH * 84) / 100;
    int physW = targetPhysW < physLimitW ? targetPhysW : physLimitW;
    int physH = targetPhysH < physLimitH ? targetPhysH : physLimitH;

    int physX = area.left + (physAreaW - physW) / 2;
    int physY = area.top  + (physAreaH - physH) / 2;

    /* Pre-position & pre-size CopyQ's HWND while still hidden, plus apply DWM corner preference & border. */
    WindowCtx ctx;
    ctx.borderColorRef = resolve_border_color(borderColor);
    ctx.cornerPref = resolve_corner_preference();
    ctx.x = physX;
    ctx.y = physY;
    ctx.w = physW;
    ctx.h = physH;
    EnumWindows(enum_copyq_windows, (LPARAM)&ctx);

    /* Qt 6 on Windows uses physical screen topLeft + logical offsets within the monitor. */
    int logX = area.left + MulDiv(physX - area.left, 96, (int)monDpi);
    int logY = area.top  + MulDiv(physY - area.top,  96, (int)monDpi);

    char buf[96];
    int len = snprintf(buf, sizeof(buf), "[%d,%d]", logX, logY);
    if (len > 0) {
        HANDLE out = GetStdHandle(STD_OUTPUT_HANDLE);
        if (out && out != INVALID_HANDLE_VALUE) {
            DWORD written = 0;
            WriteFile(out, buf, (DWORD)len, &written, NULL);
        }
    }
    return 0;
}
