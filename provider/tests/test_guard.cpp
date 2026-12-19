// g++ -std=c++17 -I../src test_guard.cpp -o test_guard && ./test_guard
#include <cstdio>
#include "guard_logic.h"

static int fails = 0;
#define CHECK(x) do { if (!(x)) { std::printf("FAIL line %d: %s\n", __LINE__, #x); ++fails; } } while (0)

int main() {
    // process died in the same boot -> crash
    CHECK(MarkerIsCrash(1000, 1000, false));
    CHECK(MarkerIsCrash(1000, 1002, false));     // within tolerance (sleep drift)
    // process still alive -> never a crash
    CHECK(!MarkerIsCrash(1000, 1000, true));
    // marker from an earlier boot (user powered off) -> ignored
    CHECK(!MarkerIsCrash(1000, 5000, false));
    // disable after two crashes, not after one
    CHECK(!ShouldDisable(0));
    CHECK(!ShouldDisable(1));
    CHECK(ShouldDisable(2));
    CHECK(ShouldDisable(3));
    if (!fails) std::printf("guard logic: all tests passed\n");
    return fails;
}
