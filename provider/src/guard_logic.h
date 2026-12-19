// Pure decision logic for the crash safeguard (no Windows calls, unit-testable).
//
// How the safeguard works:
//   * Every time Windows loads the provider it drops a marker "pending-<pid>"
//     containing a boot id, and deletes it again on a clean shutdown of the provider.
//   * Next time the provider loads, any marker whose process is no longer alive
//     (same boot) means that process died without cleaning up = a crash.
//   * Markers from an earlier boot are ignored (that was just a power-off).
//   * After kMaxCrashes crashes the provider switches itself off until the user
//     turns it back on from the Lumen app.
#pragma once

constexpr int kMaxCrashes = 2;
constexpr long long kBootToleranceMinutes = 3;

// markerBoot / curBoot: "boot id" = minutes since 1601 at the moment the PC booted.
inline bool MarkerIsCrash(long long markerBoot, long long curBoot, bool processAlive) {
    if (processAlive) return false;                       // still running: not a crash
    long long d = markerBoot > curBoot ? markerBoot - curBoot : curBoot - markerBoot;
    return d <= kBootToleranceMinutes;                    // same boot -> real crash
}

inline bool ShouldDisable(int crashes) { return crashes >= kMaxCrashes; }
