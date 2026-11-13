// CheatCraft Native DirectX 11 Present-Hook Overlay
// Hooks IDXGISwapChain::Present and IDXGISwapChain::ResizeBuffers via vtable
// patching for Exclusive Fullscreen DX11 games, rendering a lightweight GDI/D3D11
// HUD (active cheats, FPS, virtual crosshair) driven by shared memory IPC.

#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <d3d11.h>
#include <dxgi.h>
#include <d3dcompiler.h>

#include <algorithm>
#include <atomic>
#include <cstdint>
#include <cstdio>
#include <cstring>

#ifdef _MSC_VER
#pragma comment(lib, "d3d11.lib")
#pragma comment(lib, "dxgi.lib")
#pragma comment(lib, "d3dcompiler.lib")
#pragma comment(lib, "gdi32.lib")
#pragma comment(lib, "user32.lib")
#endif

namespace {

// ---------------------------------------------------------------------------
// Shared Memory IPC Layout (must match native_overlay/overlay_bridge.py)
// ---------------------------------------------------------------------------
constexpr uint32_t IPC_MAGIC = 0x43434855u; // "CCHU"
constexpr uint32_t IPC_VERSION = 1u;
constexpr size_t MAX_CHEATS = 32;
constexpr size_t MAX_NAME_LEN = 64;
constexpr wchar_t SHM_NAME_LOCAL[] = L"Local\\CheatCraftOverlayState";
constexpr wchar_t SHM_NAME_GLOBAL[] = L"CheatCraftOverlayState";

#pragma pack(push, 1)
struct CheatEntryIPC {
    char name[MAX_NAME_LEN];
    uint8_t active;
    uint8_t pad[3];
};

struct OverlayStateIPC {
    uint32_t magic;
    uint32_t version;
    uint32_t sequence;
    uint8_t hud_visible;
    uint8_t crosshair_enabled;
    uint8_t connected;
    uint8_t reserved;
    uint32_t crosshair_color; // 0x00RRGGBB
    uint32_t external_fps;
    uint32_t cheat_count;
    CheatEntryIPC cheats[MAX_CHEATS];
};
#pragma pack(pop)

// ---------------------------------------------------------------------------
// HUD Layout Constants
// ---------------------------------------------------------------------------
constexpr int HUD_WIDTH = 300;
constexpr int HUD_HEIGHT = 400;
constexpr int HUD_MARGIN_X = 24;
constexpr int HUD_MARGIN_Y = 24;
constexpr int CROSSHAIR_SIZE = 24;

// ---------------------------------------------------------------------------
// Global Hook & D3D11 State
// ---------------------------------------------------------------------------
HMODULE g_module = nullptr;
HANDLE g_workerThread = nullptr;
std::atomic<bool> g_running{false};
std::atomic<bool> g_hookInstalled{false};

using PresentFn = HRESULT(STDMETHODCALLTYPE*)(IDXGISwapChain*, UINT, UINT);
using ResizeBuffersFn = HRESULT(STDMETHODCALLTYPE*)(IDXGISwapChain*, UINT, UINT, UINT, DXGI_FORMAT, UINT);

void** g_swapChainVtable = nullptr;
PresentFn g_origPresent = nullptr;
ResizeBuffersFn g_origResizeBuffers = nullptr;

// IPC mapping
HANDLE g_shmHandle = nullptr;
const OverlayStateIPC* g_shmView = nullptr;
OverlayStateIPC g_cachedState{};
uint32_t g_lastSequence = 0;
bool g_localHudVisible = true;
bool g_insertWasDown = false;

// D3D11 resources (bound to the game's swapchain device)
ID3D11Device* g_device = nullptr;
ID3D11DeviceContext* g_context = nullptr;
ID3D11RenderTargetView* g_rtv = nullptr;
ID3D11VertexShader* g_vs = nullptr;
ID3D11PixelShader* g_ps = nullptr;
ID3D11SamplerState* g_sampler = nullptr;
ID3D11BlendState* g_blendState = nullptr;
ID3D11DepthStencilState* g_depthState = nullptr;
ID3D11RasterizerState* g_rasterState = nullptr;

ID3D11Texture2D* g_hudTex = nullptr;
ID3D11ShaderResourceView* g_hudSrv = nullptr;

ID3D11Texture2D* g_crossTex = nullptr;
ID3D11ShaderResourceView* g_crossSrv = nullptr;
uint32_t g_lastCrossColor = 0xFFFFFFFFu;

// GDI offscreen DIBSection for crisp HUD text rendering
HDC g_memDC = nullptr;
HBITMAP g_dibBitmap = nullptr;
HBITMAP g_oldBitmap = nullptr;
uint32_t* g_dibBits = nullptr;
HFONT g_fontTitle = nullptr;
HFONT g_fontBody = nullptr;
HFONT g_fontSmall = nullptr;

// FPS measurement inside Present()
LARGE_INTEGER g_qpcFreq{};
LARGE_INTEGER g_qpcLast{};
uint32_t g_frameCounter = 0;
uint32_t g_measuredFps = 0;
bool g_hudDirty = true;

// ---------------------------------------------------------------------------
// Embedded HLSL Shaders (fullscreen/positioned quad via SV_VertexID)
// ---------------------------------------------------------------------------
const char* kOverlayVS = R"(
struct VSOut {
    float4 pos : SV_POSITION;
    float2 uv  : TEXCOORD0;
};

cbuffer QuadRect : register(b0) {
    float4 rectNDC; // (xMin, yMax, xMax, yMin) in NDC [-1, 1]
};

VSOut main(uint vid : SV_VertexID) {
    VSOut o;
    float2 uvs[4] = {
        float2(0.0f, 0.0f),
        float2(1.0f, 0.0f),
        float2(0.0f, 1.0f),
        float2(1.0f, 1.0f)
    };
    float2 pos[4] = {
        float2(rectNDC.x, rectNDC.y),
        float2(rectNDC.z, rectNDC.y),
        float2(rectNDC.x, rectNDC.w),
        float2(rectNDC.z, rectNDC.w)
    };
    o.pos = float4(pos[vid], 0.0f, 1.0f);
    o.uv  = uvs[vid];
    return o;
}
)";

const char* kOverlayPS = R"(
Texture2D texOverlay : register(t0);
SamplerState samLinear : register(s0);

struct PSIn {
    float4 pos : SV_POSITION;
    float2 uv  : TEXCOORD0;
};

float4 main(PSIn i) : SV_TARGET {
    return texOverlay.Sample(samLinear, i.uv);
}
)";

ID3D11Buffer* g_rectCB = nullptr;

struct QuadRectCB {
    float xMin;
    float yMax;
    float xMax;
    float yMin;
};

// ---------------------------------------------------------------------------
// Utility Helpers
// ---------------------------------------------------------------------------
template <typename T>
void SafeRelease(T*& ptr) {
    if (ptr) {
        ptr->Release();
        ptr = nullptr;
    }
}

void OpenSharedMemory() {
    if (g_shmView) {
        return;
    }
    g_shmHandle = OpenFileMappingW(FILE_MAP_READ, FALSE, SHM_NAME_LOCAL);
    if (!g_shmHandle) {
        g_shmHandle = OpenFileMappingW(FILE_MAP_READ, FALSE, SHM_NAME_GLOBAL);
    }
    if (g_shmHandle) {
        g_shmView = static_cast<const OverlayStateIPC*>(
            MapViewOfFile(g_shmHandle, FILE_MAP_READ, 0, 0, sizeof(OverlayStateIPC)));
        if (!g_shmView) {
            CloseHandle(g_shmHandle);
            g_shmHandle = nullptr;
        }
    }
}

void CloseSharedMemory() {
    if (g_shmView) {
        UnmapViewOfFile(g_shmView);
        g_shmView = nullptr;
    }
    if (g_shmHandle) {
        CloseHandle(g_shmHandle);
        g_shmHandle = nullptr;
    }
}

void PollIPCState() {
    if (!g_shmView) {
        OpenSharedMemory();
        if (!g_shmView) {
            return;
        }
    }

    if (g_shmView->magic != IPC_MAGIC || g_shmView->version != IPC_VERSION) {
        return;
    }

    const uint32_t seq = g_shmView->sequence;
    if (seq != g_lastSequence) {
        OverlayStateIPC snapshot{};
        std::memcpy(&snapshot, g_shmView, sizeof(OverlayStateIPC));
        if (snapshot.magic == IPC_MAGIC && snapshot.version == IPC_VERSION) {
            if (snapshot.cheat_count > MAX_CHEATS) {
                snapshot.cheat_count = static_cast<uint32_t>(MAX_CHEATS);
            }
            g_cachedState = snapshot;
            g_localHudVisible = (snapshot.hud_visible != 0);
            g_lastSequence = seq;
            g_hudDirty = true;
        }
    }
}

void InitGDIResources() {
    if (g_memDC) {
        return;
    }

    HDC screenDC = GetDC(nullptr);
    g_memDC = CreateCompatibleDC(screenDC);
    ReleaseDC(nullptr, screenDC);

    BITMAPINFO bmi{};
    bmi.bmiHeader.biSize = sizeof(BITMAPINFOHEADER);
    bmi.bmiHeader.biWidth = HUD_WIDTH;
    bmi.bmiHeader.biHeight = -HUD_HEIGHT; // Top-down DIB
    bmi.bmiHeader.biPlanes = 1;
    bmi.bmiHeader.biBitCount = 32;
    bmi.bmiHeader.biCompression = BI_RGB;

    void* bits = nullptr;
    g_dibBitmap = CreateDIBSection(g_memDC, &bmi, DIB_RGB_COLORS, &bits, nullptr, 0);
    g_dibBits = static_cast<uint32_t*>(bits);
    if (g_dibBitmap) {
        g_oldBitmap = static_cast<HBITMAP>(SelectObject(g_memDC, g_dibBitmap));
    }

    g_fontTitle = CreateFontW(18, 0, 0, 0, FW_BOLD, FALSE, FALSE, FALSE,
                              DEFAULT_CHARSET, OUT_DEFAULT_PRECIS, CLIP_DEFAULT_PRECIS,
                              CLEARTYPE_QUALITY, DEFAULT_PITCH | FF_SWISS, L"Segoe UI");
    g_fontBody = CreateFontW(15, 0, 0, 0, FW_NORMAL, FALSE, FALSE, FALSE,
                             DEFAULT_CHARSET, OUT_DEFAULT_PRECIS, CLIP_DEFAULT_PRECIS,
                             CLEARTYPE_QUALITY, DEFAULT_PITCH | FF_SWISS, L"Segoe UI");
    g_fontSmall = CreateFontW(13, 0, 0, 0, FW_BOLD, FALSE, FALSE, FALSE,
                              DEFAULT_CHARSET, OUT_DEFAULT_PRECIS, CLIP_DEFAULT_PRECIS,
                              CLEARTYPE_QUALITY, DEFAULT_PITCH | FF_SWISS, L"Consolas");
}

void CleanupGDIResources() {
    if (g_memDC && g_oldBitmap) {
        SelectObject(g_memDC, g_oldBitmap);
        g_oldBitmap = nullptr;
    }
    if (g_dibBitmap) {
        DeleteObject(g_dibBitmap);
        g_dibBitmap = nullptr;
        g_dibBits = nullptr;
    }
    if (g_fontTitle) { DeleteObject(g_fontTitle); g_fontTitle = nullptr; }
    if (g_fontBody) { DeleteObject(g_fontBody); g_fontBody = nullptr; }
    if (g_fontSmall) { DeleteObject(g_fontSmall); g_fontSmall = nullptr; }
    if (g_memDC) {
        DeleteDC(g_memDC);
        g_memDC = nullptr;
    }
}

void DrawWideText(int x, int y, int w, int h, const wchar_t* text, COLORREF color, HFONT font, UINT format = DT_LEFT | DT_VCENTER | DT_SINGLELINE) {
    SetBkMode(g_memDC, TRANSPARENT);
    SetTextColor(g_memDC, color);
    HFONT prev = static_cast<HFONT>(SelectObject(g_memDC, font));
    RECT rc{x, y, x + w, y + h};
    DrawTextW(g_memDC, text, -1, &rc, format);
    SelectObject(g_memDC, prev);
}

void RenderHUDToTexture() {
    if (!g_memDC || !g_dibBits || !g_hudTex || !g_context) {
        return;
    }

    // Fill with sentinel alpha 0x01 and dark #12121F background
    const uint32_t bgSentinel = 0x0112121Fu;
    const size_t totalPixels = static_cast<size_t>(HUD_WIDTH) * HUD_HEIGHT;
    std::fill_n(g_dibBits, totalPixels, bgSentinel);

    // Neon cyan border (#00D2FF)
    HBRUSH borderBrush = CreateSolidBrush(RGB(0, 210, 255));
    RECT fullRc{0, 0, HUD_WIDTH, HUD_HEIGHT};
    FrameRect(g_memDC, &fullRc, borderBrush);
    DeleteObject(borderBrush);

    // Header
    DrawWideText(12, 10, HUD_WIDTH - 24, 24, L"CHEATCRAFT HUD PRO (DX11)", RGB(0, 210, 255), g_fontTitle, DT_CENTER | DT_VCENTER | DT_SINGLELINE);
    DrawWideText(12, 34, HUD_WIDTH - 24, 18, L"[INSERT] Ocultar / Exibir", RGB(122, 122, 153), g_fontBody, DT_CENTER | DT_VCENTER | DT_SINGLELINE);

    // Status & FPS
    const bool isConnected = (g_shmView != nullptr && g_cachedState.connected != 0);
    DrawWideText(14, 58, 130, 20, isConnected ? L"\u25CF Conectado" : L"\u25CF Stand-alone",
                 isConnected ? RGB(0, 255, 102) : RGB(255, 170, 0), g_fontSmall);

    uint32_t displayFps = g_measuredFps > 0 ? g_measuredFps : g_cachedState.external_fps;
    wchar_t fpsBuf[32];
    std::swprintf(fpsBuf, 32, L"FPS: %u", displayFps);
    DrawWideText(150, 58, HUD_WIDTH - 164, 20, fpsBuf, RGB(255, 204, 0), g_fontSmall, DT_RIGHT | DT_VCENTER | DT_SINGLELINE);

    // Section title
    DrawWideText(14, 86, HUD_WIDTH - 28, 18, L"MODIFICADORES ATIVOS:", RGB(153, 153, 187), g_fontSmall);

    // Cheat list
    int yPos = 110;
    const uint32_t count = (std::min)(g_cachedState.cheat_count, static_cast<uint32_t>(MAX_CHEATS));
    if (count == 0) {
        DrawWideText(14, yPos, HUD_WIDTH - 28, 20, L"Nenhum cheat carregado", RGB(110, 110, 140), g_fontBody);
    } else {
        for (uint32_t i = 0; i < count && yPos + 22 < HUD_HEIGHT - 36; ++i) {
            char safeName[MAX_NAME_LEN + 1]{};
            std::memcpy(safeName, g_cachedState.cheats[i].name, MAX_NAME_LEN);
            wchar_t wName[MAX_NAME_LEN + 1]{};
            MultiByteToWideChar(CP_UTF8, 0, safeName, -1, wName, MAX_NAME_LEN);

            const bool active = (g_cachedState.cheats[i].active != 0);
            DrawWideText(14, yPos, HUD_WIDTH - 80, 20, wName, RGB(255, 255, 255), g_fontBody, DT_LEFT | DT_VCENTER | DT_SINGLELINE | DT_END_ELLIPSIS);
            DrawWideText(HUD_WIDTH - 68, yPos, 54, 20, active ? L"ATIVO" : L"OFF",
                         active ? RGB(0, 255, 102) : RGB(102, 102, 136), g_fontSmall, DT_RIGHT | DT_VCENTER | DT_SINGLELINE);
            yPos += 22;
        }
    }

    // Footer crosshair indicator
    const bool crossOn = (g_cachedState.crosshair_enabled != 0);
    DrawWideText(14, HUD_HEIGHT - 30, HUD_WIDTH - 28, 22,
                 crossOn ? L"Mira Virtual: ATIVA" : L"Mira Virtual: OFF",
                 crossOn ? RGB(0, 255, 204) : RGB(170, 170, 190), g_fontSmall, DT_CENTER | DT_VCENTER | DT_SINGLELINE);

    // Fix GDI zero-alpha: untouched sentinel -> translucent 0xDC, GDI-drawn -> opaque 0xFF
    for (size_t i = 0; i < totalPixels; ++i) {
        const uint32_t px = g_dibBits[i];
        if ((px & 0xFF000000u) == 0x01000000u) {
            g_dibBits[i] = (px & 0x00FFFFFFu) | 0xDC000000u;
        } else {
            g_dibBits[i] = px | 0xFF000000u;
        }
    }

    D3D11_MAPPED_SUBRESOURCE mapped{};
    if (SUCCEEDED(g_context->Map(g_hudTex, 0, D3D11_MAP_WRITE_DISCARD, 0, &mapped))) {
        const uint8_t* src = reinterpret_cast<const uint8_t*>(g_dibBits);
        uint8_t* dst = static_cast<uint8_t*>(mapped.pData);
        const UINT rowBytes = HUD_WIDTH * 4;
        for (int row = 0; row < HUD_HEIGHT; ++row) {
            std::memcpy(dst + row * mapped.RowPitch, src + row * rowBytes, rowBytes);
        }
        g_context->Unmap(g_hudTex, 0);
    }
    g_hudDirty = false;
}

void UpdateCrosshairTexture(uint32_t rgbColor) {
    if (!g_crossTex || !g_context || rgbColor == g_lastCrossColor) {
        return;
    }

    uint32_t pixels[CROSSHAIR_SIZE * CROSSHAIR_SIZE]{};
    const uint32_t bgraColor = 0xFF000000u | (rgbColor & 0x00FFFFFFu);
    const uint32_t centerDot = 0xFFFFFFFFu;
    const int c = CROSSHAIR_SIZE / 2;

    for (int y = 2; y < CROSSHAIR_SIZE - 2; ++y) {
        pixels[y * CROSSHAIR_SIZE + c] = bgraColor;
        pixels[y * CROSSHAIR_SIZE + (c - 1)] = bgraColor;
    }
    for (int x = 2; x < CROSSHAIR_SIZE - 2; ++x) {
        pixels[c * CROSSHAIR_SIZE + x] = bgraColor;
        pixels[(c - 1) * CROSSHAIR_SIZE + x] = bgraColor;
    }
    pixels[c * CROSSHAIR_SIZE + c] = centerDot;
    pixels[(c - 1) * CROSSHAIR_SIZE + c] = centerDot;
    pixels[c * CROSSHAIR_SIZE + (c - 1)] = centerDot;
    pixels[(c - 1) * CROSSHAIR_SIZE + (c - 1)] = centerDot;

    D3D11_MAPPED_SUBRESOURCE mapped{};
    if (SUCCEEDED(g_context->Map(g_crossTex, 0, D3D11_MAP_WRITE_DISCARD, 0, &mapped))) {
        const uint8_t* src = reinterpret_cast<const uint8_t*>(pixels);
        uint8_t* dst = static_cast<uint8_t*>(mapped.pData);
        const UINT rowBytes = CROSSHAIR_SIZE * 4;
        for (int row = 0; row < CROSSHAIR_SIZE; ++row) {
            std::memcpy(dst + row * mapped.RowPitch, src + row * rowBytes, rowBytes);
        }
        g_context->Unmap(g_crossTex, 0);
    }
    g_lastCrossColor = rgbColor;
}

bool CreateBackbufferRTV(IDXGISwapChain* swapChain) {
    if (g_rtv || !g_device) {
        return g_rtv != nullptr;
    }
    ID3D11Texture2D* backbuffer = nullptr;
    if (SUCCEEDED(swapChain->GetBuffer(0, __uuidof(ID3D11Texture2D), reinterpret_cast<void**>(&backbuffer)))) {
        g_device->CreateRenderTargetView(backbuffer, nullptr, &g_rtv);
        backbuffer->Release();
    }
    return g_rtv != nullptr;
}

bool InitD3D11Resources(IDXGISwapChain* swapChain) {
    if (g_device) {
        return CreateBackbufferRTV(swapChain);
    }

    if (FAILED(swapChain->GetDevice(__uuidof(ID3D11Device), reinterpret_cast<void**>(&g_device)))) {
        return false;
    }
    g_device->GetImmediateContext(&g_context);
    if (!g_context) {
        SafeRelease(g_device);
        return false;
    }

    ID3DBlob* vsBlob = nullptr;
    ID3DBlob* psBlob = nullptr;
    if (FAILED(D3DCompile(kOverlayVS, std::strlen(kOverlayVS), nullptr, nullptr, nullptr, "main", "vs_4_0", 0, 0, &vsBlob, nullptr))) {
        SafeRelease(g_context);
        SafeRelease(g_device);
        return false;
    }
    if (FAILED(D3DCompile(kOverlayPS, std::strlen(kOverlayPS), nullptr, nullptr, nullptr, "main", "ps_4_0", 0, 0, &psBlob, nullptr))) {
        SafeRelease(vsBlob);
        SafeRelease(g_context);
        SafeRelease(g_device);
        return false;
    }

    g_device->CreateVertexShader(vsBlob->GetBufferPointer(), vsBlob->GetBufferSize(), nullptr, &g_vs);
    g_device->CreatePixelShader(psBlob->GetBufferPointer(), psBlob->GetBufferSize(), nullptr, &g_ps);
    SafeRelease(vsBlob);
    SafeRelease(psBlob);

    D3D11_BUFFER_DESC cbDesc{};
    cbDesc.ByteWidth = sizeof(QuadRectCB);
    cbDesc.Usage = D3D11_USAGE_DYNAMIC;
    cbDesc.BindFlags = D3D11_BIND_CONSTANT_BUFFER;
    cbDesc.CPUAccessFlags = D3D11_CPU_ACCESS_WRITE;
    g_device->CreateBuffer(&cbDesc, nullptr, &g_rectCB);

    D3D11_SAMPLER_DESC sampDesc{};
    sampDesc.Filter = D3D11_FILTER_MIN_MAG_MIP_POINT;
    sampDesc.AddressU = D3D11_TEXTURE_ADDRESS_CLAMP;
    sampDesc.AddressV = D3D11_TEXTURE_ADDRESS_CLAMP;
    sampDesc.AddressW = D3D11_TEXTURE_ADDRESS_CLAMP;
    g_device->CreateSamplerState(&sampDesc, &g_sampler);

    D3D11_BLEND_DESC blendDesc{};
    blendDesc.RenderTarget[0].BlendEnable = TRUE;
    blendDesc.RenderTarget[0].SrcBlend = D3D11_BLEND_SRC_ALPHA;
    blendDesc.RenderTarget[0].DestBlend = D3D11_BLEND_INV_SRC_ALPHA;
    blendDesc.RenderTarget[0].BlendOp = D3D11_BLEND_OP_ADD;
    blendDesc.RenderTarget[0].SrcBlendAlpha = D3D11_BLEND_ONE;
    blendDesc.RenderTarget[0].DestBlendAlpha = D3D11_BLEND_INV_SRC_ALPHA;
    blendDesc.RenderTarget[0].BlendOpAlpha = D3D11_BLEND_OP_ADD;
    blendDesc.RenderTarget[0].RenderTargetWriteMask = D3D11_COLOR_WRITE_ENABLE_ALL;
    g_device->CreateBlendState(&blendDesc, &g_blendState);

    D3D11_DEPTH_STENCIL_DESC dsDesc{};
    dsDesc.DepthEnable = FALSE;
    dsDesc.DepthWriteMask = D3D11_DEPTH_WRITE_MASK_ZERO;
    g_device->CreateDepthStencilState(&dsDesc, &g_depthState);

    D3D11_RASTERIZER_DESC rsDesc{};
    rsDesc.FillMode = D3D11_FILL_SOLID;
    rsDesc.CullMode = D3D11_CULL_NONE;
    g_device->CreateRasterizerState(&rsDesc, &g_rasterState);

    auto createDynamicTex = [](int w, int h, ID3D11Texture2D*& tex, ID3D11ShaderResourceView*& srv) {
        D3D11_TEXTURE2D_DESC td{};
        td.Width = static_cast<UINT>(w);
        td.Height = static_cast<UINT>(h);
        td.MipLevels = 1;
        td.ArraySize = 1;
        td.Format = DXGI_FORMAT_B8G8R8A8_UNORM;
        td.SampleDesc.Count = 1;
        td.Usage = D3D11_USAGE_DYNAMIC;
        td.BindFlags = D3D11_BIND_SHADER_RESOURCE;
        td.CPUAccessFlags = D3D11_CPU_ACCESS_WRITE;
        if (SUCCEEDED(g_device->CreateTexture2D(&td, nullptr, &tex))) {
            g_device->CreateShaderResourceView(tex, nullptr, &srv);
        }
    };

    createDynamicTex(HUD_WIDTH, HUD_HEIGHT, g_hudTex, g_hudSrv);
    createDynamicTex(CROSSHAIR_SIZE, CROSSHAIR_SIZE, g_crossTex, g_crossSrv);

    InitGDIResources();
    QueryPerformanceFrequency(&g_qpcFreq);
    QueryPerformanceCounter(&g_qpcLast);
    g_hudDirty = true;

    return CreateBackbufferRTV(swapChain);
}

void CleanupD3D11Resources() {
    SafeRelease(g_rtv);
    SafeRelease(g_hudSrv);
    SafeRelease(g_hudTex);
    SafeRelease(g_crossSrv);
    SafeRelease(g_crossTex);
    SafeRelease(g_rectCB);
    SafeRelease(g_sampler);
    SafeRelease(g_blendState);
    SafeRelease(g_depthState);
    SafeRelease(g_rasterState);
    SafeRelease(g_ps);
    SafeRelease(g_vs);
    SafeRelease(g_context);
    SafeRelease(g_device);
    CleanupGDIResources();
}

void DrawQuad(ID3D11ShaderResourceView* srv, float px, float py, float pw, float ph, float vpW, float vpH) {
    if (!srv || !g_rectCB || vpW <= 0.0f || vpH <= 0.0f) {
        return;
    }

    QuadRectCB rect{};
    rect.xMin = (px / vpW) * 2.0f - 1.0f;
    rect.xMax = ((px + pw) / vpW) * 2.0f - 1.0f;
    rect.yMax = 1.0f - (py / vpH) * 2.0f;
    rect.yMin = 1.0f - ((py + ph) / vpH) * 2.0f;

    D3D11_MAPPED_SUBRESOURCE mapped{};
    if (SUCCEEDED(g_context->Map(g_rectCB, 0, D3D11_MAP_WRITE_DISCARD, 0, &mapped))) {
        std::memcpy(mapped.pData, &rect, sizeof(rect));
        g_context->Unmap(g_rectCB, 0);
    }

    g_context->VSSetConstantBuffers(0, 1, &g_rectCB);
    g_context->PSSetShaderResources(0, 1, &srv);
    g_context->Draw(4, 0);
}

// ---------------------------------------------------------------------------
// Hooked IDXGISwapChain Methods
// ---------------------------------------------------------------------------
HRESULT STDMETHODCALLTYPE HookedPresent(IDXGISwapChain* swapChain, UINT syncInterval, UINT flags) {
    if (g_running.load() && InitD3D11Resources(swapChain)) {
        // Measure real game FPS
        ++g_frameCounter;
        LARGE_INTEGER now{};
        QueryPerformanceCounter(&now);
        const double elapsed = static_cast<double>(now.QuadPart - g_qpcLast.QuadPart) / static_cast<double>(g_qpcFreq.QuadPart);
        if (elapsed >= 0.5) {
            g_measuredFps = static_cast<uint32_t>(g_frameCounter / elapsed);
            g_frameCounter = 0;
            g_qpcLast = now;
            g_hudDirty = true;
        }

        // Edge-triggered [INSERT] toggle inside fullscreen games
        const bool insertDown = (GetAsyncKeyState(VK_INSERT) & 0x8000) != 0;
        if (insertDown && !g_insertWasDown) {
            g_localHudVisible = !g_localHudVisible;
        }
        g_insertWasDown = insertDown;

        PollIPCState();

        const bool drawHud = g_localHudVisible;
        const bool drawCrosshair = (g_cachedState.crosshair_enabled != 0);

        if (drawHud || drawCrosshair) {
            DXGI_SWAP_CHAIN_DESC scDesc{};
            swapChain->GetDesc(&scDesc);
            const float vpW = static_cast<float>(scDesc.BufferDesc.Width);
            const float vpH = static_cast<float>(scDesc.BufferDesc.Height);

            if (drawHud && g_hudDirty) {
                RenderHUDToTexture();
            }
            if (drawCrosshair) {
                const uint32_t color = g_cachedState.crosshair_color ? g_cachedState.crosshair_color : 0x00FFCCu;
                UpdateCrosshairTexture(color);
            }

            // Save minimal pipeline state
            ID3D11RenderTargetView* prevRtv = nullptr;
            ID3D11DepthStencilView* prevDsv = nullptr;
            g_context->OMGetRenderTargets(1, &prevRtv, &prevDsv);

            D3D11_VIEWPORT vp{0.0f, 0.0f, vpW, vpH, 0.0f, 1.0f};
            g_context->RSSetViewports(1, &vp);
            g_context->OMSetRenderTargets(1, &g_rtv, nullptr);
            g_context->OMSetBlendState(g_blendState, nullptr, 0xFFFFFFFF);
            g_context->OMSetDepthStencilState(g_depthState, 0);
            g_context->RSSetState(g_rasterState);
            g_context->IASetInputLayout(nullptr);
            g_context->IASetPrimitiveTopology(D3D11_PRIMITIVE_TOPOLOGY_TRIANGLESTRIP);
            g_context->VSSetShader(g_vs, nullptr, 0);
            g_context->PSSetShader(g_ps, nullptr, 0);
            g_context->PSSetSamplers(0, 1, &g_sampler);

            if (drawHud) {
                DrawQuad(g_hudSrv, static_cast<float>(HUD_MARGIN_X), static_cast<float>(HUD_MARGIN_Y),
                         static_cast<float>(HUD_WIDTH), static_cast<float>(HUD_HEIGHT), vpW, vpH);
            }
            if (drawCrosshair) {
                const float cx = (vpW - CROSSHAIR_SIZE) * 0.5f;
                const float cy = (vpH - CROSSHAIR_SIZE) * 0.5f;
                DrawQuad(g_crossSrv, cx, cy, static_cast<float>(CROSSHAIR_SIZE), static_cast<float>(CROSSHAIR_SIZE), vpW, vpH);
            }

            g_context->OMSetRenderTargets(1, &prevRtv, prevDsv);
            SafeRelease(prevRtv);
            SafeRelease(prevDsv);
        }
    }

    return g_origPresent(swapChain, syncInterval, flags);
}

HRESULT STDMETHODCALLTYPE HookedResizeBuffers(
    IDXGISwapChain* swapChain, UINT bufferCount, UINT width, UINT height, DXGI_FORMAT newFormat, UINT swapChainFlags) {
    SafeRelease(g_rtv);
    return g_origResizeBuffers(swapChain, bufferCount, width, height, newFormat, swapChainFlags);
}

// ---------------------------------------------------------------------------
// VTable Hook Installation & Teardown
// ---------------------------------------------------------------------------
bool PatchVtableSlot(void** vtable, size_t index, void* hookFn, void** origOut) {
    DWORD oldProtect = 0;
    if (!VirtualProtect(&vtable[index], sizeof(void*), PAGE_EXECUTE_READWRITE, &oldProtect)) {
        return false;
    }
    if (origOut) {
        *origOut = vtable[index];
    }
    vtable[index] = hookFn;
    VirtualProtect(&vtable[index], sizeof(void*), oldProtect, &oldProtect);
    return true;
}

bool InstallDX11Hook() {
    WNDCLASSEXW wc{};
    wc.cbSize = sizeof(wc);
    wc.lpfnWndProc = DefWindowProcW;
    wc.hInstance = GetModuleHandleW(nullptr);
    wc.lpszClassName = L"CheatCraftDummyDX11Wnd";
    RegisterClassExW(&wc);

    HWND dummyHwnd = CreateWindowExW(
        0, wc.lpszClassName, L"", WS_OVERLAPPEDWINDOW,
        0, 0, 100, 100, nullptr, nullptr, wc.hInstance, nullptr);
    if (!dummyHwnd) {
        UnregisterClassW(wc.lpszClassName, wc.hInstance);
        return false;
    }

    DXGI_SWAP_CHAIN_DESC scd{};
    scd.BufferCount = 1;
    scd.BufferDesc.Format = DXGI_FORMAT_R8G8B8A8_UNORM;
    scd.BufferUsage = DXGI_USAGE_RENDER_TARGET_OUTPUT;
    scd.OutputWindow = dummyHwnd;
    scd.SampleDesc.Count = 1;
    scd.Windowed = TRUE;
    scd.SwapEffect = DXGI_SWAP_EFFECT_DISCARD;

    IDXGISwapChain* dummySwapChain = nullptr;
    ID3D11Device* dummyDevice = nullptr;
    ID3D11DeviceContext* dummyContext = nullptr;
    D3D_FEATURE_LEVEL featureLevel = D3D_FEATURE_LEVEL_11_0;

    HRESULT hr = D3D11CreateDeviceAndSwapChain(
        nullptr, D3D_DRIVER_TYPE_HARDWARE, nullptr, 0, &featureLevel, 1,
        D3D11_SDK_VERSION, &scd, &dummySwapChain, &dummyDevice, nullptr, &dummyContext);

    bool ok = false;
    if (SUCCEEDED(hr) && dummySwapChain) {
        g_swapChainVtable = *reinterpret_cast<void***>(dummySwapChain);
        if (g_swapChainVtable) {
            // IDXGISwapChain::Present = vtable[8], ResizeBuffers = vtable[13]
            const bool pOk = PatchVtableSlot(g_swapChainVtable, 8, reinterpret_cast<void*>(&HookedPresent),
                                             reinterpret_cast<void**>(&g_origPresent));
            const bool rOk = PatchVtableSlot(g_swapChainVtable, 13, reinterpret_cast<void*>(&HookedResizeBuffers),
                                             reinterpret_cast<void**>(&g_origResizeBuffers));
            ok = pOk && rOk;
            g_hookInstalled.store(ok);
        }
    }

    SafeRelease(dummyContext);
    SafeRelease(dummyDevice);
    SafeRelease(dummySwapChain);
    DestroyWindow(dummyHwnd);
    UnregisterClassW(wc.lpszClassName, wc.hInstance);
    return ok;
}

void UninstallDX11Hook() {
    if (g_hookInstalled.load() && g_swapChainVtable) {
        if (g_origPresent) {
            PatchVtableSlot(g_swapChainVtable, 8, reinterpret_cast<void*>(g_origPresent), nullptr);
        }
        if (g_origResizeBuffers) {
            PatchVtableSlot(g_swapChainVtable, 13, reinterpret_cast<void*>(g_origResizeBuffers), nullptr);
        }
        g_hookInstalled.store(false);
    }
    CleanupD3D11Resources();
    CloseSharedMemory();
}

DWORD WINAPI OverlayInitThread(LPVOID) {
    OpenSharedMemory();
    InstallDX11Hook();
    return 0;
}

} // namespace

BOOL APIENTRY DllMain(HMODULE hModule, DWORD ul_reason_for_call, LPVOID) {
    if (ul_reason_for_call == DLL_PROCESS_ATTACH) {
        g_module = hModule;
        DisableThreadLibraryCalls(hModule);
        g_running.store(true);
        g_workerThread = CreateThread(nullptr, 0, OverlayInitThread, nullptr, 0, nullptr);
    } else if (ul_reason_for_call == DLL_PROCESS_DETACH) {
        g_running.store(false);
        if (g_workerThread) {
            WaitForSingleObject(g_workerThread, 1000);
            CloseHandle(g_workerThread);
            g_workerThread = nullptr;
        }
        UninstallDX11Hook();
    }
    return TRUE;
}
