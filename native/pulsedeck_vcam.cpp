// PulseDeck Camera — Self-contained Windows x64 DirectShow Virtual Camera Source Filter
// Reads NV12 shared memory frames from "PulseDeckVirtualCamVideo" so Discord, Teams, Zoom,
// Chrome, and OBS see "PulseDeck Camera" natively without requiring OBS Studio.

#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif

#include <windows.h>
#include <objbase.h>
#include <olectl.h>
#include <strmif.h>
#include <amvideo.h>
#include <dvdmedia.h>
#include <vfwmsgs.h>
#include <uuids.h>

#include <atomic>
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <vector>

#ifndef MAKEFOURCC
#define MAKEFOURCC(ch0, ch1, ch2, ch3) \
    ((DWORD)(BYTE)(ch0) | ((DWORD)(BYTE)(ch1) << 8) | \
    ((DWORD)(BYTE)(ch2) << 16) | ((DWORD)(BYTE)(ch3) << 24))
#endif

#ifndef BI_RGB
#define BI_RGB 0L
#endif

namespace {

// {6F7B1290-9A3E-4D1B-B5C8-1D2E3F4A5B6C}
static const GUID CLSID_PulseDeckCamera =
    {0x6f7b1290, 0x9a3e, 0x4d1b, {0xb5, 0xc8, 0x1d, 0x2e, 0x3f, 0x4a, 0x5b, 0x6c}};

static const wchar_t* kFilterName = L"PulseDeck Camera";
static const wchar_t* kClsidStr = L"{6F7B1290-9A3E-4D1B-B5C8-1D2E3F4A5B6C}";
static const wchar_t* kCategoryVideoInputStr = L"{860BB310-5D01-11D0-BD3B-00A0C911CE86}";
static const wchar_t* kShmName = L"PulseDeckVirtualCamVideo";

static const GUID kPinCategoryCapture =
    {0xfb6c4281, 0x0353, 0x11d1, {0x90, 0x5f, 0x00, 0x00, 0xc0, 0xcc, 0x16, 0xba}};
static const GUID kPropSetPin =
    {0x9b00f101, 0x1567, 0x11d1, {0xb3, 0xf1, 0x00, 0xaa, 0x00, 0x37, 0x61, 0xc5}};

static const GUID kSubtypeNV12 =
    {0x3231564E, 0x0000, 0x0010, {0x80, 0x00, 0x00, 0xAA, 0x00, 0x38, 0x9B, 0x71}};
static const GUID kSubtypeYUY2 =
    {0x32595559, 0x0000, 0x0010, {0x80, 0x00, 0x00, 0xAA, 0x00, 0x38, 0x9B, 0x71}};
static const GUID kSubtypeRGB24 =
    {0xe436eb7d, 0x524f, 0x11ce, {0x9f, 0x53, 0x00, 0x20, 0xaf, 0x0b, 0xa7, 0x70}};
static const GUID kMediaTypeVideo =
    {0x73646976, 0x0000, 0x0010, {0x80, 0x00, 0x00, 0xAA, 0x00, 0x38, 0x9B, 0x71}};
static const GUID kFormatVideoInfo =
    {0x05589f80, 0xc356, 0x11ce, {0xbf, 0x01, 0x00, 0xaa, 0x00, 0x55, 0x59, 0x5a}};

static HMODULE g_hModule = nullptr;
static std::atomic<LONG> g_dllRefCount{0};

#pragma pack(push, 1)
struct SharedQueueHeader {
    uint32_t write_idx;
    uint32_t read_idx;
    uint32_t state;
    uint32_t offsets[3];
    uint32_t type;
    uint32_t cx;
    uint32_t cy;
    uint32_t _pad;
    uint64_t interval;
    uint32_t reserved[8];
};
#pragma pack(pop)
static_assert(sizeof(SharedQueueHeader) == 80, "Header must match Python struct");

enum class PixFmt { NV12, YUY2, RGB24 };

struct FormatDesc {
    int width;
    int height;
    int fps;
    PixFmt fmt;
};

static const FormatDesc kSupportedFormats[] = {
    {1280, 720, 30, PixFmt::YUY2},
    {1280, 720, 30, PixFmt::NV12},
    {1280, 720, 30, PixFmt::RGB24},
    {1920, 1080, 30, PixFmt::YUY2},
    {1920, 1080, 30, PixFmt::NV12},
    {1920, 1080, 30, PixFmt::RGB24},
    {854, 480, 30, PixFmt::YUY2},
    {854, 480, 30, PixFmt::NV12},
    {640, 480, 30, PixFmt::YUY2},
    {640, 480, 30, PixFmt::RGB24},
};
static constexpr int kNumFormats = static_cast<int>(sizeof(kSupportedFormats) / sizeof(kSupportedFormats[0]));

inline uint8_t clamp_u8(int v) {
    return static_cast<uint8_t>(v < 0 ? 0 : (v > 255 ? 255 : v));
}

bool InitVideoMediaType(AM_MEDIA_TYPE* mt, int w, int h, int fps, PixFmt fmt) {
    if (!mt) return false;
    ZeroMemory(mt, sizeof(AM_MEDIA_TYPE));
    auto* vih = reinterpret_cast<VIDEOINFOHEADER*>(CoTaskMemAlloc(sizeof(VIDEOINFOHEADER)));
    if (!vih) return false;
    ZeroMemory(vih, sizeof(VIDEOINFOHEADER));

    mt->majortype = kMediaTypeVideo;
    mt->bFixedSizeSamples = TRUE;
    mt->bTemporalCompression = FALSE;
    mt->formattype = kFormatVideoInfo;
    mt->cbFormat = sizeof(VIDEOINFOHEADER);
    mt->pbFormat = reinterpret_cast<BYTE*>(vih);

    vih->AvgTimePerFrame = 10000000LL / std::max(1, fps);
    vih->rcSource = {0, 0, w, h};
    vih->rcTarget = {0, 0, w, h};
    vih->bmiHeader.biSize = sizeof(BITMAPINFOHEADER);
    vih->bmiHeader.biWidth = w;
    vih->bmiHeader.biHeight = h;
    vih->bmiHeader.biPlanes = 1;

    if (fmt == PixFmt::NV12) {
        mt->subtype = kSubtypeNV12;
        mt->lSampleSize = static_cast<ULONG>(w * h * 3 / 2);
        vih->bmiHeader.biBitCount = 12;
        vih->bmiHeader.biCompression = MAKEFOURCC('N', 'V', '1', '2');
    } else if (fmt == PixFmt::YUY2) {
        mt->subtype = kSubtypeYUY2;
        mt->lSampleSize = static_cast<ULONG>(w * h * 2);
        vih->bmiHeader.biBitCount = 16;
        vih->bmiHeader.biCompression = MAKEFOURCC('Y', 'U', 'Y', '2');
    } else {
        mt->subtype = kSubtypeRGB24;
        mt->lSampleSize = static_cast<ULONG>(w * h * 3);
        vih->bmiHeader.biBitCount = 24;
        vih->bmiHeader.biCompression = BI_RGB;
    }
    vih->bmiHeader.biSizeImage = mt->lSampleSize;
    vih->dwBitRate = static_cast<DWORD>(mt->lSampleSize * 8LL * fps);
    return true;
}

void FreeMediaTypeContents(AM_MEDIA_TYPE* mt) {
    if (!mt) return;
    if (mt->cbFormat != 0 && mt->pbFormat != nullptr) {
        CoTaskMemFree(mt->pbFormat);
        mt->pbFormat = nullptr;
        mt->cbFormat = 0;
    }
    if (mt->pUnk != nullptr) {
        mt->pUnk->Release();
        mt->pUnk = nullptr;
    }
}

bool CopyMediaType(AM_MEDIA_TYPE* dst, const AM_MEDIA_TYPE* src) {
    if (!dst || !src) return false;
    *dst = *src;
    dst->pbFormat = nullptr;
    dst->pUnk = nullptr;
    if (src->cbFormat > 0 && src->pbFormat != nullptr) {
        dst->pbFormat = reinterpret_cast<BYTE*>(CoTaskMemAlloc(src->cbFormat));
        if (!dst->pbFormat) {
            dst->cbFormat = 0;
            return false;
        }
        memcpy(dst->pbFormat, src->pbFormat, src->cbFormat);
    }
    if (src->pUnk != nullptr) {
        dst->pUnk = src->pUnk;
        dst->pUnk->AddRef();
    }
    return true;
}

bool ExtractFormatParams(const AM_MEDIA_TYPE* mt, int& outW, int& outH, int& outFps, PixFmt& outFmt) {
    if (!mt || mt->majortype != kMediaTypeVideo) return false;
    if (mt->subtype == kSubtypeNV12) outFmt = PixFmt::NV12;
    else if (mt->subtype == kSubtypeYUY2) outFmt = PixFmt::YUY2;
    else if (mt->subtype == kSubtypeRGB24) outFmt = PixFmt::RGB24;
    else return false;

    if (mt->formattype == kFormatVideoInfo && mt->cbFormat >= sizeof(VIDEOINFOHEADER) && mt->pbFormat) {
        const auto* vih = reinterpret_cast<const VIDEOINFOHEADER*>(mt->pbFormat);
        outW = std::abs(vih->bmiHeader.biWidth);
        outH = std::abs(vih->bmiHeader.biHeight);
        outFps = (vih->AvgTimePerFrame > 0) ? static_cast<int>(10000000LL / vih->AvgTimePerFrame) : 30;
        outFps = std::max(5, std::min(60, outFps));
        return outW >= 16 && outH >= 16;
    }
    if (mt->formattype == FORMAT_VideoInfo2 && mt->cbFormat >= sizeof(VIDEOINFOHEADER2) && mt->pbFormat) {
        const auto* vih2 = reinterpret_cast<const VIDEOINFOHEADER2*>(mt->pbFormat);
        outW = std::abs(vih2->bmiHeader.biWidth);
        outH = std::abs(vih2->bmiHeader.biHeight);
        outFps = (vih2->AvgTimePerFrame > 0) ? static_cast<int>(10000000LL / vih2->AvgTimePerFrame) : 30;
        outFps = std::max(5, std::min(60, outFps));
        return outW >= 16 && outH >= 16;
    }
    return false;
}

void ConvertNV12ScaledToOutput(
    const uint8_t* srcNv12,
    int srcW,
    int srcH,
    uint8_t* dst,
    int dstW,
    int dstH,
    PixFmt dstFmt
) {
    const uint8_t* srcY = srcNv12;
    const uint8_t* srcUV = srcNv12 + (srcW * srcH);

    // Fast path: identical resolution NV12 -> NV12
    if (dstFmt == PixFmt::NV12 && srcW == dstW && srcH == dstH) {
        memcpy(dst, srcNv12, static_cast<size_t>(dstW) * dstH * 3 / 2);
        return;
    }

    if (dstFmt == PixFmt::NV12) {
        uint8_t* dstY = dst;
        uint8_t* dstUV = dst + (dstW * dstH);
        for (int y = 0; y < dstH; ++y) {
            int sy = (y * srcH) / dstH;
            const uint8_t* row = srcY + sy * srcW;
            uint8_t* drow = dstY + y * dstW;
            for (int x = 0; x < dstW; ++x) {
                drow[x] = row[(x * srcW) / dstW];
            }
        }
        int halfH = dstH / 2;
        int halfW = dstW / 2;
        int srcHalfW = srcW / 2;
        for (int y = 0; y < halfH; ++y) {
            int sy = (y * (srcH / 2)) / halfH;
            const uint8_t* row = srcUV + sy * srcW;
            uint8_t* drow = dstUV + y * dstW;
            for (int x = 0; x < halfW; ++x) {
                int sx = ((x * srcHalfW) / halfW) * 2;
                drow[x * 2] = row[sx];
                drow[x * 2 + 1] = row[sx + 1];
            }
        }
        return;
    }

    if (dstFmt == PixFmt::YUY2) {
        for (int y = 0; y < dstH; ++y) {
            int sy = (y * srcH) / dstH;
            int sy_uv = sy / 2;
            const uint8_t* rowY = srcY + sy * srcW;
            const uint8_t* rowUV = srcUV + sy_uv * srcW;
            uint8_t* drow = dst + y * dstW * 2;
            for (int x = 0; x < dstW; x += 2) {
                int sx0 = (x * srcW) / dstW;
                int sx1 = ((x + 1) * srcW) / dstW;
                int suv = (sx0 & ~1);
                drow[x * 2 + 0] = rowY[sx0];
                drow[x * 2 + 1] = rowUV[suv];
                drow[x * 2 + 2] = rowY[sx1];
                drow[x * 2 + 3] = rowUV[suv + 1];
            }
        }
        return;
    }

    // RGB24 (DirectShow BI_RGB bottom-up BGR)
    for (int y = 0; y < dstH; ++y) {
        int sy = (y * srcH) / dstH;
        const uint8_t* rowY = srcY + sy * srcW;
        const uint8_t* rowUV = srcUV + (sy / 2) * srcW;
        uint8_t* drow = dst + (dstH - 1 - y) * dstW * 3;
        for (int x = 0; x < dstW; ++x) {
            int sx = (x * srcW) / dstW;
            int suv = (sx & ~1);
            int c = static_cast<int>(rowY[sx]) - 16;
            int d = static_cast<int>(rowUV[suv]) - 128;
            int e = static_cast<int>(rowUV[suv + 1]) - 128;
            int r = (298 * c + 409 * e + 128) >> 8;
            int g = (298 * c - 100 * d - 208 * e + 128) >> 8;
            int b = (298 * c + 516 * d + 128) >> 8;
            drow[x * 3 + 0] = clamp_u8(b);
            drow[x * 3 + 1] = clamp_u8(g);
            drow[x * 3 + 2] = clamp_u8(r);
        }
    }
}

void DrawStandbyFrame(uint8_t* dst, int w, int h, PixFmt fmt, uint64_t tick) {
    // Sleek dark slate background with a soft teal pulse bar in the center
    int cx = w / 2;
    int cy = h / 2;
    int barHalfW = std::max(40, w / 8);
    int pulseX = cx - barHalfW + static_cast<int>((tick * 8) % std::max(1, barHalfW * 2));

    if (fmt == PixFmt::NV12) {
        memset(dst, 20, static_cast<size_t>(w) * h);
        memset(dst + static_cast<size_t>(w) * h, 128, static_cast<size_t>(w) * h / 2);
        // Subtle teal bar around center
        for (int y = std::max(0, cy - 6); y < std::min(h, cy + 6); ++y) {
            for (int x = std::max(0, cx - barHalfW); x < std::min(w, cx + barHalfW); ++x) {
                bool hot = std::abs(x - pulseX) < 18;
                dst[y * w + x] = hot ? 185 : 55;
                if ((y & 1) == 0 && (x & 1) == 0) {
                    int uvOff = w * h + (y / 2) * w + x;
                    dst[uvOff] = hot ? 142 : 134;
                    dst[uvOff + 1] = hot ? 48 : 96;
                }
            }
        }
    } else if (fmt == PixFmt::YUY2) {
        uint8_t* p = dst;
        for (int y = 0; y < h; ++y) {
            bool inY = (y >= cy - 6 && y < cy + 6);
            for (int x = 0; x < w; x += 2) {
                bool inBar = inY && (x >= cx - barHalfW && x < cx + barHalfW);
                bool hot = inBar && (std::abs(x - pulseX) < 18);
                uint8_t yv = hot ? 185 : (inBar ? 55 : 20);
                uint8_t uv = hot ? 142 : (inBar ? 134 : 128);
                uint8_t vv = hot ? 48 : (inBar ? 96 : 128);
                *p++ = yv;
                *p++ = uv;
                *p++ = yv;
                *p++ = vv;
            }
        }
    } else {
        for (int y = 0; y < h; ++y) {
            bool inY = (y >= cy - 6 && y < cy + 6);
            uint8_t* drow = dst + (h - 1 - y) * w * 3;
            for (int x = 0; x < w; ++x) {
                bool inBar = inY && (x >= cx - barHalfW && x < cx + barHalfW);
                bool hot = inBar && (std::abs(x - pulseX) < 18);
                drow[x * 3 + 0] = hot ? 191 : (inBar ? 68 : 16);
                drow[x * 3 + 1] = hot ? 212 : (inBar ? 74 : 12);
                drow[x * 3 + 2] = hot ? 45 : (inBar ? 18 : 8);
            }
        }
    }
}

class CPulseDeckFilter;

// Forward-declared Pin Enumerator
class CEnumPins : public IEnumPins {
public:
    explicit CEnumPins(IPin* pin, ULONG pos = 0) : m_ref(1), m_pin(pin), m_pos(pos) {
        if (m_pin) m_pin->AddRef();
        g_dllRefCount.fetch_add(1);
    }
    virtual ~CEnumPins() {
        if (m_pin) m_pin->Release();
        g_dllRefCount.fetch_sub(1);
    }
    HRESULT STDMETHODCALLTYPE QueryInterface(REFIID riid, void** ppv) override {
        if (!ppv) return E_POINTER;
        if (riid == IID_IUnknown || riid == IID_IEnumPins) {
            *ppv = static_cast<IEnumPins*>(this);
            AddRef();
            return S_OK;
        }
        *ppv = nullptr;
        return E_NOINTERFACE;
    }
    ULONG STDMETHODCALLTYPE AddRef() override { return static_cast<ULONG>(m_ref.fetch_add(1) + 1); }
    ULONG STDMETHODCALLTYPE Release() override {
        LONG r = m_ref.fetch_sub(1) - 1;
        if (r == 0) delete this;
        return static_cast<ULONG>(r);
    }
    HRESULT STDMETHODCALLTYPE Next(ULONG cPins, IPin** ppPins, ULONG* pcFetched) override {
        if (!ppPins) return E_POINTER;
        ULONG fetched = 0;
        if (cPins > 0 && m_pos == 0 && m_pin) {
            ppPins[0] = m_pin;
            m_pin->AddRef();
            m_pos = 1;
            fetched = 1;
        }
        if (pcFetched) *pcFetched = fetched;
        return (fetched == cPins) ? S_OK : S_FALSE;
    }
    HRESULT STDMETHODCALLTYPE Skip(ULONG cPins) override {
        m_pos = std::min<ULONG>(1, m_pos + cPins);
        return (m_pos < 1) ? S_OK : S_FALSE;
    }
    HRESULT STDMETHODCALLTYPE Reset() override {
        m_pos = 0;
        return S_OK;
    }
    HRESULT STDMETHODCALLTYPE Clone(IEnumPins** ppEnum) override {
        if (!ppEnum) return E_POINTER;
        *ppEnum = new CEnumPins(m_pin, m_pos);
        return S_OK;
    }
private:
    std::atomic<LONG> m_ref;
    IPin* m_pin;
    ULONG m_pos;
};

class CEnumMediaTypes : public IEnumMediaTypes {
public:
    explicit CEnumMediaTypes(int pos = 0) : m_ref(1), m_pos(pos) {
        g_dllRefCount.fetch_add(1);
    }
    virtual ~CEnumMediaTypes() {
        g_dllRefCount.fetch_sub(1);
    }
    HRESULT STDMETHODCALLTYPE QueryInterface(REFIID riid, void** ppv) override {
        if (!ppv) return E_POINTER;
        if (riid == IID_IUnknown || riid == IID_IEnumMediaTypes) {
            *ppv = static_cast<IEnumMediaTypes*>(this);
            AddRef();
            return S_OK;
        }
        *ppv = nullptr;
        return E_NOINTERFACE;
    }
    ULONG STDMETHODCALLTYPE AddRef() override { return static_cast<ULONG>(m_ref.fetch_add(1) + 1); }
    ULONG STDMETHODCALLTYPE Release() override {
        LONG r = m_ref.fetch_sub(1) - 1;
        if (r == 0) delete this;
        return static_cast<ULONG>(r);
    }
    HRESULT STDMETHODCALLTYPE Next(ULONG cMediaTypes, AM_MEDIA_TYPE** ppMediaTypes, ULONG* pcFetched) override {
        if (!ppMediaTypes) return E_POINTER;
        ULONG fetched = 0;
        while (fetched < cMediaTypes && m_pos < kNumFormats) {
            auto* mt = reinterpret_cast<AM_MEDIA_TYPE*>(CoTaskMemAlloc(sizeof(AM_MEDIA_TYPE)));
            if (!mt) break;
            const auto& fd = kSupportedFormats[m_pos];
            if (!InitVideoMediaType(mt, fd.width, fd.height, fd.fps, fd.fmt)) {
                CoTaskMemFree(mt);
                break;
            }
            ppMediaTypes[fetched++] = mt;
            ++m_pos;
        }
        if (pcFetched) *pcFetched = fetched;
        return (fetched == cMediaTypes) ? S_OK : S_FALSE;
    }
    HRESULT STDMETHODCALLTYPE Skip(ULONG cMediaTypes) override {
        m_pos = std::min(kNumFormats, m_pos + static_cast<int>(cMediaTypes));
        return (m_pos < kNumFormats) ? S_OK : S_FALSE;
    }
    HRESULT STDMETHODCALLTYPE Reset() override {
        m_pos = 0;
        return S_OK;
    }
    HRESULT STDMETHODCALLTYPE Clone(IEnumMediaTypes** ppEnum) override {
        if (!ppEnum) return E_POINTER;
        *ppEnum = new CEnumMediaTypes(m_pos);
        return S_OK;
    }
private:
    std::atomic<LONG> m_ref;
    int m_pos;
};

class CPulseDeckPin : public IPin, public IAMStreamConfig, public IKsPropertySet, public IQualityControl {
public:
    explicit CPulseDeckPin(CPulseDeckFilter* parent);
    virtual ~CPulseDeckPin();

    // Shared refcount with parent filter
    HRESULT STDMETHODCALLTYPE QueryInterface(REFIID riid, void** ppv) override;
    ULONG STDMETHODCALLTYPE AddRef() override;
    ULONG STDMETHODCALLTYPE Release() override;

    // IPin
    HRESULT STDMETHODCALLTYPE Connect(IPin* pReceivePin, const AM_MEDIA_TYPE* pmt) override;
    HRESULT STDMETHODCALLTYPE ReceiveConnection(IPin* pConnector, const AM_MEDIA_TYPE* pmt) override {
        (void)pConnector;
        (void)pmt;
        return VFW_E_ALREADY_CONNECTED;
    }
    HRESULT STDMETHODCALLTYPE Disconnect() override;
    HRESULT STDMETHODCALLTYPE ConnectedTo(IPin** pPin) override;
    HRESULT STDMETHODCALLTYPE ConnectionMediaType(AM_MEDIA_TYPE* pmt) override;
    HRESULT STDMETHODCALLTYPE QueryPinInfo(PIN_INFO* pInfo) override;
    HRESULT STDMETHODCALLTYPE QueryDirection(PIN_DIRECTION* pPinDir) override {
        if (!pPinDir) return E_POINTER;
        *pPinDir = PINDIR_OUTPUT;
        return S_OK;
    }
    HRESULT STDMETHODCALLTYPE QueryId(LPWSTR* Id) override {
        if (!Id) return E_POINTER;
        const wchar_t* s = L"Capture";
        size_t bytes = (wcslen(s) + 1) * sizeof(wchar_t);
        *Id = reinterpret_cast<LPWSTR>(CoTaskMemAlloc(bytes));
        if (!*Id) return E_OUTOFMEMORY;
        memcpy(*Id, s, bytes);
        return S_OK;
    }
    HRESULT STDMETHODCALLTYPE QueryAccept(const AM_MEDIA_TYPE* pmt) override {
        int w, h, fps;
        PixFmt fmt;
        return ExtractFormatParams(pmt, w, h, fps, fmt) ? S_OK : S_FALSE;
    }
    HRESULT STDMETHODCALLTYPE EnumMediaTypes(IEnumMediaTypes** ppEnum) override {
        if (!ppEnum) return E_POINTER;
        *ppEnum = new CEnumMediaTypes(0);
        return S_OK;
    }
    HRESULT STDMETHODCALLTYPE QueryInternalConnections(IPin** apPin, ULONG* nPin) override {
        (void)apPin;
        (void)nPin;
        return E_NOTIMPL;
    }
    HRESULT STDMETHODCALLTYPE EndOfStream() override { return S_OK; }
    HRESULT STDMETHODCALLTYPE BeginFlush() override { return S_OK; }
    HRESULT STDMETHODCALLTYPE EndFlush() override { return S_OK; }
    HRESULT STDMETHODCALLTYPE NewSegment(REFERENCE_TIME tStart, REFERENCE_TIME tStop, double dRate) override {
        (void)tStart; (void)tStop; (void)dRate;
        return S_OK;
    }

    // IAMStreamConfig
    HRESULT STDMETHODCALLTYPE SetFormat(AM_MEDIA_TYPE* pmt) override;
    HRESULT STDMETHODCALLTYPE GetFormat(AM_MEDIA_TYPE** ppmt) override;
    HRESULT STDMETHODCALLTYPE GetNumberOfCapabilities(int* piCount, int* piSize) override {
        if (!piCount || !piSize) return E_POINTER;
        *piCount = kNumFormats;
        *piSize = sizeof(VIDEO_STREAM_CONFIG_CAPS);
        return S_OK;
    }
    HRESULT STDMETHODCALLTYPE GetStreamCaps(int iIndex, AM_MEDIA_TYPE** ppmt, BYTE* pSCC) override;

    // IKsPropertySet
    HRESULT STDMETHODCALLTYPE Set(REFGUID guidPropSet, DWORD dwPropID, LPVOID pInstanceData, DWORD cbInstanceData, LPVOID pPropData, DWORD cbPropData) override {
        (void)guidPropSet; (void)dwPropID; (void)pInstanceData; (void)cbInstanceData; (void)pPropData; (void)cbPropData;
        return E_NOTIMPL;
    }
    HRESULT STDMETHODCALLTYPE Get(REFGUID guidPropSet, DWORD dwPropID, LPVOID pInstanceData, DWORD cbInstanceData, LPVOID pPropData, DWORD cbPropData, DWORD* pcbReturned) override {
        (void)pInstanceData; (void)cbInstanceData;
        if (guidPropSet != kPropSetPin) return E_PROP_SET_UNSUPPORTED;
        if (dwPropID != AMPROPERTY_PIN_CATEGORY) return E_PROP_ID_UNSUPPORTED;
        if (pcbReturned) *pcbReturned = sizeof(GUID);
        if (!pPropData) return S_OK;
        if (cbPropData < sizeof(GUID)) return HRESULT_FROM_WIN32(ERROR_INSUFFICIENT_BUFFER);
        memcpy(pPropData, &kPinCategoryCapture, sizeof(GUID));
        return S_OK;
    }
    HRESULT STDMETHODCALLTYPE QuerySupported(REFGUID guidPropSet, DWORD dwPropID, DWORD* pTypeSupport) override {
        if (guidPropSet != kPropSetPin) return E_PROP_SET_UNSUPPORTED;
        if (dwPropID != AMPROPERTY_PIN_CATEGORY) return E_PROP_ID_UNSUPPORTED;
        if (pTypeSupport) *pTypeSupport = KSPROPERTY_SUPPORT_GET;
        return S_OK;
    }

    // IQualityControl
    HRESULT STDMETHODCALLTYPE Notify(IBaseFilter* pSelf, Quality q) override {
        (void)pSelf; (void)q;
        return S_OK;
    }
    HRESULT STDMETHODCALLTYPE SetSink(IQualityControl* piqc) override {
        (void)piqc;
        return S_OK;
    }

    void StartStreaming();
    void StopStreaming();

private:
    static DWORD WINAPI ThreadProc(LPVOID param);
    void RunStreamLoop();

    CPulseDeckFilter* m_parent;
    CRITICAL_SECTION m_cs;
    IPin* m_connected = nullptr;
    IMemInputPin* m_inputPin = nullptr;
    IMemAllocator* m_allocator = nullptr;
    AM_MEDIA_TYPE m_mt{};
    int m_width = 1280;
    int m_height = 720;
    int m_fps = 30;
    PixFmt m_fmt = PixFmt::YUY2;

    HANDLE m_thread = nullptr;
    std::atomic<bool> m_stopFlag{false};
};

class CPulseDeckFilter : public IBaseFilter, public IAMFilterMiscFlags {
public:
    CPulseDeckFilter() : m_ref(1), m_pin(this) {
        InitializeCriticalSection(&m_cs);
        g_dllRefCount.fetch_add(1);
    }
    virtual ~CPulseDeckFilter() {
        m_pin.StopStreaming();
        m_pin.Disconnect();
        if (m_clock) m_clock->Release();
        DeleteCriticalSection(&m_cs);
        g_dllRefCount.fetch_sub(1);
    }

    HRESULT STDMETHODCALLTYPE QueryInterface(REFIID riid, void** ppv) override {
        if (!ppv) return E_POINTER;
        if (riid == IID_IUnknown || riid == IID_IPersist || riid == IID_IMediaFilter || riid == IID_IBaseFilter) {
            *ppv = static_cast<IBaseFilter*>(this);
            AddRef();
            return S_OK;
        }
        if (riid == IID_IAMFilterMiscFlags) {
            *ppv = static_cast<IAMFilterMiscFlags*>(this);
            AddRef();
            return S_OK;
        }
        *ppv = nullptr;
        return E_NOINTERFACE;
    }
    ULONG STDMETHODCALLTYPE AddRef() override { return static_cast<ULONG>(m_ref.fetch_add(1) + 1); }
    ULONG STDMETHODCALLTYPE Release() override {
        LONG r = m_ref.fetch_sub(1) - 1;
        if (r == 0) delete this;
        return static_cast<ULONG>(r);
    }

    // IPersist
    HRESULT STDMETHODCALLTYPE GetClassID(CLSID* pClassID) override {
        if (!pClassID) return E_POINTER;
        *pClassID = CLSID_PulseDeckCamera;
        return S_OK;
    }

    // IMediaFilter
    HRESULT STDMETHODCALLTYPE Stop() override {
        m_pin.StopStreaming();
        EnterCriticalSection(&m_cs);
        m_state = State_Stopped;
        LeaveCriticalSection(&m_cs);
        return S_OK;
    }
    HRESULT STDMETHODCALLTYPE Pause() override {
        EnterCriticalSection(&m_cs);
        FILTER_STATE prev = m_state;
        m_state = State_Paused;
        LeaveCriticalSection(&m_cs);
        if (prev == State_Stopped) {
            m_pin.StartStreaming();
        }
        return S_OK;
    }
    HRESULT STDMETHODCALLTYPE Run(REFERENCE_TIME tStart) override {
        (void)tStart;
        EnterCriticalSection(&m_cs);
        FILTER_STATE prev = m_state;
        m_state = State_Running;
        LeaveCriticalSection(&m_cs);
        if (prev == State_Stopped) {
            m_pin.StartStreaming();
        }
        return S_OK;
    }
    HRESULT STDMETHODCALLTYPE GetState(DWORD dwMilliSecsTimeout, FILTER_STATE* State) override {
        (void)dwMilliSecsTimeout;
        if (!State) return E_POINTER;
        EnterCriticalSection(&m_cs);
        *State = m_state;
        LeaveCriticalSection(&m_cs);
        return S_OK;
    }
    HRESULT STDMETHODCALLTYPE SetSyncSource(IReferenceClock* pClock) override {
        EnterCriticalSection(&m_cs);
        if (m_clock) m_clock->Release();
        m_clock = pClock;
        if (m_clock) m_clock->AddRef();
        LeaveCriticalSection(&m_cs);
        return S_OK;
    }
    HRESULT STDMETHODCALLTYPE GetSyncSource(IReferenceClock** pClock) override {
        if (!pClock) return E_POINTER;
        EnterCriticalSection(&m_cs);
        *pClock = m_clock;
        if (*pClock) (*pClock)->AddRef();
        LeaveCriticalSection(&m_cs);
        return S_OK;
    }

    // IBaseFilter
    HRESULT STDMETHODCALLTYPE EnumPins(IEnumPins** ppEnum) override {
        if (!ppEnum) return E_POINTER;
        *ppEnum = new CEnumPins(&m_pin, 0);
        return S_OK;
    }
    HRESULT STDMETHODCALLTYPE FindPin(LPCWSTR Id, IPin** ppPin) override {
        if (!ppPin || !Id) return E_POINTER;
        if (wcscmp(Id, L"Capture") == 0) {
            *ppPin = &m_pin;
            m_pin.AddRef();
            return S_OK;
        }
        *ppPin = nullptr;
        return VFW_E_NOT_FOUND;
    }
    HRESULT STDMETHODCALLTYPE QueryFilterInfo(FILTER_INFO* pInfo) override {
        if (!pInfo) return E_POINTER;
        ZeroMemory(pInfo, sizeof(FILTER_INFO));
        wcsncpy(pInfo->achName, kFilterName, MAX_FILTER_NAME - 1);
        EnterCriticalSection(&m_cs);
        pInfo->pGraph = m_graph;
        if (pInfo->pGraph) pInfo->pGraph->AddRef();
        LeaveCriticalSection(&m_cs);
        return S_OK;
    }
    HRESULT STDMETHODCALLTYPE JoinFilterGraph(IFilterGraph* pGraph, LPCWSTR pName) override {
        (void)pName;
        EnterCriticalSection(&m_cs);
        m_graph = pGraph; // Weak ref per DirectShow rules
        LeaveCriticalSection(&m_cs);
        return S_OK;
    }
    HRESULT STDMETHODCALLTYPE QueryVendorInfo(LPWSTR* pVendorInfo) override {
        if (!pVendorInfo) return E_POINTER;
        const wchar_t* v = L"PulseDeck";
        size_t bytes = (wcslen(v) + 1) * sizeof(wchar_t);
        *pVendorInfo = reinterpret_cast<LPWSTR>(CoTaskMemAlloc(bytes));
        if (!*pVendorInfo) return E_OUTOFMEMORY;
        memcpy(*pVendorInfo, v, bytes);
        return S_OK;
    }

    // IAMFilterMiscFlags
    ULONG STDMETHODCALLTYPE GetMiscFlags() override {
        return AM_FILTER_MISC_FLAGS_IS_SOURCE;
    }

private:
    std::atomic<LONG> m_ref;
    CRITICAL_SECTION m_cs;
    FILTER_STATE m_state = State_Stopped;
    IFilterGraph* m_graph = nullptr;
    IReferenceClock* m_clock = nullptr;
    CPulseDeckPin m_pin;
};

CPulseDeckPin::CPulseDeckPin(CPulseDeckFilter* parent) : m_parent(parent) {
    InitializeCriticalSection(&m_cs);
    InitVideoMediaType(&m_mt, m_width, m_height, m_fps, m_fmt);
}

CPulseDeckPin::~CPulseDeckPin() {
    StopStreaming();
    Disconnect();
    FreeMediaTypeContents(&m_mt);
    DeleteCriticalSection(&m_cs);
}

HRESULT STDMETHODCALLTYPE CPulseDeckPin::QueryInterface(REFIID riid, void** ppv) {
    if (!ppv) return E_POINTER;
    if (riid == IID_IUnknown || riid == IID_IPin) *ppv = static_cast<IPin*>(this);
    else if (riid == IID_IAMStreamConfig) *ppv = static_cast<IAMStreamConfig*>(this);
    else if (riid == IID_IKsPropertySet) *ppv = static_cast<IKsPropertySet*>(this);
    else if (riid == IID_IQualityControl) *ppv = static_cast<IQualityControl*>(this);
    else {
        *ppv = nullptr;
        return E_NOINTERFACE;
    }
    AddRef();
    return S_OK;
}

ULONG STDMETHODCALLTYPE CPulseDeckPin::AddRef() { return m_parent->AddRef(); }
ULONG STDMETHODCALLTYPE CPulseDeckPin::Release() { return m_parent->Release(); }

HRESULT STDMETHODCALLTYPE CPulseDeckPin::Connect(IPin* pReceivePin, const AM_MEDIA_TYPE* pmt) {
    if (!pReceivePin) return E_POINTER;
    EnterCriticalSection(&m_cs);
    if (m_connected) {
        LeaveCriticalSection(&m_cs);
        return VFW_E_ALREADY_CONNECTED;
    }

    AM_MEDIA_TYPE tryMt{};
    if (pmt) {
        int w, h, fps;
        PixFmt fmt;
        if (!ExtractFormatParams(pmt, w, h, fps, fmt)) {
            LeaveCriticalSection(&m_cs);
            return VFW_E_TYPE_NOT_ACCEPTED;
        }
        InitVideoMediaType(&tryMt, w, h, fps, fmt);
    } else {
        CopyMediaType(&tryMt, &m_mt);
    }
    LeaveCriticalSection(&m_cs);

    HRESULT hr = pReceivePin->ReceiveConnection(this, &tryMt);
    if (FAILED(hr) && !pmt) {
        // Fallback through supported formats if default wasn't accepted
        for (int i = 0; i < kNumFormats && FAILED(hr); ++i) {
            FreeMediaTypeContents(&tryMt);
            const auto& fd = kSupportedFormats[i];
            InitVideoMediaType(&tryMt, fd.width, fd.height, fd.fps, fd.fmt);
            hr = pReceivePin->ReceiveConnection(this, &tryMt);
        }
    }
    if (FAILED(hr)) {
        FreeMediaTypeContents(&tryMt);
        return hr;
    }

    IMemInputPin* inputPin = nullptr;
    hr = pReceivePin->QueryInterface(IID_IMemInputPin, reinterpret_cast<void**>(&inputPin));
    if (FAILED(hr) || !inputPin) {
        pReceivePin->Disconnect();
        FreeMediaTypeContents(&tryMt);
        return E_FAIL;
    }

    IMemAllocator* alloc = nullptr;
    hr = inputPin->GetAllocator(&alloc);
    if (FAILED(hr) || !alloc) {
        hr = CoCreateInstance(CLSID_MemoryAllocator, nullptr, CLSCTX_INPROC_SERVER, IID_IMemAllocator, reinterpret_cast<void**>(&alloc));
        if (FAILED(hr) || !alloc) {
            inputPin->Release();
            pReceivePin->Disconnect();
            FreeMediaTypeContents(&tryMt);
            return E_FAIL;
        }
    }

    ALLOCATOR_PROPERTIES req{}, actual{};
    req.cBuffers = 3;
    req.cbBuffer = static_cast<long>(std::max<ULONG>(tryMt.lSampleSize, 1920UL * 1080UL * 3UL));
    req.cbAlign = 1;
    req.cbPrefix = 0;
    hr = alloc->SetProperties(&req, &actual);
    if (SUCCEEDED(hr)) {
        hr = inputPin->NotifyAllocator(alloc, FALSE);
    }
    if (FAILED(hr)) {
        alloc->Release();
        inputPin->Release();
        pReceivePin->Disconnect();
        FreeMediaTypeContents(&tryMt);
        return hr;
    }

    EnterCriticalSection(&m_cs);
    FreeMediaTypeContents(&m_mt);
    CopyMediaType(&m_mt, &tryMt);
    ExtractFormatParams(&m_mt, m_width, m_height, m_fps, m_fmt);
    m_connected = pReceivePin;
    m_connected->AddRef();
    m_inputPin = inputPin;
    m_allocator = alloc;
    LeaveCriticalSection(&m_cs);

    FreeMediaTypeContents(&tryMt);
    return S_OK;
}

HRESULT STDMETHODCALLTYPE CPulseDeckPin::Disconnect() {
    StopStreaming();
    EnterCriticalSection(&m_cs);
    if (m_allocator) {
        m_allocator->Decommit();
        m_allocator->Release();
        m_allocator = nullptr;
    }
    if (m_inputPin) {
        m_inputPin->Release();
        m_inputPin = nullptr;
    }
    if (m_connected) {
        m_connected->Release();
        m_connected = nullptr;
    }
    LeaveCriticalSection(&m_cs);
    return S_OK;
}

HRESULT STDMETHODCALLTYPE CPulseDeckPin::ConnectedTo(IPin** pPin) {
    if (!pPin) return E_POINTER;
    EnterCriticalSection(&m_cs);
    *pPin = m_connected;
    if (*pPin) (*pPin)->AddRef();
    LeaveCriticalSection(&m_cs);
    return *pPin ? S_OK : VFW_E_NOT_CONNECTED;
}

HRESULT STDMETHODCALLTYPE CPulseDeckPin::ConnectionMediaType(AM_MEDIA_TYPE* pmt) {
    if (!pmt) return E_POINTER;
    EnterCriticalSection(&m_cs);
    if (!m_connected) {
        LeaveCriticalSection(&m_cs);
        return VFW_E_NOT_CONNECTED;
    }
    CopyMediaType(pmt, &m_mt);
    LeaveCriticalSection(&m_cs);
    return S_OK;
}

HRESULT STDMETHODCALLTYPE CPulseDeckPin::QueryPinInfo(PIN_INFO* pInfo) {
    if (!pInfo) return E_POINTER;
    pInfo->pFilter = m_parent;
    if (pInfo->pFilter) pInfo->pFilter->AddRef();
    pInfo->dir = PINDIR_OUTPUT;
    wcscpy(pInfo->achName, L"Capture");
    return S_OK;
}

HRESULT STDMETHODCALLTYPE CPulseDeckPin::SetFormat(AM_MEDIA_TYPE* pmt) {
    if (!pmt) return E_POINTER;
    int w, h, fps;
    PixFmt fmt;
    if (!ExtractFormatParams(pmt, w, h, fps, fmt)) return VFW_E_INVALIDMEDIATYPE;
    EnterCriticalSection(&m_cs);
    if (m_connected) {
        LeaveCriticalSection(&m_cs);
        return VFW_E_ALREADY_CONNECTED;
    }
    FreeMediaTypeContents(&m_mt);
    InitVideoMediaType(&m_mt, w, h, fps, fmt);
    m_width = w;
    m_height = h;
    m_fps = fps;
    m_fmt = fmt;
    LeaveCriticalSection(&m_cs);
    return S_OK;
}

HRESULT STDMETHODCALLTYPE CPulseDeckPin::GetFormat(AM_MEDIA_TYPE** ppmt) {
    if (!ppmt) return E_POINTER;
    auto* mt = reinterpret_cast<AM_MEDIA_TYPE*>(CoTaskMemAlloc(sizeof(AM_MEDIA_TYPE)));
    if (!mt) return E_OUTOFMEMORY;
    EnterCriticalSection(&m_cs);
    bool ok = CopyMediaType(mt, &m_mt);
    LeaveCriticalSection(&m_cs);
    if (!ok) {
        CoTaskMemFree(mt);
        return E_OUTOFMEMORY;
    }
    *ppmt = mt;
    return S_OK;
}

HRESULT STDMETHODCALLTYPE CPulseDeckPin::GetStreamCaps(int iIndex, AM_MEDIA_TYPE** ppmt, BYTE* pSCC) {
    if (iIndex < 0 || iIndex >= kNumFormats) return S_FALSE;
    if (!ppmt || !pSCC) return E_POINTER;
    const auto& fd = kSupportedFormats[iIndex];
    auto* mt = reinterpret_cast<AM_MEDIA_TYPE*>(CoTaskMemAlloc(sizeof(AM_MEDIA_TYPE)));
    if (!mt) return E_OUTOFMEMORY;
    if (!InitVideoMediaType(mt, fd.width, fd.height, fd.fps, fd.fmt)) {
        CoTaskMemFree(mt);
        return E_OUTOFMEMORY;
    }
    *ppmt = mt;

    auto* scc = reinterpret_cast<VIDEO_STREAM_CONFIG_CAPS*>(pSCC);
    ZeroMemory(scc, sizeof(VIDEO_STREAM_CONFIG_CAPS));
    scc->guid = kFormatVideoInfo;
    scc->VideoStandard = AnalogVideo_None;
    scc->InputSize = {fd.width, fd.height};
    scc->MinCroppingSize = {fd.width, fd.height};
    scc->MaxCroppingSize = {fd.width, fd.height};
    scc->CropGranularityX = 1;
    scc->CropGranularityY = 1;
    scc->CropAlignX = 1;
    scc->CropAlignY = 1;
    scc->MinOutputSize = {320, 240};
    scc->MaxOutputSize = {1920, 1080};
    scc->OutputGranularityX = 2;
    scc->OutputGranularityY = 2;
    scc->MinFrameInterval = 10000000LL / 60;
    scc->MaxFrameInterval = 10000000LL / 10;
    scc->MinBitsPerSecond = 1000000;
    scc->MaxBitsPerSecond = 80000000;
    return S_OK;
}

void CPulseDeckPin::StartStreaming() {
    EnterCriticalSection(&m_cs);
    if (m_thread != nullptr || !m_allocator || !m_inputPin) {
        LeaveCriticalSection(&m_cs);
        return;
    }
    m_allocator->Commit();
    m_stopFlag.store(false);
    m_thread = CreateThread(nullptr, 0, &CPulseDeckPin::ThreadProc, this, 0, nullptr);
    LeaveCriticalSection(&m_cs);
}

void CPulseDeckPin::StopStreaming() {
    HANDLE thr = nullptr;
    IMemAllocator* alloc = nullptr;
    EnterCriticalSection(&m_cs);
    m_stopFlag.store(true);
    thr = m_thread;
    m_thread = nullptr;
    alloc = m_allocator;
    if (alloc) alloc->AddRef();
    LeaveCriticalSection(&m_cs);

    if (alloc) {
        alloc->Decommit();
        alloc->Release();
    }
    if (thr) {
        WaitForSingleObject(thr, 3000);
        CloseHandle(thr);
    }
}

DWORD WINAPI CPulseDeckPin::ThreadProc(LPVOID param) {
    auto* self = reinterpret_cast<CPulseDeckPin*>(param);
    self->RunStreamLoop();
    return 0;
}

void CPulseDeckPin::RunStreamLoop() {
    HANDLE hMap = nullptr;
    const uint8_t* mapPtr = nullptr;
    size_t mappedSize = 0;

    uint32_t lastWriteIdx = 0;
    ULONGLONG lastFreshTick = 0;
    ULONGLONG frameTick = 0;
    std::vector<uint8_t> tmpNv12;

    LARGE_INTEGER freq{}, tStart{};
    QueryPerformanceFrequency(&freq);
    QueryPerformanceCounter(&tStart);
    REFERENCE_TIME rtPts = 0;

    while (!m_stopFlag.load()) {
        int dstW, dstH, fps;
        PixFmt dstFmt;
        IMemAllocator* alloc = nullptr;
        IMemInputPin* input = nullptr;

        EnterCriticalSection(&m_cs);
        dstW = m_width;
        dstH = m_height;
        fps = m_fps;
        dstFmt = m_fmt;
        alloc = m_allocator;
        input = m_inputPin;
        if (alloc) alloc->AddRef();
        if (input) input->AddRef();
        LeaveCriticalSection(&m_cs);

        if (!alloc || !input) {
            if (alloc) alloc->Release();
            if (input) input->Release();
            break;
        }

        const REFERENCE_TIME frameDur = 10000000LL / std::max(5, fps);
        const DWORD sleepMs = static_cast<DWORD>(std::max(10, 1000 / std::max(5, fps)));

        // Reconnect shared memory if needed
        if (!hMap) {
            hMap = OpenFileMappingW(FILE_MAP_READ, FALSE, kShmName);
            if (hMap) {
                mapPtr = reinterpret_cast<const uint8_t*>(MapViewOfFile(hMap, FILE_MAP_READ, 0, 0, 0));
                if (mapPtr) {
                    MEMORY_BASIC_INFORMATION mbi{};
                    VirtualQuery(mapPtr, &mbi, sizeof(mbi));
                    mappedSize = mbi.RegionSize;
                    lastWriteIdx = 0;
                } else {
                    CloseHandle(hMap);
                    hMap = nullptr;
                }
            }
        }

        bool haveLiveFrame = false;
        int srcW = 0, srcH = 0;
        if (mapPtr && mappedSize >= sizeof(SharedQueueHeader)) {
            SharedQueueHeader hdr{};
            memcpy(&hdr, mapPtr, sizeof(SharedQueueHeader));
            if (hdr.state == 3) {
                // Producer closing cleanly
                UnmapViewOfFile(mapPtr);
                CloseHandle(hMap);
                mapPtr = nullptr;
                hMap = nullptr;
                mappedSize = 0;
            } else if (hdr.state == 2 && hdr.cx >= 16 && hdr.cy >= 16 && hdr.cx <= 3840 && hdr.cy <= 2160) {
                uint32_t idx = hdr.read_idx;
                uint32_t slot = idx % 3;
                uint32_t off = hdr.offsets[slot];
                size_t nv12Bytes = static_cast<size_t>(hdr.cx) * hdr.cy * 3 / 2;
                if (off >= sizeof(SharedQueueHeader) && off + 32 + nv12Bytes <= mappedSize) {
                    if (hdr.write_idx != lastWriteIdx) {
                        lastWriteIdx = hdr.write_idx;
                        lastFreshTick = GetTickCount64();
                    }
                    if (GetTickCount64() - lastFreshTick < 5000ULL || hdr.write_idx > 0) {
                        // Copy safely out of shared buffer if recent (<5s since stream active)
                        if (GetTickCount64() - lastFreshTick < 5000ULL) {
                            tmpNv12.resize(nv12Bytes);
                            memcpy(tmpNv12.data(), mapPtr + off + 32, nv12Bytes);
                            srcW = static_cast<int>(hdr.cx);
                            srcH = static_cast<int>(hdr.cy);
                            haveLiveFrame = true;
                        }
                    }
                }
            }
        }

        IMediaSample* sample = nullptr;
        HRESULT hr = alloc->GetBuffer(&sample, nullptr, nullptr, 0);
        if (SUCCEEDED(hr) && sample) {
            BYTE* buf = nullptr;
            LONG bufSize = sample->GetSize();
            LONG needBytes = (dstFmt == PixFmt::NV12) ? (dstW * dstH * 3 / 2)
                           : (dstFmt == PixFmt::YUY2) ? (dstW * dstH * 2)
                           : (dstW * dstH * 3);
            if (SUCCEEDED(sample->GetPointer(&buf)) && buf && bufSize >= needBytes) {
                if (haveLiveFrame && !tmpNv12.empty()) {
                    ConvertNV12ScaledToOutput(tmpNv12.data(), srcW, srcH, buf, dstW, dstH, dstFmt);
                } else {
                    DrawStandbyFrame(buf, dstW, dstH, dstFmt, frameTick);
                }
                sample->SetActualDataLength(needBytes);
                REFERENCE_TIME tEnd = rtPts + frameDur;
                sample->SetTime(&rtPts, &tEnd);
                sample->SetSyncPoint(TRUE);
                input->Receive(sample);
                rtPts = tEnd;
            }
            sample->Release();
        }

        input->Release();
        alloc->Release();
        ++frameTick;

        // Pace loop cleanly
        LARGE_INTEGER tNow{};
        QueryPerformanceCounter(&tNow);
        double elapsedSec = static_cast<double>(tNow.QuadPart - tStart.QuadPart) / static_cast<double>(freq.QuadPart);
        double targetSec = static_cast<double>(frameTick) * (static_cast<double>(frameDur) / 10000000.0);
        if (targetSec > elapsedSec + 0.002) {
            DWORD waitMs = static_cast<DWORD>((targetSec - elapsedSec) * 1000.0);
            Sleep(std::min<DWORD>(waitMs, sleepMs + 20));
        } else {
            Sleep(1);
        }
    }

    if (mapPtr) UnmapViewOfFile(mapPtr);
    if (hMap) CloseHandle(hMap);
}

class CClassFactory : public IClassFactory {
public:
    CClassFactory() : m_ref(1) { g_dllRefCount.fetch_add(1); }
    virtual ~CClassFactory() { g_dllRefCount.fetch_sub(1); }

    HRESULT STDMETHODCALLTYPE QueryInterface(REFIID riid, void** ppv) override {
        if (!ppv) return E_POINTER;
        if (riid == IID_IUnknown || riid == IID_IClassFactory) {
            *ppv = static_cast<IClassFactory*>(this);
            AddRef();
            return S_OK;
        }
        *ppv = nullptr;
        return E_NOINTERFACE;
    }
    ULONG STDMETHODCALLTYPE AddRef() override { return static_cast<ULONG>(m_ref.fetch_add(1) + 1); }
    ULONG STDMETHODCALLTYPE Release() override {
        LONG r = m_ref.fetch_sub(1) - 1;
        if (r == 0) delete this;
        return static_cast<ULONG>(r);
    }
    HRESULT STDMETHODCALLTYPE CreateInstance(IUnknown* pUnkOuter, REFIID riid, void** ppv) override {
        if (!ppv) return E_POINTER;
        *ppv = nullptr;
        if (pUnkOuter) return CLASS_E_NOAGGREGATION;
        auto* filter = new CPulseDeckFilter();
        HRESULT hr = filter->QueryInterface(riid, ppv);
        filter->Release();
        return hr;
    }
    HRESULT STDMETHODCALLTYPE LockServer(BOOL fLock) override {
        if (fLock) g_dllRefCount.fetch_add(1);
        else g_dllRefCount.fetch_sub(1);
        return S_OK;
    }
private:
    std::atomic<LONG> m_ref;
};

HRESULT WriteRegStr(HKEY root, const wchar_t* subkey, const wchar_t* name, const wchar_t* val) {
    HKEY hKey = nullptr;
    LONG rc = RegCreateKeyExW(root, subkey, 0, nullptr, REG_OPTION_NON_VOLATILE, KEY_WRITE, nullptr, &hKey, nullptr);
    if (rc != ERROR_SUCCESS) return HRESULT_FROM_WIN32(rc);
    rc = RegSetValueExW(
        hKey, name, 0, REG_SZ,
        reinterpret_cast<const BYTE*>(val),
        static_cast<DWORD>((wcslen(val) + 1) * sizeof(wchar_t))
    );
    RegCloseKey(hKey);
    return HRESULT_FROM_WIN32(rc);
}

HRESULT RegisterUnderRoot(HKEY root) {
    wchar_t dllPath[MAX_PATH]{};
    GetModuleFileNameW(g_hModule, dllPath, MAX_PATH);

    const wchar_t* prefix = (root == HKEY_CURRENT_USER) ? L"Software\\Classes\\" : L"";
    wchar_t key1[256], key2[256], key3[256];
    wsprintfW(key1, L"%sCLSID\\%s", prefix, kClsidStr);
    wsprintfW(key2, L"%sCLSID\\%s\\InprocServer32", prefix, kClsidStr);
    wsprintfW(key3, L"%sCLSID\\%s\\Instance\\%s", prefix, kCategoryVideoInputStr, kClsidStr);

    HRESULT hr = WriteRegStr(root, key1, nullptr, kFilterName);
    if (FAILED(hr)) return hr;
    hr = WriteRegStr(root, key2, nullptr, dllPath);
    if (FAILED(hr)) return hr;
    hr = WriteRegStr(root, key2, L"ThreadingModel", L"Both");
    if (FAILED(hr)) return hr;
    hr = WriteRegStr(root, key3, L"FriendlyName", kFilterName);
    if (FAILED(hr)) return hr;
    hr = WriteRegStr(root, key3, L"CLSID", kClsidStr);
    return hr;
}

HRESULT UnregisterUnderRoot(HKEY root) {
    const wchar_t* prefix = (root == HKEY_CURRENT_USER) ? L"Software\\Classes\\" : L"";
    wchar_t key1[256], key3[256];
    wsprintfW(key1, L"%sCLSID\\%s", prefix, kClsidStr);
    wsprintfW(key3, L"%sCLSID\\%s\\Instance\\%s", prefix, kCategoryVideoInputStr, kClsidStr);
    RegDeleteTreeW(root, key3);
    RegDeleteTreeW(root, key1);
    return S_OK;
}

} // namespace

extern "C" BOOL WINAPI DllMain(HINSTANCE hinstDLL, DWORD fdwReason, LPVOID lpReserved) {
    (void)lpReserved;
    if (fdwReason == DLL_PROCESS_ATTACH) {
        g_hModule = hinstDLL;
        DisableThreadLibraryCalls(hinstDLL);
    }
    return TRUE;
}

extern "C" HRESULT __stdcall DllGetClassObject(REFCLSID rclsid, REFIID riid, LPVOID* ppv) {
    if (!ppv) return E_POINTER;
    *ppv = nullptr;
    if (rclsid != CLSID_PulseDeckCamera) return CLASS_E_CLASSNOTAVAILABLE;
    auto* cf = new CClassFactory();
    HRESULT hr = cf->QueryInterface(riid, ppv);
    cf->Release();
    return hr;
}

extern "C" HRESULT __stdcall DllCanUnloadNow() {
    return (g_dllRefCount.load() == 0) ? S_OK : S_FALSE;
}

extern "C" HRESULT __stdcall DllRegisterServer() {
    // Register in HKLM when elevated; fall back cleanly to HKCU per-user registration if non-admin
    HRESULT hr = RegisterUnderRoot(HKEY_CLASSES_ROOT);
    if (FAILED(hr)) {
        hr = RegisterUnderRoot(HKEY_CURRENT_USER);
    }
    return hr;
}

extern "C" HRESULT __stdcall DllUnregisterServer() {
    UnregisterUnderRoot(HKEY_CLASSES_ROOT);
    UnregisterUnderRoot(HKEY_CURRENT_USER);
    return S_OK;
}

extern "C" HRESULT __stdcall DllInstall(BOOL bInstall, PCWSTR pszCmdLine) {
    bool userOnly = pszCmdLine && (_wcsicmp(pszCmdLine, L"user") == 0);
    if (!bInstall) {
        return userOnly ? UnregisterUnderRoot(HKEY_CURRENT_USER) : DllUnregisterServer();
    }
    return userOnly ? RegisterUnderRoot(HKEY_CURRENT_USER) : DllRegisterServer();
}
