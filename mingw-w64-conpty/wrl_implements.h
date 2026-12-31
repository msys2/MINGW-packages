#pragma once

#include <wrl/client.h>
#include <unknwn.h>
#include <combaseapi.h>
#include <atomic>
#include <new>
#include <tuple>
#include <type_traits>
#include <utility>

namespace Microsoft::WRL
{
    enum RuntimeClassType
    {
        WinRt = 0x1,
        ClassicCom = 0x2,
        WinRtClassicComMix = WinRt | ClassicCom,
        InhibitWeakReference = 0x4,
        Delegate = ClassicCom,
        InhibitFtmBase = 0x8,
        InhibitRoOriginateError = 0x10
    };

    constexpr inline RuntimeClassType operator|(RuntimeClassType a, RuntimeClassType b) noexcept
    {
        return static_cast<RuntimeClassType>(static_cast<int>(a) | static_cast<int>(b));
    }

    template<RuntimeClassType flags>
    struct RuntimeClassFlags
    {
        static constexpr RuntimeClassType value = flags;
    };

    struct FtmBase
    {
    };

    namespace Details
    {
        struct RuntimeClassTag
        {
        };

        template<typename Derived, typename... Interfaces>
        struct MultiInterfaceBase : public Interfaces...
        {
            HRESULT QueryInterfaces(REFIID riid, void** ppv) noexcept
            {
                HRESULT hr = E_NOINTERFACE;
                (([&]() {
                    if (FAILED(hr))
                    {
                        if constexpr (!std::is_same_v<Interfaces, FtmBase>)
                        {
                            if (IsEqualIID(riid, __uuidof(Interfaces)))
                            {
                                *ppv = static_cast<Interfaces*>(static_cast<Derived*>(this));
                                static_cast<Derived*>(this)->AddRef();
                                hr = S_OK;
                            }
                        }
                    }
                }()), ...);
                return hr;
            }
        };
    }

    template<typename FlagsOrFirst, typename... Interfaces>
    class RuntimeClass : public Details::RuntimeClassTag,
                         public Details::MultiInterfaceBase<
                             RuntimeClass<FlagsOrFirst, Interfaces...>,
                             Interfaces...>
    {
    private:
        std::atomic<ULONG> refCount_{ 1 };

        using FirstInterface = std::tuple_element_t<0, std::tuple<Interfaces...>>;

    public:
        RuntimeClass() noexcept = default;
        virtual ~RuntimeClass() noexcept = default;

        HRESULT RuntimeClassInitialize() noexcept
        {
            return S_OK;
        }

        STDMETHODIMP QueryInterface(REFIID riid, void** ppvObject) override
        {
            if (!ppvObject)
            {
                return E_POINTER;
            }
            *ppvObject = nullptr;

            if (IsEqualIID(riid, IID_IUnknown))
            {
                *ppvObject = static_cast<FirstInterface*>(this);
                AddRef();
                return S_OK;
            }

            return this->QueryInterfaces(riid, ppvObject);
        }

        STDMETHODIMP_(ULONG) AddRef() override
        {
            return refCount_.fetch_add(1, std::memory_order_relaxed) + 1;
        }

        STDMETHODIMP_(ULONG) Release() override
        {
            const ULONG count = refCount_.fetch_sub(1, std::memory_order_acq_rel) - 1;
            if (count == 0)
            {
                delete this;
            }
            return count;
        }
    };

    template<typename T, typename... Args>
    ComPtr<T> Make(Args&&... args)
    {
        ComPtr<T> result;
        T* raw = new (std::nothrow) T(std::forward<Args>(args)...);
        if (raw)
        {
            if constexpr (requires { raw->RuntimeClassInitialize(); })
            {
                if (FAILED(raw->RuntimeClassInitialize()))
                {
                    raw->Release();
                    return nullptr;
                }
            }
            result.Attach(raw);
        }
        return result;
    }

    template<typename T, typename TInterface, typename... Args>
    HRESULT MakeAndInitialize(TInterface** result, Args&&... args)
    {
        if (!result)
        {
            return E_POINTER;
        }
        *result = nullptr;
        T* raw = new (std::nothrow) T();
        if (!raw)
        {
            return E_OUTOFMEMORY;
        }
        HRESULT hr = raw->RuntimeClassInitialize(std::forward<Args>(args)...);
        if (FAILED(hr))
        {
            raw->Release();
            return hr;
        }
        if constexpr (std::is_same_v<T, TInterface>)
        {
            *result = raw;
            return S_OK;
        }
        else
        {
            hr = raw->QueryInterface(__uuidof(TInterface), reinterpret_cast<void**>(result));
            raw->Release();
            return hr;
        }
    }

    template<typename T, typename TInterface, typename... Args>
    HRESULT MakeAndInitialize(ComPtr<TInterface>* result, Args&&... args)
    {
        if (!result)
        {
            return E_POINTER;
        }
        return MakeAndInitialize<T>(result->ReleaseAndGetAddressOf(), std::forward<Args>(args)...);
    }

    template<typename T, typename TInterface, typename... Args>
    HRESULT MakeAndInitialize(Details::ComPtrRef<ComPtr<TInterface>> result, Args&&... args)
    {
        return MakeAndInitialize<T>(result.ReleaseAndGetAddressOf(), std::forward<Args>(args)...);
    }
}

template<typename T>
    requires std::is_base_of_v<Microsoft::WRL::Details::RuntimeClassTag, T>
inline void** IID_PPV_ARGS_Helper(T** pp) noexcept
{
    return reinterpret_cast<void**>(pp);
}
