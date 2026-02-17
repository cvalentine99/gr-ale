#
# Copyright 2008,2009 Free Software Foundation, Inc.
# Copyright 2026 gr-ale contributors
#
# SPDX-License-Identifier: GPL-3.0-or-later
#

'''
gr-ale: GNU Radio ALE (MIL-STD-188-141A) decoder module.

Provides the decode_ff block for decoding ALE 2G sounding,
call establishment, and data words from 8 kHz float audio.
'''

from ale.ale_python import decode_ff
