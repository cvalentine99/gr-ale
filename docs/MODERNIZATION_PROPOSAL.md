# gr-ale Modernization Proposal

**Target**: GNU Radio 3.10+ compatible ALE (MIL-STD-188-141A) decoder
**Scope**: Incremental modernization of existing gr-ale module
**Date**: 2026-02-17

---

## 1. Architectural Assessment (Current State)

### 1.1 Block Structure and Data Flow

The module consists of a single monolithic block: `gr::ale::decode_ff`.

```
[Float Audio @ 8 kHz] --> [decode_ff] --> stdout (printf)
                                      --> WAV file (optional)
```

`decode_ff` is registered as a `gr::block` (general) with one float input and zero
outputs. Internally it performs:

1. Sliding DFT (64-point, Goertzel-style update per sample)
2. Peak frequency bin detection (bins 1-27)
3. Symbol-to-bit mapping via `g_symbol_lookup` table (17 channel offsets)
4. 3-copy majority voting on interleaved bit stream
5. De-interleaving into two Golay(24,12) codewords
6. Golay FEC decode with precomputed 4096-entry error correction table
7. ALE word decode (3-character word + 3-bit preamble type)
8. Protocol state machine (sounding, call, acknowledgment, establishment)
9. Message formatting and `printf()` to stdout
10. Optional WAV file recording after call establishment

All ten stages execute inside `do_modem()`, called from `general_work()`.

### 1.2 Where the Implementation Diverges from Modern GNU Radio

| Area | Current | Modern Practice |
|------|---------|-----------------|
| Block type | `gr::block` with empty `forecast()` | Should be `gr::sync_block` (sink) |
| Smart pointer | `boost::shared_ptr` | `std::shared_ptr` (GR 3.9+) |
| Python bindings | SWIG | pybind11 (GR 3.8+) |
| GRC definition | XML | YAML (GR 3.8+) |
| Output mechanism | `printf()` to stdout | PMT message ports |
| Testing | CppUnit | Catch2 or Google Test |
| CMake minimum | 2.6 | 3.8+ |
| GNU Radio minimum | 3.7.2 | 3.10+ |
| C++ standard | Unspecified (pre-C++11) | C++17 |
| Build find modules | Custom `FindGnuradioRuntime.cmake` | `GnuradioConfig.cmake` (config mode) |

### 1.3 Legacy Patterns

- **C-style I/O everywhere**: `sprintf`, `strcpy`, `strcat`, `printf`, `fopen/fwrite/fclose` with no error checking
- **Preprocessor constants**: `#define NR 17`, `#define FFT_SIZE 64` instead of `constexpr`
- **Custom Complex type**: `typedef struct { double real; double imag; } Complex` instead of `std::complex<double>`
- **C-style arrays**: Fixed-size stack arrays for all buffers
- **Global mutable state**: Protocol fields (`to`, `from`, `tis`, `tws`, etc.) are member variables mutated by every channel's decode path, then copied per-sample in `do_modem()`
- **Magic numbers**: `0.00003051757` (1/32767), `16000` (timeout samples), `26` (max BER sentinel)
- **Commented-out code**: Dead integer-sample conversion path, `mag_history` array

### 1.4 Hidden Technical Debt

1. **`consume_each(noutput_items)` bug** (`decode_ff_impl.cc:956`): The block has zero outputs, so `noutput_items` may be zero. This means the block may consume zero input samples per call, causing scheduler starvation. The correct call is `consume_each(ninput_items[0])`.

2. **Stack-allocated 128KB buffer** (`decode_ff_impl.cc:692`): `unsigned short ssample[65535]` is allocated on the stack inside `do_modem()`. If `length > 65535`, this is a buffer overflow.

3. **Input buffer mutation** (`decode_ff_impl.cc:702`): `sample[i] /= 0.00003051757` modifies the `const float *in` buffer in-place (after cast to non-const). This corrupts data for any downstream block sharing the buffer.

4. **WAV byte count mismatch** (`decode_ff_impl.cc:703`): `fwrite(ssample, 1, length, wavfile)` writes `length` bytes, but `ssample` contains `length` 16-bit samples (should write `length * 2` bytes).

5. **Format string vulnerability** (`decode_ff_impl.cc:601`): `printf(msg)` where `msg` contains user-controlled content (call signs). Should be `printf("%s", msg)`.

6. **No NULL check on `fopen()`** (`decode_ff_impl.cc:648`): If the directory doesn't exist, `wavfile` is NULL and subsequent `fwrite()` calls crash.

7. **`strcat` into fixed buffer** (`decode_ff_impl.cc:864`): `strcat(current, data2)` appends to a 64-byte buffer without bounds checking. Repeated DATA words can overflow.

### 1.5 Areas Fragile Under Real HF Conditions

- **No AGC**: Signal level directly affects FFT magnitude comparison. Strong adjacent-channel signals overwhelm weak ALE signals.
- **No frequency offset tolerance**: The 125 Hz bin spacing means ~62.5 Hz maximum tolerable offset. Real HF oscillators drift more than this. Ionospheric Doppler adds further shift.
- **Single-bin peak detection**: No parabolic interpolation or sub-bin estimation. Symbols near bin boundaries produce errors.
- **No multipath handling**: The sliding DFT assumes a single-path channel. HF multipath spreads energy across time and frequency.
- **Hard-coded timing**: 64-sample symbol period assumes exactly 8000 Hz sample rate with zero clock drift.

---

## 2. GNU Radio 3.10+ Modernization Plan

### 2.1 Mandatory Changes

#### M1: Fix the `consume_each()` Bug

**File**: `lib/decode_ff_impl.cc:956`

```cpp
// BEFORE (broken):
consume_each(noutput_items);
return noutput_items;

// AFTER:
consume_each(ninput_items[0]);
return 0;
```

This is a correctness bug that can cause scheduler starvation. Must be fixed before any other work.

#### M2: Convert to `gr::sync_block` (Sink)

The block consumes all input and produces no output. It should be a `sync_block` with `work()` instead of `general_work()`:

```cpp
class decode_ff_impl : public decode_ff {
public:
    decode_ff_impl(int freq, const std::string& wdir, int wsec);
    int work(int noutput_items,
             gr_vector_const_void_star &input_items,
             gr_vector_void_star &output_items) override;
};
```

The `io_signature` should use `gr::io_signature::make(1, 1, sizeof(float))` for input and `gr::io_signature::make(0, 0, 0)` for output. The `forecast()` override is eliminated.

#### M3: Replace `boost::shared_ptr` with `std::shared_ptr`

**File**: `include/ale/decode_ff.h:39`

```cpp
// BEFORE:
typedef boost::shared_ptr<decode_ff> sptr;

// AFTER:
typedef std::shared_ptr<decode_ff> sptr;
```

GNU Radio 3.9+ uses `std::shared_ptr` throughout.

#### M4: Replace SWIG with pybind11

Delete `swig/` directory entirely. Create `python/bindings/` with pybind11 wrapper:

```cpp
// python/bindings/decode_ff_pybind.cc
#include <pybind11/pybind11.h>
#include <ale/decode_ff.h>
#include <gnuradio/block.h>

namespace py = pybind11;

void bind_decode_ff(py::module& m) {
    py::class_<gr::ale::decode_ff,
               gr::sync_block,
               std::shared_ptr<gr::ale::decode_ff>>(m, "decode_ff")
        .def(py::init(&gr::ale::decode_ff::make),
             py::arg("freq"),
             py::arg("wdir") = "",
             py::arg("wsec") = 0);
}

PYBIND11_MODULE(ale_python, m) {
    bind_decode_ff(m);
}
```

#### M5: Convert GRC Block Definition from XML to YAML

**Replace**: `grc/ale_decode_ff.xml`
**With**: `grc/ale_decode_ff.block.yml`

```yaml
id: ale_decode_ff
label: ALE Decoder
category: '[ALE]'

templates:
  imports: import ale
  make: ale.decode_ff(${freq}, ${wdir}, ${wsec})

parameters:
- id: freq
  label: Frequency (Hz)
  dtype: int
  default: 0
- id: wdir
  label: WAV Output Directory
  dtype: string
  default: ''
- id: wsec
  label: WAV Record Duration (s)
  dtype: int
  default: 0

inputs:
- label: in
  dtype: float

file_format: 1
```

#### M6: Update CMake Build System

The root `CMakeLists.txt` must be updated for modern GNU Radio:

```cmake
cmake_minimum_required(VERSION 3.8)
project(gr-ale CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

find_package(Gnuradio "3.10" REQUIRED COMPONENTS runtime blocks)
find_package(pybind11 REQUIRED)

# Remove: find_package(CppUnit)
# Remove: SWIG-related cmake modules
# Remove: Boost version enumeration (just require Boost if needed)
```

Remove all custom `FindGnuradio*.cmake` and `GrSwig.cmake` modules. GNU Radio 3.10+ provides proper CMake config files.

#### M7: Fix `char*` Parameter to `std::string`

**File**: `include/ale/decode_ff.h:49`

```cpp
// BEFORE:
static sptr make(int freq, char *wdir, int wsec);

// AFTER:
static sptr make(int freq, const std::string& wdir = "", int wsec = 0);
```

Raw `char*` in public API is unsafe and doesn't work cleanly with pybind11.

### 2.2 Recommended Changes

#### R1: Add PMT Message Output Port

Replace `printf()` output with a PMT message port. This is the single most important functional improvement:

```cpp
// In constructor:
message_port_register_out(pmt::intern("ale_out"));

// In decode_word() or log(), instead of printf:
pmt::pmt_t msg = pmt::make_dict();
msg = pmt::dict_add(msg, pmt::intern("type"), pmt::intern("SOUNDING_TIS"));
msg = pmt::dict_add(msg, pmt::intern("from"), pmt::intern(from_str));
msg = pmt::dict_add(msg, pmt::intern("frequency"), pmt::from_long(frequency));
msg = pmt::dict_add(msg, pmt::intern("ber"), pmt::from_long(ber_val));
msg = pmt::dict_add(msg, pmt::intern("timestamp"), pmt::from_double(timestamp));
message_port_pub(pmt::intern("ale_out"), msg);
```

This enables downstream blocks (logging, GUI, analysis) to consume ALE events without stdout parsing.

#### R2: Replace Custom Complex/FFT with std::complex and VOLK

```cpp
// Replace:
typedef struct { double real; double imag; } Complex;

// With:
#include <complex>
using complex_d = std::complex<double>;
```

Consider using `volk_32fc_magnitude_squared_32f` for magnitude computation if converting to float precision.

#### R3: Replace `#define` Constants with `constexpr`

```cpp
namespace gr::ale {
    constexpr int NR = 17;
    constexpr int FFT_SIZE = 64;
    constexpr int SYMBOLS_PER_WORD = 49;
    constexpr int BITS_PER_SYMBOL = 3;
    constexpr int VOTE_ARRAY_LENGTH = SYMBOLS_PER_WORD * BITS_PER_SYMBOL;
    constexpr int VOTE_BUFFER_LENGTH = 48;
    constexpr int BAD_VOTE_THRESHOLD = 25;
    constexpr int SYNC_ERROR_THRESHOLD = 1;
}
```

#### R4: Replace C I/O with C++ Equivalents

- `sprintf` / `strcat` / `strcpy` --> `std::string` + `fmt::format` or `std::format` (C++20)
- `FILE*` / `fopen` / `fwrite` --> `std::ofstream` with RAII
- `printf` --> message port output or `GR_LOG_INFO`

#### R5: Use GNU Radio Logging

```cpp
// Replace printf() for operational messages:
GR_LOG_INFO(d_logger, "ALE Sounding TIS from {} on {} Hz, BER={}", from, frequency, ber);
```

This integrates with GNU Radio's log4cpp infrastructure and supports runtime log level control.

---

## 3. DSP & Protocol Correctness Review

### 3.1 ALE Waveform Handling

The ALE 2G waveform uses 8-FSK modulation with tones at 750, 1000, 1250, 1500, 1750, 2000, 2250, 2500 Hz. Each tone occupies 8 ms (64 samples at 8 kHz). The implementation maps these to FFT bins via the `g_symbol_lookup` table with 17 different offset positions.

**Assessment**: The tone-to-bin mapping is correct for the nominal case. The 17-channel offset scheme is a brute-force approach to handle unknown tone start frequency - it tries all possible 125 Hz offset positions and picks the best-performing channel. This is functional but computationally wasteful.

**Issue**: The sliding DFT update (`decode_ff_impl.cc:727-734`) only processes bins 0 through `FFT_SIZE/2` (bins 0-31). For a 64-point DFT at 8 kHz, bin spacing is 125 Hz. The ALE tones (750-2500 Hz) map to bins 6-20. Processing bins 1-27 (line 737) is correct for detection but the DFT computation updates all 32 bins unnecessarily.

### 3.2 Symbol Timing Recovery

There is no explicit symbol timing recovery. The code relies on:

1. A 64-sample counter (`sample_count`) that free-runs modulo 64
2. Magnitude accumulation in `mag_sum[nr][sample_count]` to find peak energy positions
3. Processing symbols only when `sample_count == 0`

**Problem**: Symbol boundaries are assumed to be aligned to the 64-sample grid. If the transmitter's symbol timing is offset by even a few samples, energy leaks across symbol boundaries. There is no timing error detector, no loop filter, and no interpolator. Under real HF conditions with clock drift between transmitter and receiver, timing will slowly walk off.

**Severity**: Medium-High. Works for short transmissions but degrades on longer ALE exchanges.

### 3.3 Frequency Offset Tolerance

With 125 Hz bin spacing and no sub-bin estimation, the maximum tolerable frequency offset is approximately +/-62.5 Hz before a tone falls into the wrong bin. In practice, the tolerance is lower because energy spreads across adjacent bins and the peak detector is hard-decision.

**Real-world context**:
- Typical HF oscillator stability: +/- 10 Hz (good) to +/- 100 Hz (marginal)
- Ionospheric Doppler on HF: up to +/- 5 Hz at mid-latitudes, higher during geomagnetic storms
- Combined worst-case: easily exceeds 62.5 Hz

**Recommendation**: Add parabolic interpolation around the peak bin to estimate sub-bin frequency. This provides ~10x improvement in frequency resolution at negligible computational cost.

### 3.4 Noise and Interference Resilience

- **No AGC**: The magnitude comparison in peak detection (`decode_ff_impl.cc:737-744`) is absolute. A strong in-band interferer will dominate every symbol period.
- **No spectral whitening**: Narrowband interference on an adjacent tone will suppress detection of weaker tones.
- **No SNR estimation**: The decoder has no concept of whether the received signal is above noise floor.
- **BER metric is coarse**: The `bad_votes` count (0-48) is used as BER proxy but conflates noise, timing errors, and multipath.

### 3.5 Error Detection/Correction

The Golay(24,12) implementation uses precomputed tables (1024-entry encode table, 4096-entry syndrome/error table). This is correct and efficient. The code properly:

1. Encodes by table lookup and shift
2. Decodes by computing syndrome, then looking up error pattern
3. Returns error count for confidence assessment

**Issue**: The error threshold for sync acquisition (`SYNC_ERROR_THRESHOLD = 1`) requires near-perfect decode to achieve sync. Under low SNR, this means sync will rarely be acquired even when valid ALE signals are present. The majority voting (3-copy redundancy) partially compensates, but the hard threshold is still aggressive.

### 3.6 Known HF Edge Cases Not Handled

| Scenario | Effect |
|----------|--------|
| Selective fading nulling one ALE tone | Persistent symbol errors on affected tone; no erasure marking |
| Near-far problem (strong and weak ALE on same channel) | Stronger signal always wins peak detection; weaker signal lost |
| Multipath with >8ms delay spread | Inter-symbol interference corrupts adjacent symbols |
| Rapid fading (flutter) | Magnitude averaging breaks down; sync lost |
| Co-channel interference from non-ALE signals | Peak detector locks onto interferer |

### 3.7 Measurable Performance Improvements

1. **Parabolic interpolation on peak bin**: +10-15 dB effective frequency accuracy
2. **Goertzel algorithm for only the 8 target bins**: 8 multiplies/sample instead of 32 (4x speedup in DFT)
3. **Soft-decision Golay decode**: Replace hard majority vote with soft weights; ~1.5 dB coding gain
4. **Symbol timing loop**: Mueller-Muller or early-late gate timing recovery; prevents timing drift on transmissions >5 seconds
5. **Normalized magnitude comparison**: Divide peak by total spectral energy to reject broadband noise

---

## 4. New Feature Opportunities

### 4.1 Core Radio Features (Recommended)

#### F1: PMT-Based Structured Output

**Justification**: The current `printf()` output is unparseable by downstream blocks. Every integration (logging, GUI, database) requires a stdout parser. PMT message output is the standard GNU Radio mechanism for event-driven data.

**Output format per ALE event**:
```
{
  "type": "SOUNDING_TIS" | "SOUNDING_TWS" | "CALL" | "CALL_ACK" | "CALL_EST",
  "from": "ABC",
  "to": "DEF",          // when applicable
  "frequency_hz": 14346000,
  "ber": 3,
  "snr_estimate_db": 12.5,  // if SNR estimation added
  "timestamp_utc": 1739800000.123,
  "confidence": 0.92
}
```

#### F2: Multi-Channel Scanning (Refactored)

The existing `multi_ale.py` example creates N separate `decode_ff` blocks with N bandpass filters. This works but wastes resources because each block runs its own 17-channel internal scanner.

**Proposal**: Add a `decode_ff_multi` block that accepts wideband input and internally channelizes:

```
[IQ @ 2 MHz] --> [decode_ff_multi] --> PMT messages (all channels)
                   - Internal polyphase channelizer
                   - Shared FFT resources
                   - Single state machine per detected channel
```

This eliminates redundant DSP and reduces CPU load by ~10x for multi-channel monitoring.

#### F3: Link Quality Analysis (LQA) Metrics

MIL-STD-188-141A defines LQA reporting. The current code decodes LQA command words but doesn't process them. Adding LQA extraction provides:

- BER per link
- SNR estimation per frequency
- Multipath indicator
- Historical link quality trending

This is required for proper ALE scanning receiver operation.

#### F4: Confidence Scoring

Add a per-detection confidence score (0.0-1.0) based on:

- Golay error count (0-3 correctable errors)
- Bad vote count (0-48)
- Peak-to-average magnitude ratio
- Temporal consistency (repeated decodes of same call sign)

This enables downstream filtering of false positives without losing marginal detections.

### 4.2 Optional Advanced Features

#### F5: JSON Output Mode

Add a Python helper block or callback that converts PMT messages to JSON lines on stdout or a file. This provides human-readable structured output for operators who currently rely on the `printf()` format:

```
{"time":"12:34:56Z","type":"CALL","from":"ABC","to":"DEF","freq":14346000,"ber":2}
```

#### F6: SNR Estimation

Estimate per-symbol SNR from the ratio of peak bin energy to noise floor (average of non-peak bins). Publish as part of the PMT message. Useful for:

- Automated channel selection in ALE scanning
- Long-term propagation monitoring
- Quality-of-service reporting

#### F7: Integration Hooks for External Systems

Provide a Python callback mechanism for ALE events:

```python
def on_ale_event(event_dict):
    # Forward to SIEM, database, dashboard, etc.
    pass

decoder = ale.decode_ff(freq=14346000)
decoder.set_event_callback(on_ale_event)
```

#### F8: AMD (Automatic Message Display) Decode

ALE 2G supports AMD for short text messages embedded in the ALE signaling. The current code does not decode AMD. Adding AMD decode requires:

- Recognizing CMD preamble type 6 with AMD subtype
- Accumulating multi-word AMD messages
- Handling AMD acknowledgment

**Justification**: AMD is widely used in military and emergency ALE networks. Many ALE monitoring scenarios specifically need AMD content.

### 4.3 Features Explicitly NOT Recommended

- **ALE 3G (STANAG 4538)**: Entirely different waveform (PSK-based). Would be a separate module.
- **ALE transmit capability**: Out of scope; regulatory and safety concerns.
- **ML-based tone detection**: Adds complexity with marginal gain over proper Goertzel + interpolation for 8-FSK.
- **Automatic frequency database**: Feature creep; belongs in an application layer, not a signal processing block.

---

## 5. Bug Classes & Failure Modes

### 5.1 Critical

#### B1: `consume_each(noutput_items)` Scheduler Starvation
**File**: `decode_ff_impl.cc:956`
**Manifestation**: Block has zero outputs, so `noutput_items` may be zero. The block consumes zero input items, causing the scheduler to call `general_work()` repeatedly with growing input buffers until memory is exhausted or the scheduler detects a stall.
**In real deployment**: Flow graph hangs or crashes after several seconds of operation.
**Fix**: `consume_each(ninput_items[0])`.

#### B2: Input Buffer Mutation
**File**: `decode_ff_impl.cc:702`
**Code**: `sample[i] /= 0.00003051757`
**Manifestation**: Modifies the input buffer in-place through a const-cast. If GNU Radio shares the buffer with another block (e.g., in a flowgraph with a tee), the other block receives corrupted data. The `/=` operator divides by the scaling constant each call, so repeated calls on the same buffer produce garbage.
**In real deployment**: Intermittent data corruption in multi-consumer flowgraphs.
**Fix**: Copy to local buffer before modifying.

#### B3: WAV File Write Size Error
**File**: `decode_ff_impl.cc:703`
**Code**: `fwrite(ssample, 1, length, wavfile)`
**Manifestation**: `ssample` is `unsigned short` (2 bytes each) but `fwrite` writes `length` bytes instead of `length * sizeof(unsigned short)` bytes. WAV files contain only half the expected audio data. The WAV header specifies 16-bit samples, so players see truncated/corrupted audio.
**In real deployment**: All recorded WAV files are corrupt.
**Fix**: `fwrite(ssample, sizeof(unsigned short), length, wavfile)`.

### 5.2 High

#### B4: Stack Buffer Overflow in `do_modem()`
**File**: `decode_ff_impl.cc:692`
**Code**: `unsigned short ssample[65535]`
**Manifestation**: 128KB stack allocation. If `length` exceeds 65535, writes past the buffer. Even when `length` is within bounds, 128KB on the stack risks stack overflow on systems with small stack limits (common in embedded SDR deployments).
**In real deployment**: Segfault on large block sizes or constrained systems.
**Fix**: Use `std::vector<int16_t>` or a persistent member buffer.

#### B5: Fixed Buffer Overflow via `strcat`
**File**: `decode_ff_impl.cc:864`
**Code**: `strcat(current, data2)` where `current[64]`
**Manifestation**: Each DATA word appends 3 characters to `current`. After 20 DATA words, the buffer overflows. A malformed or malicious ALE signal sending repeated DATA preambles can trigger this.
**In real deployment**: Memory corruption after ~20 consecutive DATA words.
**Fix**: Use `std::string` or add bounds checking.

#### B6: NULL Pointer Dereference on WAV Open Failure
**File**: `decode_ff_impl.cc:648`
**Code**: `wavfile = fopen(path, "w")` with no NULL check
**Manifestation**: If the directory doesn't exist or permissions are wrong, `fopen` returns NULL. Subsequent `fwrite` calls crash.
**In real deployment**: Crash when WAV directory is misconfigured.
**Fix**: Check return value; log error and skip recording on failure.

### 5.3 Medium

#### B7: Format String Vulnerability
**File**: `decode_ff_impl.cc:601,607,613,615,618`
**Code**: `printf(msg)` where `msg` contains decoded call signs
**Manifestation**: If a call sign contains `%` characters, `printf` interprets them as format specifiers, reading garbage from the stack. While ALE 38-character set doesn't include `%`, a decode error could produce arbitrary bytes.
**In real deployment**: Garbled output or crash on corrupted ALE signals.
**Fix**: `printf("%s", msg)` or use logging framework.

#### B8: Timing Drift on Long Sessions
**Manifestation**: The 64-sample symbol period is hardcoded. Over hours of operation, even ppb-level clock differences between transmitter and receiver accumulate, causing symbol timing to walk across boundaries.
**In real deployment**: Decode performance degrades over sessions >30 minutes without resync.
**Fix**: Add symbol timing recovery loop.

#### B9: State Machine Never Resets `bestpos`
**File**: `decode_ff_impl.cc:792`
**Code**: `if (temppos != 0) bestpos = temppos`
**Manifestation**: Once `bestpos` is set to a non-zero channel, it stays there until a different channel produces lower BER. If that channel's offset drifts, decoding fails even though other channels might work.
**In real deployment**: Decoder locks onto wrong channel offset after first detection; misses subsequent signals at different offsets.
**Fix**: Reset `bestpos` to 0 after protocol state machine timeout.

### 5.4 Low

#### B10: `gmtime()` is Not Thread-Safe
**File**: `decode_ff_impl.cc:388,591,643`
**Manifestation**: `gmtime()` returns a pointer to a static buffer. If multiple `decode_ff` blocks run in the same process, timestamps may be corrupted.
**Fix**: Use `gmtime_r()` (POSIX) or `std::gmtime` with mutex.

#### B11: Hardcoded `state_count` Timeout
**File**: `decode_ff_impl.cc:882`
**Code**: `if ((state_count == 16000) && (state))`
**Manifestation**: 16000 samples at 8 kHz = 2 seconds. Some ALE exchanges (particularly with LQA handshake) take longer. The state machine prematurely logs partial messages.
**Fix**: Make timeout configurable; increase default to 4-5 seconds.

#### B12: `wavdir` Buffer Overflow
**File**: `decode_ff_impl.cc:926`
**Code**: `strcpy(wavdir, wdir)` where `wavdir[1024]`
**Manifestation**: If `wdir` path exceeds 1023 characters, buffer overflows.
**Fix**: Use `std::string`.

---

## 6. Test & Validation Strategy

### 6.1 Synthetic Test Vectors

#### T1: Golay Codec Verification
Generate all 4096 valid Golay(24,12) codewords. For each:
- Verify `golay_encode(data)` produces correct 24-bit code
- Verify `golay_decode(code)` recovers original 12-bit data with 0 errors
- Inject 1, 2, 3 bit errors; verify correction
- Inject 4+ bit errors; verify error count exceeds threshold

This tests 100% of the FEC path with zero ambiguity.

#### T2: ALE Word Generation
Generate synthetic ALE words for each preamble type (DATA, TO, TWS, FROM, TIS, CMD, REP):
- Encode known 3-character call signs
- Apply Golay encoding and interleaving
- Convert to 8-FSK tone sequence at 8 kHz
- Feed into `decode_ff` and verify correct decode

This tests the complete encode-decode chain for each word type.

#### T3: Symbol Timing Sweep
Generate a valid ALE sounding signal with symbol timing offset from 0 to 63 samples in 1-sample steps:
- Measure decode success rate at each offset
- Verify that the 17-channel scheme covers all offsets
- Identify timing positions where decode fails (boundary cases)

#### T4: Frequency Offset Sweep
Generate valid ALE signals with frequency offsets from -200 Hz to +200 Hz in 5 Hz steps:
- Measure decode success rate vs. frequency offset
- Characterize the effective passband of each tone detector
- Verify behavior at bin boundaries

### 6.2 Noise and Fading Simulation

#### T5: AWGN Performance Curve
Add calibrated white Gaussian noise at SNR levels from -10 dB to +30 dB:
- Plot word error rate (WER) vs. SNR
- Compare against theoretical Golay(24,12) performance bound
- Identify the SNR threshold where decoding fails

#### T6: HF Channel Simulation
Apply ITU-R F.1487 HF channel models:
- **CCIR Good** (0.5 Hz fading, 0.5 ms delay spread)
- **CCIR Moderate** (1.0 Hz fading, 1.0 ms delay spread)
- **CCIR Poor** (1.5 Hz fading, 2.0 ms delay spread)
- **CCIR Flutter** (10 Hz fading, 0.5 ms delay spread)

Measure decode rate under each condition. This is the definitive test of real-world performance.

#### T7: Adjacent Channel Interference
Generate valid ALE signal on center frequency. Add a second ALE signal (different call sign) offset by 0, 500, 1000, 2000, 5000 Hz at equal and +20 dB power levels:
- Verify primary signal decodes correctly
- Verify no false decodes from interferer
- Characterize near-far rejection

### 6.3 Protocol Regression Tests

#### T8: State Machine Sequences
Test the following ALE sequences end-to-end:
1. **Simple sounding**: TIS x3 -> Verify decoded "SOUNDING_TIS" with correct call sign
2. **Simple call**: TO + TIS -> Verify "CALL" with correct TO and FROM
3. **Full handshake**: TO + TIS -> ACK -> EST -> Verify "CALL_EST" and WAV recording trigger
4. **Timeout**: TO -> 2 second silence -> Verify state machine resets
5. **Interleaved calls**: Overlapping TO sequences on different frequencies

#### T9: Edge Cases
- ALE word with all-zero call sign
- Maximum-length call sign (15 characters across multiple words)
- CMD preamble (currently recognized but not fully decoded)
- Rapid succession of different preamble types
- Signal appearing mid-word (late start)

### 6.4 Regression and CI

#### T10: CI Pipeline Structure
```
1. Build: cmake && make (GCC + Clang)
2. Unit tests: Golay codec, de-interleaver, word decoder (< 1 second)
3. Integration tests: Synthetic tone sequences through full block (< 10 seconds)
4. Performance tests: AWGN/fading channel models (< 60 seconds)
5. Valgrind: Memory leak and buffer overflow check on integration tests
6. Static analysis: clang-tidy with modernize-* checks
```

All tests should be runnable via `ctest` and integrate with GitHub Actions or similar CI.

### 6.5 Real-World Validation

#### T11: Known-Good Recordings
Collect or generate a set of HF ALE recordings with known content:
- Recordings from WebSDR archives or authorized HF receivers
- Manually-verified decode transcripts as ground truth
- At least 3 recordings per ALE event type

Store recordings as test fixtures in `tests/data/` (WAV format, 8 kHz, 16-bit mono).

---

## 7. Migration & Compatibility Strategy

### 7.1 Phased Migration

#### Phase 1: Bug Fixes and Build Modernization (Non-Breaking)
- Fix `consume_each()` bug
- Fix WAV recording bugs
- Fix buffer overflows
- Update CMake to 3.8+ with modern `find_package`
- Replace SWIG with pybind11
- Convert GRC XML to YAML
- Update `boost::shared_ptr` to `std::shared_ptr`

**User impact**: Existing flowgraphs continue to work. Python API unchanged. Block key `ale_decode_ff` preserved.

#### Phase 2: Output Modernization (Additive)
- Add PMT message output port `ale_out`
- Keep `printf()` output as opt-in via constructor parameter `verbose=true`
- Add structured event fields to PMT messages

**User impact**: Existing flowgraphs still work (printf output continues). New flowgraphs can subscribe to message port.

#### Phase 3: DSP Improvements (Transparent)
- Add parabolic interpolation for frequency estimation
- Optimize to Goertzel on target bins only
- Add basic AGC or normalized magnitude comparison
- Add symbol timing error tracking (no closed-loop yet)

**User impact**: Same API, better decode performance. No flowgraph changes required.

#### Phase 4: New Features (Opt-In)
- Multi-channel block (`decode_ff_multi`)
- LQA metrics
- Confidence scoring
- JSON output helper
- AMD decode

**User impact**: New blocks and features. Existing `decode_ff` block unchanged.

### 7.2 API Versioning

Adopt semantic versioning:
- **0.x**: Current state (pre-modernization)
- **1.0**: After Phase 1+2 (stable API with message output)
- **1.x**: Phase 3 improvements (transparent to users)
- **2.0**: If/when `decode_ff` constructor signature changes incompatibly

### 7.3 Deprecation Policy

When replacing a behavior:
1. Add new behavior alongside old
2. Log deprecation warning on old behavior usage (`GR_LOG_WARN`)
3. Maintain old behavior for at least one minor version
4. Remove in next major version

Example: `printf()` output becomes deprecated at 1.0, remains available via `verbose` flag, removed at 2.0.

### 7.4 Flowgraph Compatibility

The GRC block key must remain `ale_decode_ff` to avoid breaking saved flowgraphs. The YAML block definition (replacing XML) uses the same key. Parameters `freq`, `wdir`, `wsec` retain their names and types.

---

## 8. Application vs Block Evolution

### 8.1 Recommendation: Both Should Coexist

The module should provide:

1. **`decode_ff`**: The core GNU Radio block (sink with PMT output)
2. **`ale_monitor`**: A reference application for headless ALE monitoring

### 8.2 Justification

**The block must remain a block** because:
- GNU Radio integration requires it (flowgraph composition)
- Users embed ALE decoding in larger signal processing chains
- GRC compatibility requires a block definition
- Multi-channel configurations are built by connecting blocks

**A reference application is needed** because:
- The current `multi_ale.py` example is the de facto application, but it's not maintained
- Setting up ALE monitoring from scratch requires signal processing knowledge
- Operators need a turnkey solution: specify frequencies, get decoded output
- An application provides a tested, optimized configuration

### 8.3 Reference Application Design

```
ale_monitor [options]

Options:
  --device DEVICE     SDR device string (SoapySDR format)
  --freq FREQ         Single frequency in Hz
  --freqfile FILE     File with frequency list (one per line)
  --output FORMAT     Output format: text (default), json, csv
  --logfile FILE      Log output to file instead of stdout
  --wavdir DIR        Directory for voice recordings
  --wavsec SECS       Voice recording duration (0=disabled)
  --gain GAIN         Receiver gain in dB
  --ppm PPM           Frequency correction in PPM
```

The application constructs the flowgraph internally:
```
[SoapySDR Source] --> [Polyphase Channelizer] --> [decode_ff x N] --> [Message Sink]
                                                                         |
                                                                    [Formatter]
                                                                         |
                                                                    [stdout/file]
```

This provides a clean separation between the reusable block (`decode_ff`) and the operational application (`ale_monitor`).

### 8.4 What Changes in the Block

The block itself should NOT become an application. It should:
- Accept float samples in
- Produce PMT messages out
- Have no opinion about SDR hardware, file formats, or output destinations
- Remain composable with any GNU Radio source

Application-level concerns (device selection, multi-channel setup, output formatting) belong in the application layer, not the block.

---

## Appendix A: File-Level Change Inventory

| File | Action | Phase |
|------|--------|-------|
| `CMakeLists.txt` (root) | Rewrite for CMake 3.8+ / GR 3.10+ | 1 |
| `cmake/Modules/*.cmake` | Remove all except `aleConfig.cmake` (rewrite) | 1 |
| `include/ale/decode_ff.h` | Update API: `std::shared_ptr`, `std::string`, message port | 1 |
| `include/ale/api.h` | Keep (still needed for symbol visibility) | - |
| `lib/decode_ff_impl.h` | Modernize types, add constexpr, add message port | 1-3 |
| `lib/decode_ff_impl.cc` | Bug fixes, sync_block, PMT output, DSP improvements | 1-3 |
| `lib/qa_ale.*` | Replace with modern test framework | 1 |
| `lib/test_ale.cc` | Replace with modern test runner | 1 |
| `lib/CMakeLists.txt` | Update for new build system | 1 |
| `swig/` | Delete entirely | 1 |
| `python/__init__.py` | Update for pybind11 module loading | 1 |
| `python/bindings/` | Create: pybind11 wrapper | 1 |
| `python/build_utils*.py` | Remove (SWIG-era utilities) | 1 |
| `python/qa_decode_ff.py` | Expand with real test cases | 1 |
| `python/CMakeLists.txt` | Update for pybind11 | 1 |
| `grc/ale_decode_ff.xml` | Replace with `.block.yml` | 1 |
| `grc/CMakeLists.txt` | Update for YAML | 1 |
| `examples/multi_ale.py` | Update for Python 3 and new API | 2 |
| `apps/` | Add `ale_monitor` application | 4 |
| `tests/` | Create test suite with synthetic vectors | 1 |
| `tests/data/` | Create test fixtures directory | 1 |

## Appendix B: Development Sprint Breakdown

### Sprint 1: Critical Fixes + Build Modernization
- Fix B1 (`consume_each`), B2 (input mutation), B3 (WAV write size)
- Fix B4 (stack overflow), B5 (strcat overflow), B6 (fopen NULL)
- Update CMake build system for GR 3.10+
- Replace SWIG with pybind11
- Convert GRC XML to YAML
- Update `boost::shared_ptr` to `std::shared_ptr`
- Verify builds and installs cleanly on GR 3.10+

### Sprint 2: Output Modernization
- Add PMT message output port
- Implement structured event messages
- Add `verbose` constructor parameter for backward-compatible printf
- Replace `printf(msg)` with `printf("%s", msg)` (B7)
- Replace C string operations with `std::string`
- Add GNU Radio logging

### Sprint 3: DSP Improvements
- Replace custom Complex with `std::complex<double>`
- Optimize to targeted Goertzel on 8 ALE tone bins
- Add parabolic interpolation for sub-bin frequency estimation
- Add normalized magnitude comparison (basic AGC)
- Replace preprocessor constants with constexpr

### Sprint 4: Testing
- Implement Golay codec unit tests (T1)
- Implement synthetic ALE word tests (T2)
- Implement timing sweep test (T3)
- Implement AWGN performance test (T5)
- Set up CI pipeline (T10)

### Sprint 5: New Features
- LQA metrics extraction
- Confidence scoring
- JSON output mode
- AMD decode (if prioritized)
- `ale_monitor` reference application

---

## Appendix C: Risk Assessment

| Risk | Likelihood | Impact | Mitigation |
|------|-----------|--------|------------|
| SWIG-to-pybind11 migration breaks Python API | Medium | High | Keep identical function signatures; test with existing scripts |
| GR 3.10 scheduler behaves differently with sink block | Low | High | Test with `gr::sync_block` sink pattern; verify consume behavior |
| DSP changes alter decode sensitivity | Medium | Medium | A/B test against current code with same recordings before merging |
| Build system changes break downstream packages | Low | Medium | Provide `aleConfig.cmake` for `find_package(ale)` consumers |
| Multi-channel refactor introduces race conditions | Medium | High | Single-threaded design in block; thread safety only at message port boundary |
