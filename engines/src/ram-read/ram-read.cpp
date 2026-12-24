// ram-read: how fast can the processor read this laptop's RAM?
// The same test as engines\patches\ram_read.py, with the same options and output, but without Python between two pieces.
//
// Build, in a shell opened with vcvars64.bat (takes a few seconds):
//   cl /nologo /std:c++17 /O2 /arch:AVX2 /EHsc /Fe:ram-read.exe ram-read.cpp
//
//   ram-read.exe [--threads 2,4,6,8] [--seconds 1] [--repeat 5] [--pause 0] [--gib 3]
//
// One line per measured stretch: number of threads, start and end on the clock that Python calls time.perf_counter(), GB/s.
// The threads share a block of 3 GiB. Each takes the next free piece of 1 MiB and adds it up with 32-byte loads.
// The block is far larger than the caches (24 MB), so practically every byte comes from RAM.
// 1 GB = 10^9 bytes, as in the theoretical 41.6 GB/s of one DDR5-5200 stick.

#define NOMINMAX
#include <windows.h>
#include <immintrin.h>

#include <atomic>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <functional>
#include <sstream>
#include <string>
#include <thread>
#include <vector>

static constexpr size_t PIECE = size_t(1) << 20;

struct Shared {
    char *                data   = nullptr;
    size_t                pieces = 0;
    std::atomic<size_t>   next{0};
    std::atomic<uint64_t> done{0};
    std::atomic<bool>     stop{false};
    std::atomic<uint64_t> sink{0};   // keeps the compiler from removing the reads
};

// Tells Windows not to slow this thread down to save power.
static void full_speed() {
    THREAD_POWER_THROTTLING_STATE state = {};
    state.Version     = THREAD_POWER_THROTTLING_CURRENT_VERSION;
    state.ControlMask = THREAD_POWER_THROTTLING_EXECUTION_SPEED;
    state.StateMask   = 0;
    SetThreadInformation(GetCurrentThread(), ThreadPowerThrottling, &state, sizeof(state));
}

static uint64_t read_piece(const char * p) {
    __m256i s0 = _mm256_setzero_si256();
    __m256i s1 = s0, s2 = s0, s3 = s0;
    for (size_t i = 0; i < PIECE; i += 128) {
        s0 = _mm256_add_epi64(s0, _mm256_load_si256(reinterpret_cast<const __m256i *>(p + i)));
        s1 = _mm256_add_epi64(s1, _mm256_load_si256(reinterpret_cast<const __m256i *>(p + i + 32)));
        s2 = _mm256_add_epi64(s2, _mm256_load_si256(reinterpret_cast<const __m256i *>(p + i + 64)));
        s3 = _mm256_add_epi64(s3, _mm256_load_si256(reinterpret_cast<const __m256i *>(p + i + 96)));
    }
    alignas(32) uint64_t v[4];
    _mm256_store_si256(reinterpret_cast<__m256i *>(v), _mm256_add_epi64(_mm256_add_epi64(s0, s1), _mm256_add_epi64(s2, s3)));
    return v[0] + v[1] + v[2] + v[3];
}

static void reader(Shared & s) {
    full_speed();
    uint64_t sum = 0;
    while (!s.stop.load(std::memory_order_relaxed)) {
        const size_t i = s.next.fetch_add(1, std::memory_order_relaxed) % s.pieces;
        sum += read_piece(s.data + i * PIECE);
        s.done.fetch_add(1, std::memory_order_relaxed);
    }
    s.sink.fetch_add(sum);
}

static double now() {
    LARGE_INTEGER ticks, per_second;
    QueryPerformanceCounter(&ticks);
    QueryPerformanceFrequency(&per_second);
    return double(ticks.QuadPart) / double(per_second.QuadPart);
}

// Reads without a pause and prints one line per stretch. The first 0.3 seconds are not counted.
static void measure(char * data, size_t pieces, int threads, double seconds, int repeat) {
    Shared s;
    s.data   = data;
    s.pieces = pieces;
    std::vector<std::thread> pool;
    for (int t = 0; t < threads; ++t) {
        pool.emplace_back(reader, std::ref(s));
    }
    Sleep(300);
    uint64_t before = s.done.load();
    double   begin  = now();
    for (int i = 0; i < repeat; ++i) {
        Sleep(DWORD(1000 * seconds));
        const uint64_t done = s.done.load();
        const double   end  = now();
        std::printf("%d,%.3f,%.3f,%.2f\n", threads, begin, end, double(done - before) * double(PIECE) / (end - begin) / 1e9);
        std::fflush(stdout);
        before = done;
        begin  = end;
    }
    s.stop.store(true);
    for (auto & th : pool) {
        th.join();
    }
}

int main(int argc, char ** argv) {
    std::string threads = "2,4,6,8";
    double      seconds = 1, pause = 0, gib = 3;
    int         repeat  = 5;
    for (int i = 1; i + 1 < argc; i += 2) {
        const std::string name  = argv[i];
        const char *      value = argv[i + 1];
        if (name == "--threads") {
            threads = value;
        } else if (name == "--seconds") {
            seconds = std::atof(value);
        } else if (name == "--repeat") {
            repeat = std::atoi(value);
        } else if (name == "--pause") {
            pause = std::atof(value);
        } else if (name == "--gib") {
            gib = std::atof(value);
        } else {
            std::fprintf(stderr, "unknown option %s\n", name.c_str());
            return 2;
        }
    }

    const size_t pieces = size_t(gib * 1024);
    char * data = static_cast<char *>(VirtualAlloc(nullptr, pieces * PIECE, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE));
    if (!data) {
        std::fprintf(stderr, "not enough free memory for %.1f GiB\n", gib);
        return 1;
    }
    // Real, different contents: Windows must not serve the block from one empty page.
    std::vector<std::thread> fill;
    for (size_t t = 0; t < 8; ++t) {
        fill.emplace_back([=] {
            uint64_t x = 88172645463325252ull + t * 1000003;
            for (size_t i = pieces * t / 8 * PIECE; i < pieces * (t + 1) / 8 * PIECE; i += 8) {
                x ^= x << 13;
                x ^= x >> 7;
                x ^= x << 17;
                *reinterpret_cast<uint64_t *>(data + i) = x;
            }
        });
    }
    for (auto & th : fill) {
        th.join();
    }

    std::printf("threads,start,end,gb_per_s\n");
    std::fflush(stdout);
    std::stringstream list(threads);
    std::string       n;
    for (bool first = true; std::getline(list, n, ','); first = false) {
        if (!first) {
            Sleep(DWORD(1000 * pause));
        }
        measure(data, pieces, std::atoi(n.c_str()), seconds, repeat);
    }
    return 0;
}
