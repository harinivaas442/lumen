// Lumen Face Unlock - Windows Credential Provider
// Runs inside LogonUI.exe (sign-in / lock screen). To check your face it starts
//     <install folder>\Lumen.exe --scan-once
// as a child process (so it runs as SYSTEM, exactly like LogonUI itself, and works
// before anyone has signed in). The child opens the webcam, looks for the owner and
// prints one reply to its stdout (UTF-16 text):
//   reply   : "OK\n<user SID>\n<domain>\n<user>\n<password>"
//             "FAIL\n<short reason shown on the tile>"
// On "OK" the provider hands the credentials to Windows exactly like the password
// tile would.
//
// Written for MSVC (CI) but kept portable enough to syntax-check with mingw.

#ifndef UNICODE
#define UNICODE
#endif
#ifndef _UNICODE
#define _UNICODE
#endif

#define WIN32_NO_STATUS
#include <windows.h>
#undef WIN32_NO_STATUS
#include <ntstatus.h>
#include <ntsecapi.h>
#define SECURITY_WIN32
#include <security.h>
#include <shlwapi.h>
#include <credentialprovider.h>
#include <new>
#include <string>
#include <vector>
#include "guard.h"

// {4EAE7EC7-08EE-4F6E-A902-73D78898180D}
static const GUID CLSID_LumenProvider =
    {0x4eae7ec7, 0x08ee, 0x4f6e, {0xa9, 0x02, 0x73, 0xd7, 0x88, 0x98, 0x18, 0x0d}};

static const DWORD kScanTimeoutMs = 120000;   // hard stop for the scanner process

static LONG g_cRef = 0;          // object + running-thread count (DllCanUnloadNow)
static HINSTANCE g_hInst = nullptr;

// Minimal SYSTEM-context diagnostics. Never write passwords, embeddings, or camera frames.
static void LogProvider(const std::wstring& message) {
    wchar_t pd[MAX_PATH] = L"";
    DWORD n = GetEnvironmentVariableW(L"ProgramData", pd, MAX_PATH);
    std::wstring base = (n > 0 && n < MAX_PATH) ? pd : L"C:\\ProgramData";
    std::wstring path = base + L"\\Lumen\\provider.log";
    HANDLE h = CreateFileW(path.c_str(), FILE_APPEND_DATA,
                           FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
                           nullptr, OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) return;
    std::wstring line = message + L"\\r\\n";
    DWORD written = 0;
    WriteFile(h, line.data(), (DWORD)(line.size() * sizeof(wchar_t)), &written, nullptr);
    CloseHandle(h);
}

// ---------------------------------------------------------------- fields
enum LUMEN_FIELD {
    LF_TILE_IMAGE = 0,
    LF_TITLE,
    LF_STATUS,
    LF_RETRY,
    LF_SUBMIT,
    LF_COUNT
};

// Field-type GUIDs that make Windows show our logo and name in the
// "Sign-in options" row (the same ones WinFace uses). Defined here so the
// code builds with both MSVC and MinGW headers.
static const GUID kLumenLogoGuid  = {0x2d837775, 0xf6cd, 0x464e, {0xa7, 0x45, 0x48, 0x2f, 0xd0, 0xb4, 0x74, 0x93}};
static const GUID kLumenLabelGuid = {0x286bbff3, 0xbad4, 0x438f, {0xb0, 0x07, 0x79, 0xb7, 0x26, 0x7c, 0x3d, 0x48}};

static const CREDENTIAL_PROVIDER_FIELD_DESCRIPTOR kFields[LF_COUNT] = {
    {LF_TILE_IMAGE, CPFT_TILE_IMAGE, (PWSTR)L"Image", kLumenLogoGuid},
    {LF_TITLE, CPFT_LARGE_TEXT, (PWSTR)L"Lumen", kLumenLabelGuid},
    {LF_STATUS, CPFT_SMALL_TEXT, (PWSTR)L"Status", {0}},
    {LF_RETRY, CPFT_COMMAND_LINK, (PWSTR)L"Try again", {0}},
    {LF_SUBMIT, CPFT_SUBMIT_BUTTON, (PWSTR)L"Unlock", {0}},
};

static const CREDENTIAL_PROVIDER_FIELD_STATE kFieldStates[LF_COUNT] = {
    CPFS_DISPLAY_IN_BOTH,            // image
    CPFS_DISPLAY_IN_BOTH,            // title
    CPFS_DISPLAY_IN_SELECTED_TILE,   // status
    CPFS_DISPLAY_IN_SELECTED_TILE,   // retry link
    CPFS_DISPLAY_IN_SELECTED_TILE,   // submit
};

// ------------------------------------------------------------- helpers
static void WipeString(std::wstring& s) {
    if (!s.empty()) SecureZeroMemory(&s[0], s.size() * sizeof(wchar_t));
    s.clear();
}

struct ScanResult {
    bool ok = false;
    std::wstring domain, user, password, message;
};

static bool IsLumenEnabledForSid(const std::wstring& sid) {
    if (sid.empty()) return false;
    wchar_t pd[MAX_PATH] = L"";
    DWORD n = GetEnvironmentVariableW(L"ProgramData", pd, MAX_PATH);
    std::wstring base = (n > 0 && n < MAX_PATH) ? pd : L"C:\\ProgramData";
    // Ctrl+Shift+Win+F in the Lumen app drops this file: face unlock is paused.
    const std::wstring paused = base + L"\\Lumen\\paused.flag";
    if (GetFileAttributesW(paused.c_str()) != INVALID_FILE_ATTRIBUTES) return false;
    const std::wstring marker = base + L"\\Lumen\\users\\" + sid + L".enabled";
    return GetFileAttributesW(marker.c_str()) != INVALID_FILE_ATTRIBUTES;
}

static std::wstring HelperPath() {
    wchar_t p[MAX_PATH];
    DWORD n = GetModuleFileNameW(g_hInst, p, MAX_PATH);
    if (!n || n >= MAX_PATH) return L"";
    std::wstring s(p, n);
    size_t k = s.find_last_of(L'\\');
    if (k == std::wstring::npos) return L"";
    return s.substr(0, k) + L"\\scanner\\LumenScanner.exe";
}

// 0 = got a reply in `out`, 1 = couldn't start the scanner, 2 = it took too long.
static int RunScanner(std::wstring& out) {
    const std::wstring exe = HelperPath();
    if (exe.empty() || GetFileAttributesW(exe.c_str()) == INVALID_FILE_ATTRIBUTES) return 1;
    const std::wstring dir = exe.substr(0, exe.find_last_of(L'\\'));

    SECURITY_ATTRIBUTES sa = {sizeof(sa), nullptr, TRUE};
    HANDLE rd = nullptr, wr = nullptr;
    if (!CreatePipe(&rd, &wr, &sa, 0)) {
        LogProvider(L"scanner: CreatePipe failed (" + std::to_wstring(GetLastError()) + L")");
        return 1;
    }
    SetHandleInformation(rd, HANDLE_FLAG_INHERIT, 0);
    HANDLE nul = CreateFileW(L"NUL", GENERIC_READ | GENERIC_WRITE,
                             FILE_SHARE_READ | FILE_SHARE_WRITE, &sa, OPEN_EXISTING, 0, nullptr);

    STARTUPINFOW si = {};
    si.cb = sizeof(si);
    si.dwFlags = STARTF_USESTDHANDLES | STARTF_USESHOWWINDOW;
    si.wShowWindow = SW_HIDE;
    si.hStdInput = nul;
    si.hStdOutput = wr;
    si.hStdError = nul;

    std::wstring cmd = L"\"" + exe + L"\"";
    std::vector<wchar_t> cl(cmd.begin(), cmd.end());
    cl.push_back(0);
    PROCESS_INFORMATION pi = {};
    BOOL started = CreateProcessW(exe.c_str(), cl.data(), nullptr, nullptr, TRUE,
                                  CREATE_NO_WINDOW, nullptr, dir.c_str(), &si, &pi);
    CloseHandle(wr);
    if (nul != INVALID_HANDLE_VALUE) CloseHandle(nul);
    if (!started) {
        LogProvider(L"scanner: CreateProcess failed (" + std::to_wstring(GetLastError()) + L")");
        CloseHandle(rd);
        return 1;
    }
    LogProvider(L"scanner: process started");

    std::string raw;
    const DWORD t0 = GetTickCount();
    int rc = 0;
    for (;;) {
        DWORD avail = 0;
        if (PeekNamedPipe(rd, nullptr, 0, nullptr, &avail, nullptr) && avail) {
            char b[2048];
            DWORD got = 0;
            if (ReadFile(rd, b, avail < sizeof(b) ? avail : sizeof(b), &got, nullptr) && got)
                raw.append(b, got);
            SecureZeroMemory(b, sizeof(b));
            if (raw.size() > 16384) break;
            continue;
        }
        if (WaitForSingleObject(pi.hProcess, 50) == WAIT_OBJECT_0) {
            // process ended: read whatever is left
            while (PeekNamedPipe(rd, nullptr, 0, nullptr, &avail, nullptr) && avail) {
                char b[2048];
                DWORD got = 0;
                if (!ReadFile(rd, b, avail < sizeof(b) ? avail : sizeof(b), &got, nullptr) || !got)
                    break;
                raw.append(b, got);
                SecureZeroMemory(b, sizeof(b));
            }
            break;
        }
        if (GetTickCount() - t0 > kScanTimeoutMs) {
            TerminateProcess(pi.hProcess, 1);
            rc = 2;
            break;
        }
    }
    DWORD exitCode = 0xFFFFFFFF;
    GetExitCodeProcess(pi.hProcess, &exitCode);
    LogProvider(L"scanner: exit=" + std::to_wstring(exitCode) +
                L", stdout_bytes=" + std::to_wstring(raw.size()));
    CloseHandle(pi.hThread);
    CloseHandle(pi.hProcess);
    CloseHandle(rd);

    if (rc == 0) {
        if (raw.size() >= 2)
            out.assign(reinterpret_cast<const wchar_t*>(raw.data()), raw.size() / 2);
        if (out.empty()) {
            LogProvider(L"scanner: process returned no stdout");
            rc = 1;
        }
    }
    SecureZeroMemory(&raw[0], raw.size());
    return rc;
}

// Blocking: run the scanner and interpret its reply. Runs on a worker thread.
static ScanResult AskAgent(const std::wstring& expectedSid) {
    ScanResult r;
    r.message = L"Lumen couldn't start the face scanner. Use your password.";
    std::wstring buf;
    int rc = RunScanner(buf);
    if (rc == 1) return r;
    if (rc == 2) {
        r.message = L"The face scan took too long. Tap Try again or use your password.";
        return r;
    }

    // split on '\n' into at most 5 parts
    std::wstring parts[5];
    size_t pos = 0;
    int n = 0;
    while (n < 4) {
        size_t nl = buf.find(L'\n', pos);
        if (nl == std::wstring::npos) break;
        parts[n++] = buf.substr(pos, nl - pos);
        pos = nl + 1;
    }
    parts[n++] = buf.substr(pos);

    if (parts[0] == L"OK" && n == 5 && parts[1] == expectedSid &&
        !parts[3].empty()) {
        r.ok = true;
        r.domain = parts[2];
        r.user = parts[3];
        r.password = parts[4];
        r.message = L"Face recognized";
    } else if (parts[0] == L"OK" && n == 5 && parts[1] != expectedSid) {
        r.message = L"This face profile belongs to another Windows account.";
    } else if (parts[0] == L"FAIL" && n >= 2 && !parts[1].empty()) {
        r.message = parts[1];
    } else {
        r.message = L"Couldn't recognize you. Try again.";
    }
    for (auto& p : parts) WipeString(p);
    WipeString(buf);
    return r;
}

// KERB_INTERACTIVE_UNLOCK_LOGON packing (same layout the SDK sample uses)
static HRESULT PackLogon(const std::wstring& domain, const std::wstring& user,
                         const std::wstring& pass,
                         CREDENTIAL_PROVIDER_USAGE_SCENARIO cpus,
                         BYTE** ppb, DWORD* pcb) {
    const USHORT cbDomain = (USHORT)(domain.size() * sizeof(wchar_t));
    const USHORT cbUser = (USHORT)(user.size() * sizeof(wchar_t));
    const USHORT cbPass = (USHORT)(pass.size() * sizeof(wchar_t));
    const DWORD cb = sizeof(KERB_INTERACTIVE_UNLOCK_LOGON) + cbDomain + cbUser + cbPass;

    BYTE* buf = (BYTE*)CoTaskMemAlloc(cb);
    if (!buf) return E_OUTOFMEMORY;
    ZeroMemory(buf, cb);

    KERB_INTERACTIVE_UNLOCK_LOGON* kiul = (KERB_INTERACTIVE_UNLOCK_LOGON*)buf;
    KERB_INTERACTIVE_LOGON* kil = &kiul->Logon;
    kil->MessageType = (cpus == CPUS_UNLOCK_WORKSTATION) ? KerbWorkstationUnlockLogon
                                                         : KerbInteractiveLogon;

    BYTE* p = buf + sizeof(KERB_INTERACTIVE_UNLOCK_LOGON);
    auto put = [&](UNICODE_STRING& us, const std::wstring& s, USHORT cbs) {
        us.Length = cbs;
        us.MaximumLength = cbs;
        if (cbs) memcpy(p, s.data(), cbs);
        // Buffers inside a serialized blob are offsets from the blob start.
        us.Buffer = (PWSTR)(ULONG_PTR)(p - buf);
        p += cbs;
    };
    put(kil->LogonDomainName, domain, cbDomain);
    put(kil->UserName, user, cbUser);
    put(kil->Password, pass, cbPass);

    *ppb = buf;
    *pcb = cb;
    return S_OK;
}

static HRESULT NegotiatePackage(ULONG* pulPackage) {
    HANDLE lsa = nullptr;
    NTSTATUS st = LsaConnectUntrusted(&lsa);
    if (st != STATUS_SUCCESS) return HRESULT_FROM_NT(st);
    LSA_STRING name;
    char nego[] = "Negotiate";
    name.Buffer = nego;
    name.Length = (USHORT)strlen(nego);
    name.MaximumLength = name.Length + 1;
    ULONG pkg = 0;
    st = LsaLookupAuthenticationPackage(lsa, &name, &pkg);
    LsaDeregisterLogonProcess(lsa);
    if (st != STATUS_SUCCESS) return HRESULT_FROM_NT(st);
    *pulPackage = pkg;
    return S_OK;
}

// Tile picture: dark rounded square with four corner brackets (scan frame)
static HBITMAP MakeTileBitmap() {
    const int W = 128, H = 128;
    HDC screen = GetDC(nullptr);
    HDC dc = CreateCompatibleDC(screen);
    HBITMAP bmp = CreateCompatibleBitmap(screen, W, H);
    HGDIOBJ old = SelectObject(dc, bmp);

    HBRUSH bg = CreateSolidBrush(RGB(28, 28, 30));
    RECT rc = {0, 0, W, H};
    FillRect(dc, &rc, bg);
    DeleteObject(bg);

    HPEN pen = CreatePen(PS_SOLID, 5, RGB(245, 245, 247));
    HGDIOBJ oldPen = SelectObject(dc, pen);
    const int m = 26, L = 26;
    auto seg = [&](int x1, int y1, int x2, int y2) {
        MoveToEx(dc, x1, y1, nullptr);
        LineTo(dc, x2, y2);
    };
    seg(m, m + L, m, m);         seg(m, m, m + L, m);
    seg(W - m - L, m, W - m, m); seg(W - m, m, W - m, m + L);
    seg(m, H - m - L, m, H - m); seg(m, H - m, m + L, H - m);
    seg(W - m - L, H - m, W - m, H - m); seg(W - m, H - m, W - m, H - m - L);
    // eyes + nose + smile
    seg(48, 52, 48, 62); seg(80, 52, 80, 62); seg(64, 54, 64, 70);
    Arc(dc, 46, 66, 82, 92, 82, 79, 46, 79);
    SelectObject(dc, oldPen);
    DeleteObject(pen);

    SelectObject(dc, old);
    DeleteDC(dc);
    ReleaseDC(nullptr, screen);
    return bmp;
}

// ------------------------------------------------------------- credential
class LumenProvider;

class LumenCredential : public ICredentialProviderCredential2 {
public:
    LumenCredential(CREDENTIAL_PROVIDER_USAGE_SCENARIO cpus, const wchar_t* sid)
        : _ref(1), _cpus(cpus), _sid(sid ? sid : L"") {
        InterlockedIncrement(&g_cRef);
        InitializeCriticalSection(&_cs);
        _status = L"Looking for you...";
    }
    ~LumenCredential() {
        Wipe();
        DeleteCriticalSection(&_cs);
        InterlockedDecrement(&g_cRef);
    }

    void SetProviderEvents(ICredentialProviderEvents* e, UINT_PTR ctx) {
        EnterCriticalSection(&_cs);
        _provEvents = e;
        _provCtx = ctx;
        LeaveCriticalSection(&_cs);
    }
    bool IsReady() {
        EnterCriticalSection(&_cs);
        bool r = _ready;
        LeaveCriticalSection(&_cs);
        return r;
    }
    const std::wstring& UserSid() const { return _sid; }
    void StartScan();

    // IUnknown
    IFACEMETHODIMP_(ULONG) AddRef() { return InterlockedIncrement(&_ref); }
    IFACEMETHODIMP_(ULONG) Release() {
        LONG c = InterlockedDecrement(&_ref);
        if (!c) delete this;
        return c;
    }
    IFACEMETHODIMP QueryInterface(REFIID riid, void** ppv) {
        if (riid == IID_IUnknown || riid == IID_ICredentialProviderCredential ||
            riid == __uuidof(ICredentialProviderCredential2)) {
            *ppv = static_cast<ICredentialProviderCredential2*>(this);
            AddRef();
            return S_OK;
        }
        *ppv = nullptr;
        return E_NOINTERFACE;
    }

    // ICredentialProviderCredential
    IFACEMETHODIMP Advise(ICredentialProviderCredentialEvents* pcpce) {
        EnterCriticalSection(&_cs);
        if (_events) _events->Release();
        _events = pcpce;
        if (_events) _events->AddRef();
        LeaveCriticalSection(&_cs);
        // Start scanning as soon as LogonUI advises this credential.
        LogProvider(L"credential: Advise received");
        if (!IsReady()) StartScan();
        return S_OK;
    }
    IFACEMETHODIMP UnAdvise() {
        EnterCriticalSection(&_cs);
        if (_events) { _events->Release(); _events = nullptr; }
        LeaveCriticalSection(&_cs);
        return S_OK;
    }
    IFACEMETHODIMP SetSelected(BOOL* pbAutoLogon) {
        *pbAutoLogon = FALSE;
        if (!IsReady()) StartScan();
        return S_OK;
    }
    IFACEMETHODIMP SetDeselected() { return S_OK; }
    IFACEMETHODIMP GetUserSid(PWSTR* ppszSid) {
        if (!ppszSid) return E_POINTER;
        return SHStrDupW(_sid.c_str(), ppszSid);
    }

    IFACEMETHODIMP GetFieldState(DWORD id, CREDENTIAL_PROVIDER_FIELD_STATE* pcpfs,
                                 CREDENTIAL_PROVIDER_FIELD_INTERACTIVE_STATE* pcpfis) {
        if (id >= LF_COUNT) return E_INVALIDARG;
        *pcpfs = kFieldStates[id];
        *pcpfis = CPFIS_NONE;
        return S_OK;
    }
    IFACEMETHODIMP GetStringValue(DWORD id, PWSTR* ppsz) {
        if (id == LF_TITLE) return SHStrDupW(L"Lumen Face Unlock", ppsz);
        if (id == LF_STATUS) {
            EnterCriticalSection(&_cs);
            HRESULT hr = SHStrDupW(_status.c_str(), ppsz);
            LeaveCriticalSection(&_cs);
            return hr;
        }
        if (id == LF_RETRY) return SHStrDupW(L"Try again", ppsz);
        return E_INVALIDARG;
    }
    IFACEMETHODIMP GetBitmapValue(DWORD id, HBITMAP* phbmp) {
        if (id != LF_TILE_IMAGE) return E_INVALIDARG;
        *phbmp = MakeTileBitmap();
        return *phbmp ? S_OK : E_OUTOFMEMORY;
    }
    IFACEMETHODIMP GetCheckboxValue(DWORD, BOOL*, PWSTR*) { return E_NOTIMPL; }
    IFACEMETHODIMP GetSubmitButtonValue(DWORD id, DWORD* pdwAdjacent) {
        if (id != LF_SUBMIT) return E_INVALIDARG;
        *pdwAdjacent = LF_STATUS;
        return S_OK;
    }
    IFACEMETHODIMP GetComboBoxValueCount(DWORD, DWORD*, DWORD*) { return E_NOTIMPL; }
    IFACEMETHODIMP GetComboBoxValueAt(DWORD, DWORD, PWSTR*) { return E_NOTIMPL; }
    IFACEMETHODIMP SetStringValue(DWORD, PCWSTR) { return E_NOTIMPL; }
    IFACEMETHODIMP SetCheckboxValue(DWORD, BOOL) { return E_NOTIMPL; }
    IFACEMETHODIMP SetComboBoxSelectedValue(DWORD, DWORD) { return E_NOTIMPL; }

    IFACEMETHODIMP CommandLinkClicked(DWORD id) {
        if (id == LF_RETRY && !IsReady()) StartScan();
        return S_OK;
    }

    IFACEMETHODIMP GetSerialization(CREDENTIAL_PROVIDER_GET_SERIALIZATION_RESPONSE* pcpgsr,
                                    CREDENTIAL_PROVIDER_CREDENTIAL_SERIALIZATION* pcpcs,
                                    PWSTR* ppszOptionalStatusText,
                                    CREDENTIAL_PROVIDER_STATUS_ICON* pcpsiOptionalStatusIcon) {
        *ppszOptionalStatusText = nullptr;
        *pcpsiOptionalStatusIcon = CPSI_NONE;

        EnterCriticalSection(&_cs);
        // Re-check pause/enable markers immediately before credential serialization.
        if (!IsLumenEnabledForSid(_sid)) {
            WipeLocked();
            LeaveCriticalSection(&_cs);
            SetStatus(L"Face unlock is paused. Use your password.");
            *pcpgsr = CPGSR_NO_CREDENTIAL_NOT_FINISHED;
            return S_OK;
        }
        if (!_ready) {
            bool scanning = _scanning;
            LeaveCriticalSection(&_cs);
            if (!scanning) StartScan();   // Unlock button pressed -> scan now
            *pcpgsr = CPGSR_NO_CREDENTIAL_NOT_FINISHED;
            return S_OK;
        }
        std::wstring d = _domain, u = _user, p = _password;
        // one-shot: wipe so a failed attempt can't be replayed silently
        WipeLocked();
        LeaveCriticalSection(&_cs);

        BYTE* blob = nullptr;
        DWORD cb = 0;
        HRESULT hr = PackLogon(d, u, p, _cpus, &blob, &cb);
        WipeString(d); WipeString(u); WipeString(p);
        if (FAILED(hr)) return hr;

        ULONG pkg = 0;
        hr = NegotiatePackage(&pkg);
        if (FAILED(hr)) {
            SecureZeroMemory(blob, cb);
            CoTaskMemFree(blob);
            return hr;
        }
        pcpcs->clsidCredentialProvider = CLSID_LumenProvider;
        pcpcs->rgbSerialization = blob;
        pcpcs->cbSerialization = cb;
        pcpcs->ulAuthenticationPackage = pkg;
        *pcpgsr = CPGSR_RETURN_CREDENTIAL_FINISHED;
        return S_OK;
    }

    IFACEMETHODIMP ReportResult(NTSTATUS ntsStatus, NTSTATUS, PWSTR* ppszOptionalStatusText,
                                CREDENTIAL_PROVIDER_STATUS_ICON* pcpsiOptionalStatusIcon) {
        *ppszOptionalStatusText = nullptr;
        *pcpsiOptionalStatusIcon = CPSI_NONE;
        if (ntsStatus == STATUS_SUCCESS) guard::ResetCrashes();
        if (ntsStatus != STATUS_SUCCESS) {
            SHStrDupW(L"Windows rejected the saved password. Open Lumen and update it.",
                      ppszOptionalStatusText);
            *pcpsiOptionalStatusIcon = CPSI_ERROR;
            SetStatus(L"Saved password was rejected. Open Lumen to update it.");
        }
        return S_OK;
    }

    // used by the scan thread
    void Finish(ScanResult&& r) {
        EnterCriticalSection(&_cs);
        _scanning = false;
        if (r.ok) {
            _ready = true;
            _domain = r.domain;
            _user = r.user;
            _password = r.password;
            _status = L"Face recognized";
        } else {
            _ready = false;
            _status = r.message;
        }
        ICredentialProviderCredentialEvents* ev = _events;
        if (ev) ev->AddRef();
        ICredentialProviderEvents* pe = _provEvents;
        UINT_PTR ctx = _provCtx;
        if (pe) pe->AddRef();
        std::wstring status = _status;
        bool ok = _ready;
        LeaveCriticalSection(&_cs);
        LogProvider(ok ? L"credential: face scan matched" : L"credential: face scan did not match");

        if (ev) {
            ev->SetFieldString(this, LF_STATUS, status.c_str());
            ev->Release();
        }
        if (ok && pe) pe->CredentialsChanged(ctx);   // -> GetCredentialCount -> autologon
        if (pe) pe->Release();
    }
    void SetStatus(const wchar_t* s) {
        EnterCriticalSection(&_cs);
        _status = s;
        ICredentialProviderCredentialEvents* ev = _events;
        if (ev) ev->AddRef();
        LeaveCriticalSection(&_cs);
        if (ev) { ev->SetFieldString(this, LF_STATUS, s); ev->Release(); }
    }

private:
    void WipeLocked() {
        WipeString(_domain); WipeString(_user); WipeString(_password);
        _ready = false;
    }
    void Wipe() {
        EnterCriticalSection(&_cs);
        WipeLocked();
        LeaveCriticalSection(&_cs);
    }

    LONG _ref;
    CREDENTIAL_PROVIDER_USAGE_SCENARIO _cpus;
    std::wstring _sid;
    CRITICAL_SECTION _cs;
    ICredentialProviderCredentialEvents* _events = nullptr;
    ICredentialProviderEvents* _provEvents = nullptr;
    UINT_PTR _provCtx = 0;
    bool _ready = false;
    bool _scanning = false;
    std::wstring _status, _domain, _user, _password;
};

static DWORD WINAPI ScanThread(LPVOID p) {
    LumenCredential* cred = (LumenCredential*)p;
    ScanResult r = AskAgent(cred->UserSid());
    cred->Finish(std::move(r));
    cred->Release();
    InterlockedDecrement(&g_cRef);
    return 0;
}

void LumenCredential::StartScan() {
    EnterCriticalSection(&_cs);
    if (_scanning) { LeaveCriticalSection(&_cs); return; }
    _scanning = true;
    _status = L"Looking for you...";
    LogProvider(L"credential: scan worker starting");
    ICredentialProviderCredentialEvents* ev = _events;
    if (ev) ev->AddRef();
    LeaveCriticalSection(&_cs);
    if (ev) { ev->SetFieldString(this, LF_STATUS, L"Looking for you..."); ev->Release(); }

    AddRef();                       // thread owns a reference
    InterlockedIncrement(&g_cRef);  // keep the DLL loaded while it runs
    HANDLE t = CreateThread(nullptr, 0, ScanThread, this, 0, nullptr);
    if (t) {
        CloseHandle(t);
    } else {
        InterlockedDecrement(&g_cRef);
        Release();
        EnterCriticalSection(&_cs);
        _scanning = false;
        LeaveCriticalSection(&_cs);
    }
}

// --------------------------------------------------------------- provider
class LumenProvider : public ICredentialProvider, public ICredentialProviderSetUserArray {
public:
    LumenProvider() : _ref(1) { InterlockedIncrement(&g_cRef); }
    ~LumenProvider() {
        if (_cred) _cred->Release();
        guard::MarkClean();          // clean shutdown: not a crash
        InterlockedDecrement(&g_cRef);
    }

    IFACEMETHODIMP_(ULONG) AddRef() { return InterlockedIncrement(&_ref); }
    IFACEMETHODIMP_(ULONG) Release() {
        LONG c = InterlockedDecrement(&_ref);
        if (!c) delete this;
        return c;
    }
    IFACEMETHODIMP QueryInterface(REFIID riid, void** ppv) {
        if (riid == IID_IUnknown || riid == IID_ICredentialProvider) {
            *ppv = static_cast<ICredentialProvider*>(this);
            AddRef();
            return S_OK;
        }
        if (riid == __uuidof(ICredentialProviderSetUserArray)) {
            *ppv = static_cast<ICredentialProviderSetUserArray*>(this);
            AddRef();
            return S_OK;
        }
        *ppv = nullptr;
        return E_NOINTERFACE;
    }

    IFACEMETHODIMP SetUsageScenario(CREDENTIAL_PROVIDER_USAGE_SCENARIO cpus, DWORD) {
        switch (cpus) {
        case CPUS_LOGON:
        case CPUS_UNLOCK_WORKSTATION:
            if (_cred) {
                _cred->SetProviderEvents(nullptr, 0);
                _cred->Release();
                _cred = nullptr;
            }
            _cpus = cpus;
            _enabled = true;
            return S_OK;
        default:
            // UAC prompts, change password, etc: stay out of the way.
            if (_cred) {
                _cred->SetProviderEvents(nullptr, 0);
                _cred->Release();
                _cred = nullptr;
            }
            _enabled = false;
            return E_NOTIMPL;
        }
    }
    IFACEMETHODIMP SetSerialization(const CREDENTIAL_PROVIDER_CREDENTIAL_SERIALIZATION*) {
        return E_NOTIMPL;
    }
    IFACEMETHODIMP SetUserArray(ICredentialProviderUserArray* users) {
        if (!users) return E_POINTER;
        if (_cred) {
            _cred->SetProviderEvents(nullptr, 0);
            _cred->Release();
            _cred = nullptr;
        }
        if (!_enabled) return S_OK;

        DWORD count = 0;
        HRESULT hr = users->GetCount(&count);
        if (FAILED(hr)) return hr;
        LogProvider(L"provider: SetUserArray count=" + std::to_wstring(count));
        for (DWORD i = 0; i < count && !_cred; ++i) {
            ICredentialProviderUser* user = nullptr;
            if (FAILED(users->GetAt(i, &user)) || !user) continue;
            PWSTR sid = nullptr;
            if (SUCCEEDED(user->GetSid(&sid)) && sid &&
                IsLumenEnabledForSid(sid)) {
                _cred = new (std::nothrow) LumenCredential(_cpus, sid);
            }
            CoTaskMemFree(sid);
            user->Release();
        }
        if (_cred && _events) _cred->SetProviderEvents(_events, _adviseCtx);
        LogProvider(_cred ? L"provider: enabled user tile created" : L"provider: no enabled user tile found");
        return S_OK;
    }
    IFACEMETHODIMP Advise(ICredentialProviderEvents* pcpe, UINT_PTR upAdviseContext) {
        if (_events) _events->Release();
        _events = pcpe;
        _adviseCtx = upAdviseContext;
        if (_events) _events->AddRef();
        if (_cred) _cred->SetProviderEvents(_events, _adviseCtx);
        return S_OK;
    }
    IFACEMETHODIMP UnAdvise() {
        if (_cred) _cred->SetProviderEvents(nullptr, 0);
        if (_events) { _events->Release(); _events = nullptr; }
        return S_OK;
    }
    IFACEMETHODIMP GetFieldDescriptorCount(DWORD* pdwCount) {
        *pdwCount = LF_COUNT;
        return S_OK;
    }
    IFACEMETHODIMP GetFieldDescriptorAt(DWORD i, CREDENTIAL_PROVIDER_FIELD_DESCRIPTOR** ppcpfd) {
        if (i >= LF_COUNT) return E_INVALIDARG;
        CREDENTIAL_PROVIDER_FIELD_DESCRIPTOR* d =
            (CREDENTIAL_PROVIDER_FIELD_DESCRIPTOR*)CoTaskMemAlloc(
                sizeof(CREDENTIAL_PROVIDER_FIELD_DESCRIPTOR));
        if (!d) return E_OUTOFMEMORY;
        *d = kFields[i];
        d->pszLabel = nullptr;
        if (kFields[i].pszLabel) {
            HRESULT hr = SHStrDupW(kFields[i].pszLabel, &d->pszLabel);
            if (FAILED(hr)) { CoTaskMemFree(d); return hr; }
        }
        *ppcpfd = d;
        return S_OK;
    }
    IFACEMETHODIMP GetCredentialCount(DWORD* pdwCount, DWORD* pdwDefault,
                                      BOOL* pbAutoLogonWithDefault) {
        *pdwCount = (_enabled && _cred) ? 1 : 0;
        *pdwDefault = (_enabled && _cred) ? 0 : CREDENTIAL_PROVIDER_NO_DEFAULT;
        *pbAutoLogonWithDefault = (_enabled && _cred && _cred->IsReady()) ? TRUE : FALSE;
        return S_OK;
    }
    IFACEMETHODIMP GetCredentialAt(DWORD i, ICredentialProviderCredential** ppcpc) {
        if (i != 0 || !_cred) return E_INVALIDARG;
        _cred->AddRef();
        *ppcpc = _cred;
        return S_OK;
    }

private:
    LONG _ref;
    bool _enabled = false;
    CREDENTIAL_PROVIDER_USAGE_SCENARIO _cpus = CPUS_INVALID;
    ICredentialProviderEvents* _events = nullptr;
    UINT_PTR _adviseCtx = 0;
    LumenCredential* _cred = nullptr;
};

// ----------------------------------------------------------- class factory
class LumenFactory : public IClassFactory {
public:
    IFACEMETHODIMP_(ULONG) AddRef() { return 2; }
    IFACEMETHODIMP_(ULONG) Release() { return 1; }
    IFACEMETHODIMP QueryInterface(REFIID riid, void** ppv) {
        if (riid == IID_IUnknown || riid == IID_IClassFactory) {
            *ppv = static_cast<IClassFactory*>(this);
            return S_OK;
        }
        *ppv = nullptr;
        return E_NOINTERFACE;
    }
    IFACEMETHODIMP CreateInstance(IUnknown* outer, REFIID riid, void** ppv) {
        if (outer) return CLASS_E_NOAGGREGATION;
        // Crash safeguard: after 2 sign-in screen crashes Lumen switches itself off.
        if (!guard::AllowLoad()) return CLASS_E_CLASSNOTAVAILABLE;
        LumenProvider* p = new (std::nothrow) LumenProvider();
        if (!p) return E_OUTOFMEMORY;
        HRESULT hr = p->QueryInterface(riid, ppv);
        p->Release();
        return hr;
    }
    IFACEMETHODIMP LockServer(BOOL lock) {
        if (lock) InterlockedIncrement(&g_cRef); else InterlockedDecrement(&g_cRef);
        return S_OK;
    }
};
static LumenFactory g_factory;

BOOL WINAPI DllMain(HINSTANCE hInst, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) {
        g_hInst = hInst;
        DisableThreadLibraryCalls(hInst);
    }
    return TRUE;
}

STDAPI DllCanUnloadNow() { return g_cRef == 0 ? S_OK : S_FALSE; }

STDAPI DllGetClassObject(REFCLSID rclsid, REFIID riid, void** ppv) {
    if (rclsid == CLSID_LumenProvider) return g_factory.QueryInterface(riid, ppv);
    *ppv = nullptr;
    return CLASS_E_CLASSNOTAVAILABLE;
}
