// Windows side of the crash safeguard. State lives in %ProgramData%\Lumen\guard\
//   disabled.flag     - present = provider refuses to load
//   crashes.txt       - running crash count
//   pending-<pid>.txt - one marker per process that currently has the provider loaded
// The Lumen app (user level) can delete these files to turn the provider back on;
// the installer gives Users modify rights on the folder.
#pragma once

#include <windows.h>
#include <string>
#include "guard_logic.h"

namespace guard {

static std::wstring Dir() {
    wchar_t buf[MAX_PATH] = L"";
    DWORD n = GetEnvironmentVariableW(L"ProgramData", buf, MAX_PATH);
    std::wstring base = (n > 0 && n < MAX_PATH) ? buf : L"C:\\ProgramData";
    return base + L"\\Lumen\\guard";
}

static void EnsureDir() {
    std::wstring d = Dir();
    std::wstring parent = d.substr(0, d.find_last_of(L'\\'));
    CreateDirectoryW(parent.c_str(), nullptr);
    CreateDirectoryW(d.c_str(), nullptr);
}

static bool Exists(const std::wstring& p) {
    return GetFileAttributesW(p.c_str()) != INVALID_FILE_ATTRIBUTES;
}

static std::wstring ReadText(const std::wstring& p) {
    HANDLE h = CreateFileW(p.c_str(), GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE,
                           nullptr, OPEN_EXISTING, 0, nullptr);
    if (h == INVALID_HANDLE_VALUE) return L"";
    char buf[64] = {0};
    DWORD got = 0;
    ReadFile(h, buf, sizeof(buf) - 1, &got, nullptr);
    CloseHandle(h);
    std::wstring w;
    for (DWORD i = 0; i < got; ++i) w += (wchar_t)(unsigned char)buf[i];
    return w;
}

static void WriteText(const std::wstring& p, const std::string& s) {
    HANDLE h = CreateFileW(p.c_str(), GENERIC_WRITE, FILE_SHARE_READ, nullptr,
                           CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) return;
    DWORD w = 0;
    WriteFile(h, s.data(), (DWORD)s.size(), &w, nullptr);
    CloseHandle(h);
}

static long long BootId() {
    FILETIME ft;
    GetSystemTimeAsFileTime(&ft);
    ULARGE_INTEGER u;
    u.LowPart = ft.dwLowDateTime;
    u.HighPart = ft.dwHighDateTime;
    long long now100ns = (long long)u.QuadPart;
    long long up100ns = (long long)GetTickCount64() * 10000LL;
    return (now100ns - up100ns) / (600000000LL);   // minutes
}

static bool ProcessAlive(DWORD pid) {
    HANDLE h = OpenProcess(SYNCHRONIZE, FALSE, pid);
    if (!h) return false;
    bool alive = WaitForSingleObject(h, 0) == WAIT_TIMEOUT;
    CloseHandle(h);
    return alive;
}

static std::wstring MyMarker() {
    return Dir() + L"\\pending-" + std::to_wstring(GetCurrentProcessId()) + L".txt";
}

// Returns false when the provider must NOT load.
static bool AllowLoad() {
    EnsureDir();
    const std::wstring dir = Dir();
    if (Exists(dir + L"\\disabled.flag")) return false;

    int crashes = 0;
    std::wstring c = ReadText(dir + L"\\crashes.txt");
    if (!c.empty()) crashes = _wtoi(c.c_str());

    const long long cur = BootId();
    WIN32_FIND_DATAW fd;
    HANDLE f = FindFirstFileW((dir + L"\\pending-*.txt").c_str(), &fd);
    if (f != INVALID_HANDLE_VALUE) {
        do {
            std::wstring name = fd.cFileName;
            DWORD pid = (DWORD)_wtoi(name.c_str() + 8);       // after "pending-"
            if (pid == GetCurrentProcessId()) continue;
            bool alive = ProcessAlive(pid);
            if (alive) continue;
            std::wstring full = dir + L"\\" + name;
            long long mb = _wtoi64(ReadText(full).c_str());
            if (MarkerIsCrash(mb, cur, false)) ++crashes;
            DeleteFileW(full.c_str());
        } while (FindNextFileW(f, &fd));
        FindClose(f);
    }

    WriteText(dir + L"\\crashes.txt", std::to_string(crashes));
    if (ShouldDisable(crashes)) {
        WriteText(dir + L"\\disabled.flag",
                  "Lumen switched itself off after the lock screen crashed " +
                  std::to_string(crashes) + " times.");
        return false;
    }
    WriteText(MyMarker(), std::to_string(cur));
    return true;
}

// Provider shut down normally in this process.
static void MarkClean() { DeleteFileW(MyMarker().c_str()); }

// A real sign-in worked, so the provider is healthy: forget old crashes.
static void ResetCrashes() {
    DeleteFileW((Dir() + L"\\crashes.txt").c_str());
}

}  // namespace guard
