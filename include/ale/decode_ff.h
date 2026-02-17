/* -*- c++ -*- */
/*
 * Copyright 2015 Milen Rangelov <gat3way@gmail.com>
 * Copyright 2026 gr-ale contributors
 *
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

#ifndef INCLUDED_ALE_DECODE_FF_H
#define INCLUDED_ALE_DECODE_FF_H

#include <ale/api.h>
#include <gnuradio/sync_block.h>
#include <string>
#include <memory>

namespace gr {
  namespace ale {

    /*!
     * \brief MIL-STD-188-141A (ALE 2G) decoder block.
     * \ingroup ale
     *
     * Accepts float audio samples at 8000 Hz from a USB demodulator
     * and decodes ALE sounding, call establishment, and data words.
     *
     * Decoded events are emitted as PMT dictionaries on the "ale_out"
     * message port. When verbose mode is enabled, human-readable
     * messages are also printed to stdout for backward compatibility.
     */
    class ALE_API decode_ff : virtual public gr::sync_block
    {
     public:
      typedef std::shared_ptr<decode_ff> sptr;

      /*!
       * \brief Create a new ALE decoder instance.
       *
       * \param freq      Frequency label in Hz (included in output messages)
       * \param wdir      Directory for WAV voice recordings (empty = disabled)
       * \param wsec      Duration in seconds to record after call establishment
       * \param verbose   Print decoded messages to stdout (default: true)
       */
      static sptr make(int freq,
                       const std::string& wdir = "",
                       int wsec = 0,
                       bool verbose = true);
    };

  } // namespace ale
} // namespace gr

#endif /* INCLUDED_ALE_DECODE_FF_H */
