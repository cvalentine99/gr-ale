/* -*- c++ -*- */
/*
 * Copyright 2015 Milen Rangelov <gat3way@gmail.com>
 * Copyright 2026 gr-ale contributors
 *
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

#ifndef INCLUDED_ALE_DECODE_FF_IMPL_H
#define INCLUDED_ALE_DECODE_FF_IMPL_H

#include <ale/decode_ff.h>
#include <gnuradio/logger.h>
#include <pmt/pmt.h>
#include <complex>
#include <cstdio>
#include <string>
#include <vector>

namespace gr {
  namespace ale {

    // Protocol and DSP constants
    constexpr int NR                   = 17;
    constexpr int FFT_SIZE             = 64;
    constexpr int MOD_64               = 64;
    constexpr int SYMBOLS_PER_WORD     = 49;
    constexpr int VOTE_BUFFER_LENGTH   = 48;
    constexpr int BITS_PER_SYMBOL      = 3;
    constexpr int VOTE_ARRAY_LENGTH    = SYMBOLS_PER_WORD * BITS_PER_SYMBOL;
    constexpr int BAD_VOTE_THRESHOLD   = 25;
    constexpr int SYNC_ERROR_THRESHOLD = 1;
    constexpr int NOT_WORD_SYNC        = 0;
    constexpr int WORD_SYNC            = 1;
    constexpr int BER_SENTINEL         = 26;
    constexpr int STATE_TIMEOUT_SAMPLES = 32000; // 4 seconds at 8 kHz

    // ASCII character set classifications
    constexpr int ASCII_128 = 0;
    constexpr int ASCII_64  = 1;
    constexpr int ASCII_38  = 2;

    using complex_d = std::complex<double>;

    class decode_ff_impl : public decode_ff
    {
     private:
      // FFT processing buffers
      double    d_fft_cs_twiddle[FFT_SIZE];
      double    d_fft_ss_twiddle[FFT_SIZE];
      double    d_fft_history[FFT_SIZE];
      complex_d d_fft_out[FFT_SIZE];
      double    d_fft_mag[FFT_SIZE];
      int       d_fft_history_offset;

      // Sync / magnitude tracking
      double  d_mag_sum[NR][FFT_SIZE];
      int     d_mag_history_offset;
      int     d_word_sync[NR];

      // Per-channel worker data
      int  d_started[NR];
      int  d_bits[NR][VOTE_ARRAY_LENGTH];
      int  d_input_buffer_pos[NR];
      int  d_word_sync_position[NR];

      // Protocol fields
      std::string d_to;
      std::string d_from;
      std::string d_data;
      std::string d_rep;
      std::string d_tis;
      std::string d_tws;
      std::string d_current;
      std::string d_current2;

      int  d_ber[NR];
      int  d_lastber;
      int  d_bestpos;

      int  d_inew;
      int  d_ito, d_ifrom, d_idata, d_irep, d_itis, d_itws;
      int  d_state;
      int  d_state_count;
      int  d_stage;

      int  d_last_symbol[NR];
      int  d_last_sync_position[NR];
      int  d_sample_count;
      int  d_frequency;
      bool d_verbose;

      // WAV recording state
      bool        d_recording;
      int         d_wavsec;
      std::string d_wavdir;
      int         d_wavsamples;
      FILE*       d_wavfile;

      // PMT message port name
      pmt::pmt_t  d_port_ale_out;

      // DSP and protocol methods
      unsigned long golay_encode(unsigned int data);
      unsigned int  golay_decode(unsigned long code, int* errors);
      int  decode_word(unsigned long word, int nr, int berw);
      unsigned long modem_de_interleave_and_fec(int* input, int* errors);
      void modem_new_symbol(int sym, int nr);
      void modem_init();
      void emit_message(const std::string& current, const std::string& current2,
                        int state, int ber);
      void do_modem(const float* sample, int length);
      void start_wav();
      void stop_wav();

     public:
      decode_ff_impl(int freq, const std::string& wdir, int wsec, bool verbose);
      ~decode_ff_impl();

      int work(int noutput_items,
               gr_vector_const_void_star& input_items,
               gr_vector_void_star& output_items) override;
    };

  } // namespace ale
} // namespace gr

#endif /* INCLUDED_ALE_DECODE_FF_IMPL_H */
